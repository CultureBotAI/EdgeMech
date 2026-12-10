"""Match September BacDive deposit close matches to their collection field and its own references.

Use the protected raw, catalogue, release and eligibility bitmaps. Reopen one physical
original with a typed field reference before producing the private population report, 2026-12-10.
"""

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from authored_doi_library_20261210 import CASES_191, INDEX_191
from bacdive_private_report_20261210 import publish
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import (
    CATALOG,
    MEMBER,
    RELEASE,
    RULE,
    SCOPE,
    checked,
    digest,
    record_citations,
)
from qualify_bacdive_doi_resource_types_20261209 import SCHEME
from trace_unchecked_authored_fields_20261210 import SOURCE as PREVIOUS_FIELDS
from trace_unchecked_authored_fields_20261210 import STRAIN, own_references
from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    accession_slug,
    accession_tokens,
    iter_records,
    raw_accessions,
    require,
)
from verify_bacdive_doi_catalog_20261209 import reference_id

NAME = "merged-kg_edges.tsv"
PILOT = 4391464
PILOT_SHA = "92469bce858d64b54d0e05935624472fb36543c06f23661a523d4c519c89340a"
REMAINING = "574a4ec7bb0f1e853c587ae294aad7a57ebacabbd8fd5ebaa7678a51160d4226"
SUBJECT = re.compile(rb"kgmicrobe\.strain:bacdive_([1-9][0-9]*)")
ID = ("ordinal", "occurrence_id", "row_sha256")


