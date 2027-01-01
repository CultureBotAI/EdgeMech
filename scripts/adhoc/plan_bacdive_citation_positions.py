"""Map individual BacDive citation positions to eligible record witnesses (2026-12-12).

For the September review coverage audit. Takes a JSON manifest of pinned input
files (path and SHA-256 for each named source) and a new output directory.
An optional raw record index exercises the same export on one real record.

The manifest maps ledger, case_records, chosen, deposits, other, witnesses,
mentions, roster, pmid_items and pmid_inventory to {"path": "...", "sha256": "..."} objects.
Relative paths resolve from the manifest. The headerless ledger, case-record
crosswalk and field selections must use the same cutoff. The two Parquet
files come from the literal DOI position export. The roster and PMID sidecar
use the v11 columns. Output positions retain the source container and spelling.
A record representative locates that record; other selected edges on the same
record remain individual entries in the planned_field_ordinals column.
"""

import argparse
import csv
import gzip
import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import duckdb


def tsv(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def identity(row):
    return int(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def index_from_pointer(pointer):
    parts = pointer.split("/")
    if len(parts) < 3 or parts[0] or not parts[1].isdecimal():
        raise ValueError(f"Invalid raw record pointer: {pointer}")
    return int(parts[1])


def require(condition, description):
    if not condition:
        raise ValueError(description)


def input_paths(manifest):
    paths = {}
    for label, item in json.loads(manifest.read_text()).items():
        path = manifest.parent / item["path"]
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        require(digest == item["sha256"], f"Input digest mismatch: {label}")
        paths[label] = path
    return paths


def field_choices(paths, records):
    selected = {}
    for row in tsv(paths["chosen"]):
        require(row["doi"] not in selected, "Repeated planned field DOI")
        selected[row["doi"]] = identity(row)
    require(len(set(x[0] for x in selected.values())) == len(selected), "Repeated field ordinal")
    located = {}
    references = {}
    for label in ("deposits", "other"):
        for row in tsv(paths[label]):
            if label == "other" and row["rank"] != "1":
                continue
            key = row["doi"]
            require(
                key not in located and selected.get(key) == identity(row), f"Field choice: {key}"
            )
            if label == "deposits":
                idx = index_from_pointer(row["item_pointer"])
                require(records[idx][0] == int(row["bacdive_id"]), f"Deposit ID: {key}")
                numbered = [(row["native_doi_path"], row["owner_ref"])]
            else:
                numbered = json.loads(row["numbered"])
                indices = {index_from_pointer(pointer) for pointer, _ in numbered}
                require(len(indices) == 1, f"Ambiguous source record for {key}")
                idx = indices.pop()
            located[key] = idx
            references[key] = [(ptr, str(ref)) for ptr, ref in numbered]
    require(located.keys() == selected.keys(), "Incomplete field sources")
    return selected, located, references


def export(paths, output, only):
    with duckdb.connect() as con:
        raw_records = con.execute(
            "SELECT record_index, bacdive_id, release_ordinal, occurrence_id, row_sha256 "
            "FROM read_parquet(?) ORDER BY record_index",
            [str(paths["witnesses"])],
        ).fetchall()
        literal = con.execute(
            "SELECT record_index, bacdive_id, pointer, start_char, end_char, role, "
            "normalized_doi, raw_token, reference_id FROM read_parquet(?) "
            "WHERE (? IS NULL OR record_index = ?) ORDER BY record_index, pointer, start_char",
            [str(paths["mentions"]), only, only],
        ).fetchall()
    records = {
        idx: (record_id, (ordinal, occurrence, digest))
        for idx, record_id, ordinal, occurrence, digest in raw_records
    }
    by_id = {record_id: idx for idx, (record_id, _) in records.items()}
    require(len(raw_records) == len(records) == len(by_id), "Duplicated raw record or BacDive ID")
    if only is not None:
        require(only in records, "Unknown pilot record")
    selected, located, references = field_choices(paths, records)
    planned = defaultdict(list)
    for key, idx in located.items():
        require(idx in records, f"Field record without a release witness: {idx}")
        planned[idx].append((selected[key], key))
    known = defaultdict(list)
    for row in tsv(paths["case_records"]):
        record_id = int(row["bacdive_id"])
        require(record_id in by_id, f"Unknown BacDive case-record ID: {record_id}")
        known[by_id[record_id]].append(identity(row))
    census = {}
    with paths["ledger"].open() as stream:
        for ordinal, occurrence, digest, _ in csv.reader(stream, delimiter="\t"):
            ordinal = int(ordinal)
            require(ordinal not in census, "Duplicate ledger ordinal")
            census[ordinal] = (ordinal, occurrence, digest)
    require(
        all(census.get(x[0]) == x for group in known.values() for x in group),
        "Case-record identity differs from the ledger",
    )
    require(not any(x[0] in census for x in selected.values()), "Field case already documented")
    for _, witness in records.values():
        if witness[0] in census:
            require(census[witness[0]] == witness, "Witness/ledger drift")

    def in_scope(idx):
        return only is None or idx == only

    pos = []
    numbered_mentions = set()
    for idx, rid, pointer, start, end, role, doi, token, ref in literal:
        require(records[idx][0] == rid and idx == index_from_pointer(pointer), "Literal ID drift")
        pos.append((idx, "literal", pointer, start, end, role, doi, token, ""))
        if role == "reference_doi":
            numbered_mentions.add((idx, doi, pointer, ref))
    native_pmids = Counter()
    with gzip.open(paths["pmid_inventory"], "rt", encoding="utf-8") as stream:
        for item in json.load(stream)["rows"]:
            for pmid in item["pmids"]:
                native_pmids[
                    item["item"], int(item["bacdive_id"]), item["source_role"], str(pmid)
                ] += 1
    supplied_pmids = Counter()
    for row in tsv(paths["pmid_items"]):
        ptr = row["item_pointer"]
        idx = index_from_pointer(ptr)
        rid = int(row["v11_bacdive_id"])
        supplied_pmids[ptr, rid, row["native_role"], row["pmid"]] += 1
        if in_scope(idx):
            require(records[idx][0] == rid, "PMID item's record mismatch")
            pos.append(
                (
                    idx,
                    "pmid_item",
                    ptr,
                    "",
                    "",
                    row["native_role"],
                    row["v11_effective_doi"],
                    "",
                    row["pmid"],
                )
            )
    require(supplied_pmids == native_pmids, "Sidecar differs from native PMID item inventory")
    roster = set()
    expected = Counter()
    for row in tsv(paths["roster"]):
        key = row["doi"]
        require(key not in roster, "Duplicate DOI roster key")
        roster.add(key)
        for col, typ, role in [
            ("literal_numbered_reference_mentions", "literal", "reference_doi"),
            ("literal_bibliography_mentions", "literal", "bibliography_doi"),
            ("v11_pmid_only_numbered_reference_items", "pmid_item", "reference"),
            ("v11_pmid_only_bibliography_items", "pmid_item", "bibliography"),
            ("numbered_title_items", "title_item", "reference"),
        ]:
            expected[key, typ, role] += int(row[col] or 0)
        if int(row["numbered_title_items"] or 0):
            ptr = row["numbered_title_pointer"]
            idx = index_from_pointer(ptr)
            if in_scope(idx):
                pos.append(
                    (
                        idx,
                        "title_item",
                        ptr,
                        "",
                        "",
                        "reference",
                        key,
                        "",
                        row["numbered_title_attributed_pmid"],
                    )
                )
    observed = Counter((p[6], p[1], p[5]) for p in pos if p[6])
    literal_items = {p[2].rsplit("/", 1)[0] for p in pos if p[1] == "literal"}
    attributed_items = [p[2] for p in pos if p[1] != "literal"]
    require(
        len(attributed_items) == len(set(attributed_items))
        and literal_items.isdisjoint(attributed_items),
        "Native item overlaps citation series",
    )
    if only is None:
        require(observed == expected, "Per-DOI native and attributed position counts differ")
        require({k[0] for k in observed} == roster, "Roster coverage mismatch")
    require(
        len({(p[0], p[1], p[2], p[3], p[4]) for p in pos}) == len(pos),
        "Nonunique citation position within its native or attributed source series",
    )
    require(
        all(
            (idx, key, ptr, ref) in numbered_mentions
            for key, idx in located.items()
            if in_scope(idx)
            for ptr, ref in references[key]
        ),
        "Field DOI, reference ID or numbered pointer differs from the literal position",
    )
    routes = {}
    representatives = {}
    for idx in sorted({p[0] for p in pos}):
        witness = records[idx][1]
        if known[idx]:
            route, chosen = "documented_record", min(known[idx])
        elif witness[0] in census:
            route, chosen = "documented_witness", witness
        elif planned[idx]:
            route, chosen = "planned_field_record", min(planned[idx])[0]
        else:
            route, chosen = "additional_record_witness", witness
        require(all(chosen), f"Incomplete physical witness for record {idx}")
        routes[idx], representatives[idx] = route, chosen
    pos.sort(key=lambda p: (p[0], p[1], p[2], p[3]))
    counts = Counter()
    work_routes = defaultdict(set)
    with (output / "positions.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(
            (
                "raw_index",
                "bacdive_id",
                "series",
                "pointer",
                "start_char",
                "end_char",
                "source_role",
                "doi",
                "raw_doi_spelling",
                "pmid",
                "record_route",
                "representative_ordinal",
            )
        )
        for idx, series, ptr, start, end, role, key, token, pmid in pos:
            kind = "pmid_with_doi" if series == "pmid_item" and key else series
            if kind == "pmid_item":
                kind = "pmid_unresolved"
            counts[idx, kind] += 1
            if key:
                work_routes[routes[idx]].add(key)
            writer.writerow(
                (
                    idx,
                    records[idx][0],
                    series,
                    ptr,
                    start,
                    end,
                    role,
                    key,
                    token,
                    pmid,
                    routes[idx],
                    representatives[idx][0],
                )
            )
    kinds = ("literal", "pmid_with_doi", "pmid_unresolved", "title_item")
    with (output / "records.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(
            (
                "raw_index",
                "bacdive_id",
                "route",
                "representative_ordinal",
                "occurrence_id",
                "row_sha256",
                "planned_field_ordinals",
                *kinds,
            )
        )
        for idx, route in routes.items():
            writer.writerow(
                (
                    idx,
                    records[idx][0],
                    route,
                    *representatives[idx],
                    "|".join(str(x[0][0]) for x in sorted(planned[idx])),
                    *(counts[idx, kind] for kind in kinds),
                )
            )
    stages = []
    keys_so_far = set()
    for route in (
        "documented_record",
        "documented_witness",
        "planned_field_record",
        "additional_record_witness",
    ):
        indices = [idx for idx, value in routes.items() if value == route]
        new_keys = work_routes[route] - keys_so_far
        keys_so_far |= new_keys
        stages.append(
            {
                "route": route,
                "records": len(indices),
                "new_doi_keys": len(new_keys),
                **{kind: sum(counts[idx, kind] for idx in indices) for kind in kinds},
            }
        )
    summary = {
        "pilot_record_index": only,
        "census_originals": len(census),
        "field_choices_in_scope": sum(len(planned[idx]) for idx in routes),
        "distinct_keys": len(keys_so_far),
        "positions": len(pos),
        "stages": stages,
        "scope": "Record-level citation context. Planned edges are prospective.",
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--record-index", type=int)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists")
    paths = input_paths(args.inputs)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temporary:
        stage = Path(temporary) / "export"
        stage.mkdir()
        export(paths, stage, args.record_index)
        stage.rename(args.output)


if __name__ == "__main__":
    main()
