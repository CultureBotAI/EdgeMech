"""Project unresolved native PMID items onto frozen physical and case-record evidence.

Inputs: a SHA-pinned file manifest, effective-item field, optional single PMID.
Outputs: record and item worklists plus cohort coverage counts. 2026-12-13.
"""

import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import duckdb


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(path, *, header=False):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        if not header:
            yield from csv.reader(stream, delimiter="\t")
            return
        reader = csv.DictReader(stream, delimiter="\t")
        fields = reader.fieldnames
        require(fields and all(fields) and len(fields) == len(set(fields)), f"Invalid header in {path}")
        for item in reader:
            require(None not in item and None not in item.values(),
                    f"Unexpected field count in {path} at line {reader.line_num}")
            yield item


def emit(path, fields, data):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def read_pins(manifest):
    paths = {}
    for name, entry in json.loads(manifest.read_text()).items():
        path = (manifest.parent / entry["path"]).resolve()
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual == entry["sha256"], f"Invalid {name} source digest")
        paths[name] = path
    return paths


def record_pointer(pointer):
    leading, separator, rest = pointer.partition("/")
    index, slash, field = rest.partition("/")
    require(leading == "" and separator and slash and field and index.isascii() and index.isdecimal()
            and str(int(index)) == index, f"Invalid native item pointer {pointer}")
    return "/" + index


def native_items(paths, effective, pilot):
    raw, by_pointer, by_record = {}, {}, {}

    def check_record(root, identifier):
        require(identifier > 0 and by_pointer.setdefault(root, identifier) == identifier
                and by_record.setdefault(identifier, root) == root, f"Conflicting record ID at {root}")

    for pointer, record, pmid, role, has_doi in rows(paths["native"]):
        require(pointer not in raw and has_doi == "0", f"Invalid raw position {pointer}")
        check_record(record_pointer(pointer), int(record))
        raw[pointer] = (int(record), pmid, role)
    seen, selected = set(), []
    for item in rows(paths["effective"], header=True):
        pointer, pmid = item["item_pointer"], item["pmid"]
        require(pointer not in seen, f"Duplicate effective position {pointer}")
        seen.add(pointer)
        root, role = record_pointer(pointer), item["native_role"]
        require(role in {"reference", "bibliography"} and pmid.isascii() and pmid.isdecimal()
                and int(pmid) > 0 and item["record_pointer"] == root,
                f"Invalid native identity {pointer}")
        for field in ("native_bacdive_id", "v11_bacdive_id"):
            if item.get(field):
                check_record(root, int(item[field]))
        if pointer in raw:
            record, raw_pmid, raw_role = raw[pointer]
            require(raw_pmid == pmid and raw_role == role, f"Native mismatch {pointer}")
        else:
            require(item[effective], f"Missing unresolved native position {pointer}")
        if item[effective]:
            continue
        if not pilot or pmid == pilot:
            selected.append(dict(pmid=pmid, item_pointer=pointer, native_role=role, bacdive_id=record))
    require(raw.keys() <= seen, "A previously unresolved native position is missing from the effective stream")
    require(selected, "Empty unresolved selection")
    return sorted(selected, key=lambda i: (int(i["pmid"]), i["bacdive_id"], i["item_pointer"]))


def census_maps(paths):
    ledgers = {}
    for name in ("registered", "public", "mixed"):
        ledger = {}
        for number, urn, digest, role in rows(paths[name]):
            ordinal = int(number)
            require(ordinal not in ledger, f"Duplicate {name} ordinal {ordinal}")
            ledger[ordinal] = (urn, digest)
        require(len({identity[0] for identity in ledger.values()}) == len(ledger),
                f"Duplicate {name} occurrence ID")
        ledgers[name] = ledger
    for previous, current in (("registered", "public"), ("public", "mixed")):
        require(ledgers[previous].items() <= ledgers[current].items(), "Census nesting mismatch")
    predicates = {}
    for number, urn, digest, role, predicate, source in rows(paths["predicates"]):
        ordinal = int(number)
        require(ordinal not in predicates and ledgers["mixed"].get(ordinal) == (urn, digest),
                f"Invalid census predicate identity {ordinal}")
        predicates[ordinal] = predicate
    require(predicates.keys() == ledgers["mixed"].keys(), "Incomplete census predicates")
    return ledgers, predicates