def physical_rows(directory, scope_dir, one):
    manifest = json.loads(checked(directory / "manifest.json", RELEASE))["members"][NAME]
    scope = json.loads(checked(scope_dir / "selected-scope-manifest.json", SCOPE))
    require(
        scope["release_manifest_sha256"] == RELEASE
        and scope["edge_member_sha256"] == MEMBER
        and scope["rule"] == RULE
        and scope["occurrences"] == manifest["rows"],
        "Wrong September scope",
    )

    @lru_cache(maxsize=1)
    def bitmap(index):
        part = scope["partitions"][index]
        bits = zlib.decompress(checked(scope_dir / part["file"], part["sha256"]))
        require(digest(bits) == part["bitmap_sha256"], "Wrong decompressed scope")
        return part["first"], part["last"], bits

    counts, rows, h = Counter(), [], hashlib.sha256()
    with (directory / NAME).open("rb") as stream:
        header = next(stream)
        require(
            header.split(b"\t")[:5]
            == [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"],
            "Wrong release layout",
        )
        h.update(header)
        for n, line in enumerate(stream, 1):
            h.update(line)
            if (
                not line.startswith(b"kgmicrobe.strain:bacdive_")
                or b"\tbiolink:close_match\tkgmicrobe.strain:" not in line
            ):
                continue
            s, p, o, r, src, _ = line.split(b"\t", 5)
            subject = SUBJECT.fullmatch(s)
            if not (
                subject
                and o.startswith(b"kgmicrobe.strain:")
                and p == b"biolink:close_match"
                and r == b"skos:closeMatch"
                and src == b"infores:bacdive"
            ):
                continue
            first, last, bits = bitmap((n - 1) // 20000)
            require(first <= n <= last, "Wrong bitmap partition")
            off = n - first
            eligible = bool(bits[off // 8] & (1 << (off % 8)))
            counts["eligible" if eligible else "ontology_excluded"] += 1
            if eligible and (not one or n == PILOT):
                sha = digest(line)
                uid = occurrence_id(
                    manifest_sha256=RELEASE,
                    member=NAME,
                    member_sha256=MEMBER,
                    row_number=n,
                    row_sha256=sha,
                )
                rows.append(
                    dict(
                        ordinal=n,
                        occurrence_id=uid,
                        row_sha256=sha,
                        bacdive_id=int(subject[1]),
                        target=o.decode(),
                    )
                )
    require(
        h.hexdigest() == MEMBER
        and n == manifest["rows"]
        and [r["row_sha256"] for r in rows if r["ordinal"] == PILOT] == [PILOT_SHA],
        "Frozen release differs",
    )
    return rows, dict(counts)


def raw_parents(record, idx, wanted, global_owners):
    parents = []
    for path, text, parent in raw_accessions(record, idx):
        matches = []
        for token in accession_tokens(text):
            obj = STRAIN + accession_slug(token)
            if obj in wanted:
                global_owners[obj].add(idx)
                matches.append((obj, token))
        if matches:
            parents.append((path, parent, matches))
    return parents


def reference_group(raw, idx, parent, owner, context):
    raw_refs = parent.get("@ref", [])
    raw_refs = raw_refs if isinstance(raw_refs, list) else [raw_refs]
    if any(reference_id(x) is None for x in raw_refs):
        return dict(status="invalid_reference_id", locator=owner + "/@ref", ids=raw_refs, items=[])
    refs = own_references(raw, idx, parent, owner, context)
    ids = [reference_id(x) for x in raw_refs]
    items = []
    for binding in refs["references"]:
        candidates = []
        for r in binding["items"]:
            candidates.append(
                {
                    "item": r["reference_pointer"],
                    "typed_doi": [
                        [m["pointer"], m["normalized_doi"]] for m in r["typed_doi_mentions"]
                    ],
                    "source_doi_or_url_present": bool(r.get("doi_or_url")),
                    "supplied_pmid": r["pmid_fields"],
                }
            )
        items.append({"id": reference_id(binding["reference_id"]), "candidates": candidates})
    counts = [len(i["candidates"]) for i in items]
    if not ids:
        status = "no_reference_id"
    elif len(ids) != len(set(ids)):
        status = "repeated_reference_id"
    elif any(n > 1 for n in counts):
        status = "ambiguous_reference_item"
    elif 0 in counts:
        status = "missing_reference_item"
    else:
        status = "unique_reference_items"
    return dict(status=status, locator=refs["reference_locator"], ids=raw_refs, items=items)


def read_raw(path, db, selected):
    wanted = {r["target"] for r in selected}
    by_id = defaultdict(set)
    for r in selected:
        by_id[r["bacdive_id"]].add(r["target"])
    owners, by_subject, records = defaultdict(set), defaultdict(list), {}
    for idx, raw in iter_records(path):
        parents = raw_parents(raw, idx, wanted, owners)
        bid = raw["General"]["BacDive-ID"]
        if bid not in by_id:
            continue
        by_subject[bid].append(idx)
        context = record_citations(db, idx, [])
        groups, tokens = {}, defaultdict(list)
        for field, parent, matches in parents:
            own_matches = [(obj, token) for obj, token in matches if obj in by_id[bid]]
            if not own_matches:
                continue
            owner = field.rsplit("/", 1)[0]
            groups[field] = reference_group(raw, idx, parent, owner, context)
            for obj, token in own_matches:
                tokens[obj].append([field, token])
        record_keys = defaultdict(list)
        for m in context["doi_occurrences"]:
            if m["role"] in {"record_doi", "reference_doi", "bibliography_doi"}:
                record_keys[m["role"]].append([m["pointer"], m["normalized_doi"]])
        records[idx] = dict(
            bacdive_id=bid,
            fields=groups,
            tokens=dict(tokens),
            typed_record_mentions=dict(record_keys),
        )
    for bid in by_id:
        db_indices = [
            row[0]
            for row in db.execute(
                "SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index", (bid,)
            )
        ]
        require(
            by_subject[bid] == db_indices,
            "Raw subject identity differs from the verified catalogue",
        )
    return by_subject, owners, records


def bind(original, raw):
    by_subject, owners, records = raw
    obj = original["target"]
    indices = by_subject.get(original["bacdive_id"], [])
    tokens = []
    for idx in indices:
        tokens.extend([idx, *match] for match in records[idx]["tokens"].get(obj, []))
    group = None
    if len(indices) != 1:
        state = "missing_raw_id" if not indices else "duplicate_raw_id"
    elif len(tokens) != 1:
        state = "no_matching_token" if not tokens else "ambiguous_matching_token"
    else:
        idx, field, _ = tokens[0]
        group = records[idx]["fields"][field]
        state = group["status"]
    keys = set()
    if state == "unique_reference_items":
        for item in group["items"]:
            (resolved,) = item["candidates"]
            keys.update(v for _, v in resolved["typed_doi"])
    return original | {
        "record_indices": indices,
        "collection_matches": tokens,
        "other_record_owners": sorted(owners.get(obj, set()) - set(indices)),
        "disposition": state,
        "own_reference_dois": sorted(keys),
    }


def previous_fields(root):
    roster = json.loads(checked(root / CASES_191 / "index-191.json", INDEX_191))
    field = json.loads(
        checked(root / "authored-field-source-availability-20261210/full-729.json", PREVIOUS_FIELDS)
    )
    extra = json.loads(
        checked(root / "authored-unchecked-field-routes-20261210/full-reviewed.json", REMAINING)
    )
    enrolled = {r["ordinal"]: tuple(r[k] for k in ID) for r in roster["rows"]}
    expected = {}
    for r in field["rows"]:
        require(tuple(r[k] for k in ID) == enrolled[r["ordinal"]], "Wrong earlier field original")
        bindings = [
            (i["field"], i["item"], tuple(sorted(m["literal"] for m in i["mentions"])))
            for i in r["bindings"]
            if i["family"] == "collection_deposit"
        ]
        if bindings:
            expected[r["ordinal"]] = sorted(bindings)
    for r in extra["rows"]:
        require(tuple(r[k] for k in ID) == enrolled[r["ordinal"]], "Wrong later field original")
        f = r["field"]
        if f.get("field_pointer"):
            require(r["ordinal"] not in expected, "Duplicate previous field")
            expected[r["ordinal"]] = sorted(
                (
                    f["field_pointer"],
                    it["reference_pointer"],
                    tuple(sorted(m["normalized_doi"] for m in it["typed_doi_mentions"])),
                )
                for ref in f["references"]
                for it in ref["items"]
            )
    return enrolled, expected


def compare_previous(rows, records, previous):
    enrolled, expected = previous
    members = []
    for r in rows:
        n = r["ordinal"]
        if n not in enrolled:
            continue
        require(
            tuple(r[k] for k in ID) == enrolled[n], "Earlier and current release occurrence differ"
        )
        if n in expected:
            actual = []
            for idx, field, _ in r["collection_matches"]:
                for ref in records[idx]["fields"][field]["items"]:
                    actual.extend(
                        (field, it["item"], tuple(sorted(k for _, k in it["typed_doi"])))
                        for it in ref["candidates"]
                    )
            require(sorted(actual) == expected[n], "Earlier collection field or typed item differs")
        members.append({"ordinal": n, "earlier_exact_collection_field": n in expected})
    return members


def summary(rows, records):
    own = {k for r in rows for k in r["own_reference_dois"]}
    roles = defaultdict(set)
    for record in records.values():
        for role, mentions in record["typed_record_mentions"].items():
            roles[role].update(k for _, k in mentions)
    record_levels = Counter()
    for row in rows:
        if len(row["record_indices"]) != 1:
            continue
        (idx,) = row["record_indices"]
        mentions = records[idx]["typed_record_mentions"]
        bibliography = {k for _, k in mentions.get("bibliography_doi", [])}
        reference = {k for _, k in mentions.get("reference_doi", [])}
        exact = set(row["own_reference_dois"])
        flags = {
            "unique_subject_record": True,
            "record_version_doi": bool(mentions.get("record_doi")),
            "bibliography_doi": bool(bibliography),
            "any_reference_item_doi": bool(reference),
            "own_doi_also_in_own_record_bibliography": bool(exact & bibliography),
            "has_other_reference_or_bibliography_key": bool((reference | bibliography) - exact),
            "other_reference_or_bibliography_with_no_qualifying_field_doi": bool(
                reference | bibliography
            )
            and not exact,
            "own_straininfo_scheme_key": any(SCHEME.fullmatch(k) for k in exact),
            "own_other_typed_doi_key": any(not SCHEME.fullmatch(k) for k in exact),
        }
        record_levels.update(k for k, flag in flags.items() if flag)
    return {
        "selected": len(rows),
        "unique_subjects": len({r["bacdive_id"] for r in rows}),
        "distinct_targets": len({r["target"] for r in rows}),
        "dispositions": dict(Counter(r["disposition"] for r in rows)),
        "token_also_on_other_raw_records": sum(
            bool(r["other_record_owners"]) and bool(r["collection_matches"]) for r in rows
        ),
        "own_doi_originals": sum(bool(r["own_reference_dois"]) for r in rows),
        "distinct_own_doi_keys": len(own),
        "straininfo_scheme_own_keys": sum(bool(SCHEME.fullmatch(k)) for k in own),
        "original_counts_on_unique_raw_record": dict(record_levels),
        "typed_keys_on_enrolled_raw_records_by_role": {
            role: len(keys) for role, keys in sorted(roles.items())
        },
        "own_keys_also_in_same_population_bibliography": len(own & roles["bibliography_doi"]),
    }


def product(rows, physical, all_records, previous, one):
    indices = {idx for r in rows for idx in r["record_indices"]}
    wanted = defaultdict(set)
    for r in rows:
        for idx in r["record_indices"]:
            wanted[idx].add(r["target"])
    records = {}
    for idx in sorted(indices):
        record = all_records[idx]
        tokens = {obj: v for obj, v in record["tokens"].items() if obj in wanted[idx]}
        fields = {field for values in tokens.values() for field, _ in values}
        records[idx] = record | {
            "tokens": tokens,
            "fields": {f: record["fields"][f] for f in sorted(fields)},
        }
    return dict(
        format="edgemech-bacdive-deposit-field-references/v1",
        phase="one" if one else "full",
        authorities={
            "release": RELEASE,
            "edge_member": MEMBER,
            "scope": SCOPE,
            "raw": RAW_SHA,
            "catalogue": CATALOG,
            "authored_191": INDEX_191,
            "earlier_fields": PREVIOUS_FIELDS,
            "earlier_unchecked_fields": REMAINING,
        },
        candidate_counts=physical,
        summary=summary(rows, records),
        prior_191=compare_previous(rows, records, previous),
        rows=rows,
        raw_records=records,
        individual_reviews_added=0,
    )


def encoded(value):
    content = (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    ).encode()
    return gzip.compress(content, compresslevel=3, mtime=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "raw", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--one", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    selected, physical = physical_rows(
        args.release, args.root / "selected-review-scope-v1", args.one
    )
    previous = previous_fields(args.root)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.root / "doi-full.sqlite", CATALOG))
        db.execute("PRAGMA query_only=ON")
        raw = read_raw(args.raw, db, selected)
    rows = [bind(r, raw) for r in selected]
    pilot = [r for r in rows if r["ordinal"] == PILOT]
    require(
        len(pilot) == 1 and pilot[0]["own_reference_dois"],
        "Pilot must resolve the collection field's own DOI",
    )
    result = product(rows, physical, raw[2], previous, args.one)
    if not args.one:
        pilot_bytes = encoded(product(pilot, physical, raw[2], previous, True))
        require(args.verified_pilot.read_bytes() == pilot_bytes, "Verified pilot differs")
        result["verified_pilot_sha256"] = digest(pilot_bytes)
        require(
            set(previous[1]) <= set(r["ordinal"] for r in rows),
            "Earlier field absent from eligible cohort",
        )
    packed = encoded(result)
    publish(args.out, packed)
    print(digest(packed))


if __name__ == "__main__":
    main()
