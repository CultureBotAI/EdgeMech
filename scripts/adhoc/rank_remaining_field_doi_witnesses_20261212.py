"""Rank retained field provenance for the remaining literal DOI keys at the 835 cutoff.

Private inputs are the physical cover, type-deposit screen, field maps and source indexes.
Write administrative TSVs only. The December 12, 2026 canary uses the identical pipeline.
"""

import argparse
import csv
import gzip
import hashlib
import json
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

COVER = "field-doi-cover-835-20261212"
DEPOSITS = "type-deposit-med-worklist-829-20261212/verified"
MED = "field-citation-seven-map-reader-index-782-20261212/reader-index.tsv"
TEXT = "field-citation-crossref-deposited-text-791-20261212/verified/works-3390.tsv"
CATALOGUE = "catalogue-field-doi-positions-791-20261212/full.json"


def check(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def tables(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def keyed(rows, key):
    result = {}
    for row in rows:
        identifier = row[key]
        check(identifier not in result, f"Duplicate {key}: {identifier}")
        result[identifier] = row
    return result


def pack(values):
    return json.dumps(values, sort_keys=True, separators=(",", ":"))


def single(q):
    return q.startswith(
        ("single_", "unique_", "matched_unique_", "reconstructed_single_", "own_name_")
    )


def category(source, positions):
    strings = [p.lower() for p in positions if isinstance(p, str)]
    if any("culture collection no." in p for p in strings):
        return "collection identifier"
    if any("/morphology/" in p for p in strings):
        return "morphology"
    if any("/safety information/" in p for p in strings):
        return "catalogue classification"
    if any("/name and taxonomic classification/" in p for p in strings):
        return "taxonomic name"
    if strings:
        return "other native field"
    if "panel" in source:
        return "mapped entry or panel" if "entry" in source else "mapped panel"
    if "entry" in source:
        return "mapped metabolism entry"
    return "other native field"


def field_detail(row, databases, extra):
    """Return broad field label, pins/coordinates, and numbered work witnesses; omit values."""
    ordinal, doi, family = row["ordinal"], row["doi"], row["family"]
    query = (ordinal, doi)
    pins = row["occurrence_id"], row["row_sha256"]
    positions, bindings = [], []
    predicate = ""
    if family == "released DOI":
        node = (
            databases[family]
            .execute("select * from originals where ordinal=? and doi=?", query)
            .fetchone()
        )
        check(node and (node["occurrence_id"], node["row_sha256"]) == pins, f"Release {query}")
        predicate, source = node["predicate"], node["map_source_class"]
        for item in json.loads(node["candidates"]):
            positions.append(item["position"])
            for ref in item["bindings"]:
                bindings.extend((p, str(ref["reference_id"])) for p in ref["matching_doi_fields"])
        group = category(source, positions)
    elif family == "nonliteral DOI":
        node = (
            databases[family]
            .execute(
                "select * from originals join works using(ordinal) where ordinal=? and doi=?", query
            )
            .fetchone()
        )
        check(node and (node["occurrence_id"], node["row_sha256"]) == pins, f"Nonliteral {query}")
        body = json.loads(node["witnesses"])
        positions = body["candidate_positions"]
        bindings = [(r["doi_field"], str(r["reference_id"])) for r in body["bindings"]]
        predicate, source = node["predicate"], node["source_class"]
        group = category(source, positions)
    elif family == "collection field":
        node = (
            databases[family]
            .execute(
                "select * from originals join deposit_fields using(ordinal) where ordinal=? and doi=?",
                query,
            )
            .fetchone()
        )
        check(node and (node["occurrence_id"], node["row_sha256"]) == pins, f"Deposit {query}")
        group, source = "collection identifier", "collection-field map"
        for ref in json.loads(node["witnesses"]):
            if ref["qualified"]:
                positions.append(ref["field"])
                bindings.append((ref["doi_pointer"], str(ref["ref_id"])))
    elif family == "catalogue level one":
        node = extra[family][ordinal]
        check((node["occurrence_id"], node["row_sha256"]) == pins, f"Catalogue {query}")
        source = node["source_status"]
        for field in node["fields"]:
            for item in field["numbered_items"]:
                if item["doi"] == doi:
                    positions.append(field["field_pointer"])
                    bindings.append((item["doi_pointer"], str(item["reference_id"])))
        group = category(source, positions)
    elif family == "variable-Gram field":
        node = extra[family]["rows"][int(row["pair_locator"].split("/")[-1])]
        check(
            node["ordinal"] == ordinal and (node["occurrence_id"], node["row_sha256"]) == pins,
            f"Variable field {query}",
        )
        group, source = "morphology", "variable field map"
        for record in node["source_records"]:
            for field in record["candidate_fields"]:
                for ref in field["bindings"]:
                    for item in ref["items"]:
                        for mention in item["doi_mentions"]:
                            if mention["normalized_doi"] == doi:
                                positions.append(field["field_pointer"])
                                bindings.append((mention["pointer"], str(ref["raw_id"])))
    elif family == "BactoTraits field":
        obj, loc = extra[family], json.loads(row["pair_locator"])
        node = obj["field_originals"][int(loc["compact_original"].split("/")[-1])]
        check(
            node["ordinal"] == ordinal and (node["occurrence_id"], node["row_sha256"]) == pins,
            f"Compiled field {query}",
        )
        group, source = "compiled BacDive field", "compiled field map"
        for i in loc["compact_link_positions"]:
            field = obj["field_links"][i]
            if field["ordinal"] == ordinal and field["doi"] == doi:
                positions.append(field["source_field_pointer_sha256"])
                bindings.append(
                    (field["reference_pointer"] + "/doi~1url", str(field["reference_id"]))
                )
    else:
        raise ValueError(f"Unanticipated strict map in this dated complement: {family}, {query}")
    check(positions and bindings, f"Empty source field or DOI binding {query} in {family}")
    return group, predicate, source, positions, sorted(set(bindings))


def page_availability(root, rows):
    """Check saved record identity and text bytes without assigning personal reading."""
    pages = defaultdict(list)
    result = {}
    for doi, row in rows.items():
        if row["response_file"]:
            pages[row["response_file"]].append((doi, row))
        else:
            result[doi] = ("unchecked_outside_exact_MED", "unestablished")
    for path, entries in pages.items():
        raw = (root / path).read_bytes()
        checksum = hashlib.sha256(raw).hexdigest()
        records = json.loads(raw)["resultList"]["result"]
        for doi, row in entries:
            item = records[int(row["result_index"])]
            check(
                checksum == row["page_sha"]
                and str(item["id"]) == row["pmid"]
                and item["source"] == "MED"
                and item["doi"].strip().lower() == doi,
                f"MED page identity mismatch {doi}",
            )
            abstract = item.get("abstractText", "")
            if abstract:
                check(
                    len(abstract) == int(row["abstract_chars"])
                    and hashlib.sha256(abstract.encode()).hexdigest() == row["abstract_sha256"],
                    f"MED abstract mismatch {doi}",
                )
            else:
                check(
                    row["archived_med_status"] == "exact_MED_record_without_abstract",
                    f"Empty archived abstract {doi}",
                )
            result[doi] = (
                "present" if item.get("title") else "absent_in_record",
                "present" if abstract else "absent_in_record",
            )
    return result


def write_table(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def publish(out, records, choices, inputs):
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "complete"
        stage.mkdir()
        write_table(stage / "per-key.tsv", records)
        write_table(stage / "representatives.tsv", choices)
        (stage / "inputs.sha256").write_text(
            "".join(f"{sha}  {path}\n" for path, sha in sorted(inputs.items()))
        )
        stage.rename(out)


def native_titles(raw_path, records, locators):
    """Inspect titles on numbered items whose DOI cell has a single indexed work."""
    examples = {}
    counts = Counter()
    for index, raw in iter_records(raw_path):
        for doi, hit in locators.get(index, ()):
            segments = hit["reference_pointer"].split("/")[2:]
            obj = raw
            for key in segments:
                obj = obj[int(key)] if isinstance(obj, list) else obj[key]
            value = obj["doi/url"]
            check(
                str(obj["@id"]) == hit["reference_id"]
                and value[hit["start_char"] : hit["end_char"]] == hit["raw_token"],
                f"Numbered title source differs at {hit['pointer']}",
            )
            title = obj.get("title")
            if isinstance(title, str) and title.strip():
                counts[doi] += 1
                examples.setdefault(
                    doi,
                    (
                        hit["reference_pointer"] + "/title",
                        hashlib.sha256(title.encode()).hexdigest(),
                    ),
                )
    for row in records:
        doi = row["doi"]
        row["titled_native_numbered_items"] = counts[doi]
        row["native_title_pointer"], row["native_title_sha256"] = examples.get(doi, ("", ""))


def run(root, raw_path, pin_file, out, target):
    inputs = {}
    source_pins = {}
    for line in pin_file.read_text().splitlines():
        sha256, name = line.split("  ", 1)
        check(name not in source_pins, f"Duplicate input pin {name}")
        source_pins[name] = sha256

    def pinned(path, expected=None):
        independent = source_pins[path]
        check(expected is None or expected == independent, f"Conflicting checksums for {path}")
        path = root / path
        value = digest(path)
        check(value == independent, f"Input checksum {path}")
        inputs[str(path.relative_to(root))] = value
        return path

    cover = keyed(
        (
            r
            for r in tables(pinned(f"{COVER}/full/work-witnesses.tsv.gz"))
            if r["scope"] == "all_keys"
        ),
        "doi",
    )
    remaining = {
        k
        for k, v in cover.items()
        if int(v["sole_or_all_pairs"]) and not int(v["already_enrolled_pairs"])
    }
    positives = keyed(tables(pinned(f"{DEPOSITS}/one-per-work.tsv")), "doi")
    check(
        all(
            r["represented_at_later_cutoff"] == "0" and r["outcome"] == "matched"
            for r in positives.values()
        )
        and positives.keys() <= remaining,
        "Deposit cutoff mismatch",
    )
    universe = remaining - positives.keys()
    check(universe and len(universe) + len(positives) == len(remaining), "Cutoff partition")
    keys = sorted(universe if target is None else {target})
    check(set(keys) <= universe, "Canary is outside the complement")
    deposit_screen = defaultdict(Counter)
    for row in tables(pinned(f"{DEPOSITS}/all-status.tsv")):
        if row["doi"] in universe:
            check(
                row["represented_at_later_cutoff"] == "0" and row["outcome"] != "matched",
                "Deposit overlap",
            )
            deposit_screen[row["doi"]][row["outcome"]] += 1
    med = keyed(tables(pinned(MED)), "doi")
    texts = keyed(tables(pinned(TEXT)), "doi")
    availability = page_availability(root, {k: med[k] for k in keys})
    spec = json.loads(pinned(f"{COVER}/inputs.json").read_bytes())
    paths = {k: pinned(s["file"], s["sha256"]) for k, s in spec.items() if k != "holdings"}
    with paths["census"].open() as stream:
        census = {int(line.split("\t", 1)[0]) for line in stream}
    check(len(census) == 835, "Census identity count")
    supplement = defaultdict(list)
    for r in tables(paths["supplement"]):
        supplement[r["doi"]].append(r)
    extra = {
        "catalogue level one": {
            r["ordinal"]: r for r in json.loads(pinned(CATALOGUE).read_bytes())["rows"]
        }
    }
    records, choices = [], []
    title_locators = defaultdict(list)
    with ExitStack() as stack:

        def connect(path):
            db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            stack.callback(db.close)
            db.row_factory = sqlite3.Row
            return db

        db = connect(paths["map"])
        raw_index = connect(pinned("doi-full.sqlite"))
        databases = {}
        for r in db.execute("select * from sources"):
            path = pinned(r["path_under_evidence_root"], r["sha256"])
            if path.suffix == ".sqlite":
                databases[r["family"]] = connect(path)
            elif r["family"] in {"BactoTraits field", "variable-Gram field"}:
                with gzip.open(path, "rt") as stream:
                    extra[r["family"]] = json.load(stream)
        for doi in keys:
            mirrors = [dict(r) for r in db.execute("select * from lookup where doi=?", (doi,))]
            for r in supplement[doi]:
                mirrors.append(
                    dict(
                        r,
                        ordinal=int(r["ordinal"]),
                        family="catalogue level one",
                        qualification=r["attribution"],
                        sole_or_all=int(r["attribution"] == "unique_source_field"),
                    )
                )
            strict = [r for r in mirrors if r["sole_or_all"]]
            check(
                len(mirrors)
                == int(cover[doi]["indexed_pairs"])
                == len({r["ordinal"] for r in mirrors})
                and len(strict) == int(cover[doi]["sole_or_all_pairs"])
                and all(r["ordinal"] not in census for r in strict),
                f"Physical mismatch {doi}",
            )
            occurrences = list(
                raw_index.execute(
                    "select * from doi_occurrences where normalized_doi=? order by record_index,pointer,start_char",
                    (doi,),
                )
            )
            native = {r["pointer"]: r for r in occurrences}
            for item in native.values():
                if item["role"] != "reference_doi":
                    continue
                other = raw_index.execute(
                    "select 1 from doi_occurrences where record_index=? and pointer=? and normalized_doi<>? limit 1",
                    (item["record_index"], item["pointer"], doi),
                ).fetchone()
                if not other:
                    title_locators[item["record_index"]].append((doi, item))
            classes, roles = Counter(), Counter()
            candidates = []
            for r in strict:
                field, pred, src, pos, refs = field_detail(r, databases, extra)
                numbered, other = [], []
                for ptr, ref_id in refs:
                    native_row = native.get(ptr)
                    check(native_row is not None, f"Native DOI witness {doi} {ptr}")
                    if native_row["role"] == "reference_doi":
                        check(
                            native_row["reference_id"] == ref_id,
                            f"Numbered reference ID {doi} {ptr}",
                        )
                        numbered.append((ptr, ref_id))
                    else:
                        other.append((ptr, ref_id))
                role = (
                    "numbered"
                    if not other
                    else ("numbered_and_other" if numbered else "other_mapped_item")
                )
                classes[field] += 1
                roles[role] += 1
                score = (
                    field == "collection identifier",
                    role != "numbered",
                    not single(r["qualification"]),
                    r["family"] != "released DOI",
                    r["ordinal"],
                )
                item = dict(
                    doi=doi,
                    ordinal=r["ordinal"],
                    occurrence_id=r["occurrence_id"],
                    row_sha256=r["row_sha256"],
                    field_group=field,
                    map_family=r["family"],
                    qualification=r["qualification"],
                    predicate=pred,
                    source_class=src,
                    source_positions=pack(pos),
                    citation_role=role,
                    numbered=pack(numbered),
                    mapped_other=pack(other),
                )
                candidates.append((score, item))
            candidates.sort(key=lambda x: x[0])
            picks = [candidates[0][1]]
            for diversify in (True, False):
                for _, item in candidates:
                    if len(picks) == 3:
                        break
                    if item not in picks and (
                        not diversify or all(x["field_group"] != item["field_group"] for x in picks)
                    ):
                        picks.append(item)
            for rank, item in enumerate(picks, 1):
                choices.append(dict(rank=rank, **item))
            row = med[doi]
            counts = Counter(r["role"] for r in occurrences)
            text = texts[doi]
            records.append(
                dict(
                    doi=doi,
                    acquisition_doi=text["acquisition_doi"],
                    first_ordinal=picks[0]["ordinal"],
                    first_field=picks[0]["field_group"],
                    first_role=picks[0]["citation_role"],
                    qualified_pairs=len(strict),
                    unqualified_pairs=len(mirrors) - len(strict),
                    qualified_field_counts=pack(classes),
                    qualified_role_counts=pack(roles),
                    nondeposit_pairs=sum(
                        v for k, v in classes.items() if k != "collection identifier"
                    ),
                    deposit_pairs=classes["collection identifier"],
                    type_screen_outcomes=pack(deposit_screen[doi]),
                    native_numbered_positions=counts["reference_doi"],
                    native_bibliography_positions=counts["bibliography_doi"],
                    retained_MED_title=availability[doi][0],
                    retained_MED_abstract=availability[doi][1],
                    prior_text_route=text["text_route"],
                    MED_pmid=row["pmid"],
                    MED_member=row["response_file"],
                    MED_result_index=row["result_index"],
                    MED_page_sha=row["page_sha"],
                    MED_abstract_sha=row["abstract_sha256"],
                )
            )
    check(source_pins[str(raw_path.resolve())] == RAW_SHA, "Frozen raw source pin differs")
    native_titles(raw_path, records, title_locators)
    inputs[str(raw_path.resolve())] = RAW_SHA
    publish(out, records, choices, inputs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("raw_bacdive", type=Path)
    parser.add_argument("source_pins", type=Path, help="Local SHA-256 list for the sealed inputs")
    parser.add_argument("output", type=Path)
    parser.add_argument("--doi")
    args = parser.parse_args()
    run(args.root, args.raw_bacdive, args.source_pins, args.output, args.doi)
