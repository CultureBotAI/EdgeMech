"""Index four complete September BacDive field families and count the remaining release scope.

Read frozen field/record receipts, the literal catalogue, release and eligibility bitmap.
Write a private lookup with one row per checked original and a by-predicate denominator.
Dated 2026-12-11. No literature requests, assessments or generated evidence.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import sqlite3
import stat
import zlib
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from bacdive_private_report_20261210 import publish
from compare_three_family_field_holdings_20261210 import PINS as THREE
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import CATALOG, MEMBER, RELEASE, SCOPE
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INPUTS = {
    "deposit": ("bacdive-deposit-field-citations-20261210/full.json.gz",
                "075992bce97618b50061ec4947fc35e8c449c32ca4bb16eaa9d930fa6e6e70e8"),
    "deposit_encoding": ("bacdive-deposit-field-citations-20261210/encoding-full.json.gz",
                         "0d45dc452e14ffa01f16eec19fd587c0d9daed92cccbaddb9957c8a376a4dd40"),
    "shape": ("shape-field-doi-identification-20261210/full-700.json.gz", THREE["shape"]),
    "shape_fields": ("bacdive-shape-field-full-v2/occurrences.jsonl",
                     "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"),
    "gram": ("signed-gram-field-coverage-20261210/full-620.json.gz", THREE["gram"]),
    "motility": ("motility-field-citations-20261210/full.json.gz", THREE["motility"]),
}
PILOT = 4391464
ENCODING_PILOT = 3068485
PILOT_CONTENT = "e104556dce29ee5103c04f96e9f170d519e03e044924efb88880a343875cbe80"


def load(root, name):
    path, pin = INPUTS[name]
    raw = checked_file(root / path, pin)
    if name == "shape_fields":
        return [json.loads(line) for line in raw.splitlines()]
    return json.loads(gzip.decompress(raw))


def direct_items(fields, own, unique, path, mentions):
    """Keep every uniquely resolved reference item, including items without a DOI."""
    links = set()
    for field, bindings in fields:
        for binding in bindings:
            if unique(binding):
                item = own(binding)
                dois = mentions(item)
                for doi in dois or [None]:
                    links.add((field, path(item), doi))
    return sorted(links)


def deposit_parts(row, report):
    matches = row["collection_matches"]
    fields = sorted({f for _, f, _ in matches})
    links = []
    if row["disposition"] == "unique_reference_items":
        [(idx, field, _)] = matches
        group = report["raw_records"][str(idx)]["fields"][field]
        links = direct_items([(field, group["items"])], lambda b: b["candidates"][0],
                             lambda b: len(b["candidates"]) == 1, lambda item: item["item"],
                             lambda item: [d for _, d in item["typed_doi"]])
    return fields, links, row["own_reference_dois"], row["disposition"]


def encoded_deposit(row, corrected):
    for key in ("ordinal", "occurrence_id", "row_sha256", "bacdive_id", "target", "disposition"):
        require(row[key] == corrected[key], "Historical deposit comparison is for a different row")
    matches = corrected["matches"]
    fields = sorted({m["field"] for m in matches})
    group = corrected["field_references"]
    require(matches and len(fields) == 1 and group["status"] == "unique_reference_items",
            "Expected a single underlying field with resolved parent items")
    candidates = direct_items([(fields[0], group["items"])], lambda b: b["candidates"][0],
                              lambda b: len(b["candidates"]) == 1, lambda item: item["item"],
                              lambda item: [d for _, d in item["typed_doi"]])
    require(candidates, "Missing historical parent reference item")
    unique = len(matches) == 1
    status = "historical_encoding_unique_token" if unique else "historical_encoding_ambiguous_tokens"
    context = dict(prior_disposition=row["disposition"], reference_field=group["locator"],
                   token_positions=[m["comma_token_index"] for m in matches],
                   candidate_field_to_reference_item_and_doi=candidates)
    return (fields, candidates if unique else [], corrected["qualified_own_keys"], status), context


def signed_parts(name, row, report):
    is_gram = name == "gram"
    fields = row["fields" if is_gram else "matching_fields"]
    records = report["records_by_bacdive_id" if is_gram else "records"].get(str(row["bacdive_id"]), [])
    observations = records[0]["observations" if is_gram else "fields"][row["sign"]] if len(records) == 1 else []
    require(set(fields) == {o["field_pointer"] for o in observations}, "Signed field locators differ")
    links = direct_items([(o["field_pointer"], o["bindings"]) for o in observations],
                         lambda b: b["items"][0], lambda b: b["resolution"] == "unique",
                         lambda item: item["pointer"], lambda item: [d["normalized_doi"] for d in item["doi_mentions"]])
    return fields, links, row["direct_doi_keys"], row["status"]


def shape_parts(row, physical):
    require((row["occurrence_id"], row["row_sha256"]) == (physical["occurrence_id"], physical["row_sha256"]),
            "Shape physical identity differs")
    observations = physical["matching_field_observations"]
    fields = [o["field_pointer"] for o in observations]
    links = direct_items([(o["field_pointer"], o["reference_links"]) for o in observations],
                         lambda b: b["entries"][0], lambda b: b["resolution"] == "unique",
                         lambda i: i["reference_pointer"],
                         lambda i: [d["normalized_doi"] for d in i["doi_occurrences"] if d["role"] == "reference_doi"])
    return fields, links, [link["literal_doi"] for link in row["links"]], physical["disposition"]


def record_roles(db):
    @lru_cache(maxsize=None)
    def lookup(strain):
        indices = db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (strain,)).fetchall()
        if len(indices) != 1:
            return "missing_record" if not indices else "ambiguous_record", []
        roles = db.execute("SELECT DISTINCT role FROM doi_occurrences WHERE record_index=? ORDER BY role", indices[0])
        return "unique_record", [r[0] for r in roles]
    return lookup


def build(root, db, ordinal):
    rows = {}
    roles = record_roles(db)
    for family in (["deposit"] if ordinal else ["deposit", "shape", "gram", "motility"]):
        report = load(root, family)
        physical = {r["row_number"]: r for r in load(root, "shape_fields")} if family == "shape" else {}
        corrected = {}
        if family == "deposit" and ordinal != PILOT:
            overlay = load(root, "deposit_encoding")
            require(overlay["sources"]["direct_comparison"] == INPUTS["deposit"][1],
                    "Deposit encoding predecessor differs")
            corrected = {r["ordinal"]: r for r in overlay["rows"]}
            require(len(corrected) == len(overlay["rows"]) == 114, "Incomplete deposit encoding cohort")
        for r in report["occurrences" if family == "gram" else "rows"]:
            n = r["row_number" if family == "shape" else "ordinal"]
            if ordinal and n != ordinal:
                continue
            encoding = None
            if family == "shape":
                fields, links, expected, status = shape_parts(r, physical[n])
                strain = physical[n]["bacdive_id"]
            else:
                strain = r["bacdive_id"]
                if n in corrected:
                    (fields, links, expected, status), encoding = encoded_deposit(r, corrected.pop(n))
                elif family == "deposit":
                    fields, links, expected, status = deposit_parts(r, report)
                else:
                    fields, links, expected, status = signed_parts(family, r, report)
            keys = sorted({d for _, _, d in links if d})
            require(keys == sorted(expected), f"Direct literal DOI set differs for {n}")
            require(n not in rows, "Duplicate release ordinal")
            record, typed = roles(strain)
            rows[n] = dict(ordinal=n, occurrence_id=r["occurrence_id"], row_sha256=r["row_sha256"],
                           transform=family, bacdive_id=strain, field_status=status, field_pointers=sorted(set(fields)),
                           field_to_reference_item_and_doi=links, direct_dois=keys, record_identity=record,
                           record_doi_roles=typed)
            if encoding is not None:
                rows[n]["historical_deposit_encoding"] = encoding
        require(ordinal or not corrected, "Unconsumed deposit encoding row")
    require(len(rows) == (1 if ordinal else 197608), "Missing enrolled originals")
    return rows


def measure_release(root, edge, rows, one):
    """Check each physical source row, its immutable occurrence ID and its eligibility."""
    scope_dir = root / "selected-review-scope-v1"
    manifest = json.loads(checked_file(scope_dir / "selected-scope-manifest.json", SCOPE))
    require(manifest["edge_member_sha256"] == MEMBER and manifest["release_manifest_sha256"] == RELEASE,
            "Scope/release mismatch")
    partitions = manifest["partitions"]

    @lru_cache(maxsize=1)
    def bitmap(index):
        part = partitions[index]
        bits = zlib.decompress(checked_file(scope_dir / part["file"], part["sha256"]))
        require(digest(bits) == part["bitmap_sha256"], "Uncompressed bitmap differs")
        return bits

    h = hashlib.sha256()
    counts = Counter()
    seen = set()
    with edge.open("rb") as stream:
        header = stream.readline()
        h.update(header)
        require(header.startswith(b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\t"), "Wrong header")
        for n, line in enumerate(stream, 1):
            h.update(line)
            if one and n not in rows:
                continue
            if b"\tinfores:bacdive\t" not in line:
                continue
            _, pred, _, _, source, _ = line.split(b"\t", 5)
            if source != b"infores:bacdive":
                continue
            i, off = divmod(n - 1, 20000)
            require(partitions[i]["first"] + off == n and n <= partitions[i]["last"], "Wrong shard")
            eligible = bool(bitmap(i)[off // 8] & (1 << (off % 8)))
            p = pred.decode()
            counts[(p, eligible)] += 1
            if n in rows:
                row = rows[n]
                sha = digest(line)
                uid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                                    row_number=n, row_sha256=sha)
                require(eligible and (uid, sha) == (row["occurrence_id"], row["row_sha256"]), "Physical row differs")
                row["predicate"] = p
                seen.add(n)
    require(h.hexdigest() == MEMBER and seen == rows.keys(), "Release content or source enrollment differs")
    return counts


def frequency(value):
    return "zero" if value == 0 else "one" if value == 1 else "multiple"


def summarize(rows):
    summary = Counter()
    dois = set()
    for r in rows:
        keys = r["direct_dois"]
        links = r["field_to_reference_item_and_doi"]
        roles = r["record_doi_roles"]
        dois.update(keys)
        summary["checked"] += 1
        summary["matching_field_count_" + frequency(len(r["field_pointers"]))] += 1
        summary["resolved_item_count_" + frequency(len({ref for _, ref, _ in links}))] += 1
        summary["doi_bearing_item_count_" + frequency(len({ref for _, ref, key in links if key}))] += 1
        summary["literal_doi_count_" + frequency(len(keys))] += 1
        if keys:
            summary["field_doi"] += 1
        elif r["record_identity"] != "unique_record":
            summary["without_field_doi_unresolved_record"] += 1
        elif "bibliography_doi" in roles and "reference_doi" in roles:
            summary["without_field_doi_bibliography_and_record_reference"] += 1
        elif "bibliography_doi" in roles:
            summary["without_field_doi_bibliography_only_ignoring_version"] += 1
        elif "reference_doi" in roles:
            summary["without_field_doi_record_reference_only_ignoring_version"] += 1
        else:
            summary["without_field_doi_no_bibliography_or_reference_doi"] += 1
    return dict(summary, distinct_direct_dois=len(dois))


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def packed(data, level):
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0, compresslevel=level) as stream:
        stream.write(data)
    return buffer.getvalue()



def protected(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        held = os.fstat(f.fileno())
        require(stat.S_ISREG(held.st_mode) and stat.S_IMODE(held.st_mode) == 0o600 and held.st_uid == os.getuid(),
                "Expected an owned private regular pilot")
        data = f.read()
        end = path.lstat()
        require(os.path.samestat(held, end) and (held.st_mode, held.st_uid) == (end.st_mode, end.st_uid),
                "Pilot identity changed")
        return data


def load_catalogue(root, db):
    """Query the exact image whose file bytes matched the retained catalogue digest."""
    db.deserialize(checked_file(root / "doi-full.sqlite", CATALOG))


def run(root, edge, out, expanded, encoding_pilot=False):
    pilot_path = out / "pilot.json.gz"
    previous = protected(pilot_path) if expanded else None
    if expanded:
        require(digest(previous) == PILOT_CONTENT, "Pilot differs before population input access")
    with sqlite3.connect(":memory:") as db:
        load_catalogue(root, db)
        n = ENCODING_PILOT if encoding_pilot else PILOT
        canary = build(root, db, n)
        measure_release(root, edge, canary, True)
        baseline = packed(encode(canary[n]), 9)
        if not expanded:
            publish(out / "encoding-pilot.json.gz" if encoding_pilot else pilot_path, baseline, allow_identical=True)
            return
        require(previous == baseline, "Pilot does not match the independently recomputed case")
        rows = build(root, db, None)
    counts = measure_release(root, edge, rows, False)
    require(canary[PILOT] == rows[PILOT], "Pilot changed in full projection")
    groups = defaultdict(list)
    predicates = Counter()
    for r in rows.values():
        groups[r["transform"]].append(r)
        predicates[r["predicate"]] += 1
    product = packed(b"".join(encode(rows[n]) for n in sorted(rows)), 6)
    publish(out / "ordinal-field-citations.jsonl.gz", product, allow_identical=True)
    result = dict(format="edgemech-four-family-field-population/v1", inputs=INPUTS, source=MEMBER,
                  scope=SCOPE, catalog=CATALOG, pilot_sha256=digest(baseline), lookup_sha256=digest(product),
                  families={k: summarize(v) for k, v in groups.items()}, combined=summarize(rows.values()),
                  primary_bacdive_by_predicate={p: dict(eligible=counts[p, True], excluded=counts[p, False],
                                                       in_four_families=predicates[p])
                                                for p in sorted({p for p, _ in counts})}, scientific_reviews_added=0)
    publish(out / "summary.json", encode(result), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "edge", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    phases = parser.add_mutually_exclusive_group()
    phases.add_argument("--full", action="store_true")
    phases.add_argument("--encoding-pilot", action="store_true")
    args = parser.parse_args()
    run(args.root, args.edge, args.out, args.full, args.encoding_pilot)