def measure(paths, selected, ledger, predicates):
    records = {i["bacdive_id"] for i in selected}
    data = {record: dict(bacdive_id=record, other_doi_keys=0, eligible_originals=0,
                         retained_originals=0, representative_ordinal=None,
                         first_outside_mixed_ordinal=None) for record in records}
    for item in data.values():
        for name in ledger:
            item[f"bridge_{name}"] = item[f"case_record_{name}"] = 0

    # Drive the population from every unresolved record, including those absent
    # from the DOI index. Multiple locators can belong to one physical original.
    scope = json.loads(paths["eligibility"].read_text())
    with paths["bridge"].open("rb") as stream:
        bridge_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    require(scope["bridge_sha256"] == bridge_sha and scope["phase"] == "full"
            and scope["first_row"] == 1 and scope["last_row"] == scope["graph_occurrences"]["gross"]["input_rows"]
            and scope["graph_occurrences"]["excluded"]["any_explicit_locator"] == 0,
            "Physical bridge falls outside the eligibility certificate")
    with duckdb.connect() as db:
        db.execute("CREATE TABLE target(record BIGINT PRIMARY KEY)")
        db.executemany("INSERT INTO target VALUES (?)", [(r,) for r in sorted(records)])
        physical = db.execute("""
            WITH links AS (
                SELECT DISTINCT b.bacdive_id, b.row_number, b.occurrence_id
                FROM read_parquet(?) b JOIN target t ON b.bacdive_id = t.record
            )
            SELECT l.*, e.ordinal IS NULL AS retained
            FROM links l LEFT JOIN read_csv(?, header=false, columns={'ordinal':'BIGINT'}) e
                 ON l.row_number=e.ordinal
            ORDER BY l.row_number
        """, [str(paths["bridge"]), str(paths["excluded"])]).fetchall()
    ordinals, urns = set(), set()
    reverse = {v[0]: k for k, v in ledger["mixed"].items()}
    bridge_cases = set()
    for record, number, urn, retained in physical:
        require(number not in ordinals and urn not in urns and urn and
                scope["first_row"] <= number <= scope["last_row"],
                f"Ambiguous physical identity {number}")
        ordinals.add(number)
        urns.add(urn)
        item = data[record]
        item["eligible_originals"] += 1
        if number in ledger["mixed"] or urn in reverse:
            require(reverse.get(urn) == number and ledger["mixed"][number][0] == urn
                    and (predicates[number] != "biolink:subclass_of") == retained,
                    f"Physical/census disagreement {number}")
        if not retained:
            continue
        item["retained_originals"] += 1
        if item["representative_ordinal"] is None:
            item["representative_ordinal"] = number
        if number in ledger["mixed"]:
            bridge_cases.add((record, number))
        elif item["first_outside_mixed_ordinal"] is None:
            item["first_outside_mixed_ordinal"] = number
        for name, ids in ledger.items():
            item[f"bridge_{name}"] += int(number in ids)

    contexts = set()
    for case in rows(paths["case_records"], header=True):
        record, number = int(case["bacdive_id"]), int(case["ordinal"])
        require((record, number) not in contexts and ledger["mixed"].get(number) ==
                (case["occurrence_id"], case["row_sha256"]), f"Invalid case/record {record}/{number}")
        contexts.add((record, number))
        if record in data and predicates[number] != "biolink:subclass_of":
            for name, ids in ledger.items():
                data[record][f"case_record_{name}"] += int(number in ids)
    require(bridge_cases <= contexts, "A documented bridge original has no case-record route")
    keys = defaultdict(set)
    for row in rows(paths["record_dois"], header=True):
        record = int(row["bacdive_id"])
        if record in data:
            doi = row["doi"]
            require(doi and doi not in keys[record], f"Duplicate or empty DOI on record {record}")
            keys[record].add(doi)
    doi_checked = set()
    for row in rows(paths["doi_record_counts"], header=True):
        record = int(row["bacdive_id"])
        if record in data:
            counts = data[record]
            require(record not in doi_checked and int(row["original_count"]) == counts["eligible_originals"]
                    and int(row["retained_count"]) == counts["retained_originals"]
                    and int(row["retained_documented"]) == counts["bridge_mixed"],
                    f"Disagreement with the DOI-linked record index {record}")
            doi_checked.add(record)
    require(doi_checked == set(keys), "Indexed DOI record sets differ")
    for record, values in keys.items():
        data[record]["other_doi_keys"] = len(values)
    return data


def run(manifest, effective_column, output, pilot=None):
    paths = read_pins(manifest)
    items = native_items(paths, effective_column, pilot)
    ledger, predicates = census_maps(paths)
    record = measure(paths, items, ledger, predicates)
    summary = []
    all_pmids = {p["pmid"] for p in items}
    for route in ("bridge", "case_record"):
        for name, cohort in ledger.items():
            outside = {r for r, v in record.items() if not v[f"{route}_{name}"]}
            covered_pmids = {p["pmid"] for p in items if p["bacdive_id"] not in outside}
            summary.append(dict(route=route, cohort=name, ledger_originals=len(cohort),
                                positions=len(items), records=len(record), pmids=len(all_pmids),
                                records_outside=len(outside), pmids_entirely_outside=len(all_pmids-covered_pmids),
                                positions_on_outside_records=sum(p["bacdive_id"] in outside for p in items)))
    output.mkdir(parents=True, exist_ok=False)
    record_rows = [record[r] for r in sorted(record)]
    positions = [{**p, **record[p["bacdive_id"]]} for p in items]
    emit(output / "records.tsv", record_rows[0].keys(), record_rows)
    emit(output / "positions.tsv", positions[0].keys(), positions)
    emit(output / "coverage.tsv", summary[0].keys(), summary)
    emit(output / "outside-pmids.tsv", ["pmid"], (dict(pmid=p) for p in sorted(
        all_pmids - {i["pmid"] for i in items if record[i["bacdive_id"]]["case_record_mixed"]}, key=int)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--effective-column", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pmid")
    arguments = parser.parse_args()
    run(arguments.manifest, arguments.effective_column, arguments.output, arguments.pmid)
