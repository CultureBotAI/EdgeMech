"""Locate frozen BacDive citation items on eligible EdgeMech originals, 2026-12-12.

Inputs are the literal DOI export, v10 item decisions and the 773 record cover.
The 774 census adds a case with no BacDive record locator. Run pilot then full
against the private evidence root. Outputs are private TSVs and a count summary.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

import pyarrow as pa
import pyarrow.parquet as pq
from append_pubmed_doi_spellings_20261211 import as_tsv
from bacdive_private_report_20261210 import publish
from cover_bacdive_citation_records_20261212 import CONTROL
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from join_portable_doi_census_20261211 import (
    checked_source,
    external_item_decisions,
    read_snapshot,
    tsv_rows,
)
from verify_bacdive_med_completeness_20261210 import require

SNAPSHOT = ("doi-census-coverage-774-journal-v10-20261212/snapshot.json",
            "ebed4377f5348c0aaf56fc5586dd69edecc4de681aa56f5c0c169cf839260618")
COVER = ("citation-record-cover-773-20261212/verified/doi-record-witnesses.tsv.gz",
         "16d420ef6701242b15091502f51f9a2eea88a68b424b3ff8b5b812ca4b107f56")
RECORDS = ("bacdive-work-occurrence-index-20261212/verified/work-records.tsv.gz",
           "7838f9dee02536ab9b6a80574209e07fb10b909533c3aad1d94ba4a959d69dba")
MENTIONS = ("all-bacdive-doi-locators/full/mentions.parquet",
            "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa")
WITNESSES = ("all-bacdive-doi-locators/full/witnesses.parquet",
             "0e17b1d3d6e9d9d6465ca0cda051a3faaf050adda1132e709b369377c75c55bc")


class CitationPosition(NamedTuple):
    doi: str
    route: str
    bacdive_id: int
    item_pointer: str
    doi_pointer: str
    raw_doi_token: str
    start_char: int | None
    end_char: int | None
    native_pmid_fields: str
    attributed_pmid: str
    reference_id: str
    cover_status: str
    eligible_ordinal: int
    occurrence_id: str


def parquet_rows(root, pin, columns):
    reader = pq.ParquetFile(pa.BufferReader(checked_source(root, pin)))
    for batch in reader.iter_batches(columns=columns, batch_size=8192):
        yield from batch.to_pylist()


def literal_positions(root, selected):
    cols = ("normalized_doi", "role", "bacdive_id", "record_index", "pointer", "raw_token",
            "start_char", "end_char", "reference_id", "reference_pointer", "release_ordinal",
            "occurrence_id")
    for row in parquet_rows(root, MENTIONS, cols):
        key = row["normalized_doi"]
        if selected and key != selected:
            continue
        field = row["pointer"]
        item, name = field.rsplit("/", 1)
        role = row["role"]
        require((role == "reference_doi" and name == "doi~1url" and item == row["reference_pointer"])
                or (role == "bibliography_doi" and name == "DOI"), "Literal pointer or role differs")
        token = row["raw_token"]
        start, end = row["start_char"], row["end_char"]
        require(start >= 0 and end - start == len(token), "Literal character span differs")
        yield (key, role, row["record_index"], row["bacdive_id"], item, field, token, start, end,
               "", "", row["reference_id"] or "", (row["release_ordinal"], row["occurrence_id"]))


def external_positions(root, snapshot, selected):
    inputs = snapshot.inputs
    lookup = list(tsv_rows(checked_source(root, inputs["lookup"])))
    native = json.loads(gzip.decompress(checked_source(root, inputs["native_items"])))["rows"]
    later = list(tsv_rows(checked_source(root, inputs["later_items"])))
    annales = {k.removeprefix("annales_"): (v[1], checked_source(root, v))
               for k, v in inputs.items() if k.startswith("annales_")}
    decisions, _ = external_item_decisions(lookup, native, later, snapshot,
                                          checked_source(root, inputs["serial_decision"]), annales,
                                          checked_source(root, inputs["journal_issue_decision"]))
    native_by_pointer = {r["item_pointer"]: r for r in native}
    title_ids = {r["numbered_title_pointer"]: r["numbered_title_reference_id"]
                 for r in lookup if r["numbered_title_pointer"]}
    for item, (record, key, role, pmid) in decisions.items():
        if selected and selected != key:
            continue
        identifier = None
        fields = ""
        ref = ""
        if role == "record_numbered_title":
            ref = title_ids[item]
        else:
            source = native_by_pointer[item]
            identifier = source["bacdive_id"]
            typed = source["native_pmid_fields"]
            require(typed and all(str(v) == pmid for v in typed.values()), "Native PMID value differs")
            fields = json.dumps(typed, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        yield (key or "", role, int(record[1:]), identifier, item, "", "", None, None, fields,
               pmid if key else "", ref, None)


def locate(positions, cover, records, seen):
    rows = []
    for key, role, index, supplied_id, item, field, token, start, end, pmids, pmid, ref, original in positions:
        identifier, ordinal, occurrence = records[index]
        require(item.startswith(f"/{index}/") and supplied_id in (None, identifier),
                "Citation item refers to a different native record")
        if original:
            require(original == (ordinal, occurrence), "Literal release witness differs")
        status = "unresolved"
        if key:
            selected = cover[key]
            seen[key, identifier].add(role)
            status = "other_record"
            if identifier == int(selected["bacdive_id"]):
                status = selected["record_status"]
                ordinal, occurrence = int(selected["eligible_ordinal"]), selected["occurrence_id"]
        rows.append(CitationPosition(key, role, identifier, item, field, token, start, end, pmids,
                                     pmid, ref, status, ordinal, occurrence))
    return rows


def measure(root, selected=None):
    snapshot = read_snapshot(root / SNAPSHOT[0], SNAPSHOT[1])
    cover = {r["doi"]: r for r in tsv_rows(checked_source(root, COVER))}
    require(len(cover) == snapshot.doi_keys, "Incomplete record-cover table")
    records = {
        r["record_index"]: (r["bacdive_id"], r["release_ordinal"], r["occurrence_id"])
        for r in parquet_rows(root, WITNESSES, ["record_index", "bacdive_id", "release_ordinal", "occurrence_id"])
    }
    seen = defaultdict(set)
    rows = locate(literal_positions(root, selected), cover, records, seen)
    rows.extend(locate(external_positions(root, snapshot, selected), cover, records, seen))
    expected = {(r["doi"], int(r["bacdive_id"])): set(r["source_roles"].split("|"))
                for r in tsv_rows(checked_source(root, RECORDS)) if not selected or r["doi"] == selected}
    require(seen == expected, "Citation positions disagree with native record and source-role index")
    keys = {key for key, _ in seen}
    require(keys == ({selected} if selected else set(cover)), "DOI roster differs")
    for key in keys:
        c = cover[key]
        require(seen[key, int(c["bacdive_id"])] == set(c["source_roles"].split("|")),
                "Citation evidence missing on the chosen cover record")
    # DOI, record, item, field and literal span define a position within a route.
    rows.sort(key=lambda r: (r.doi, r.bacdive_id, r.item_pointer, r.route, r.doi_pointer, r.start_char))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    pilot = measure(args.root, CONTROL)
    require(len(pilot) == 1 and pilot[0].doi_pointer == "/14241/External links/literature/13/DOI"
            and pilot[0].item_pointer == "/14241/External links/literature/13"
            and (pilot[0].raw_doi_token, pilot[0].start_char, pilot[0].end_char) == (CONTROL, 0, 28)
            and pilot[0].eligible_ordinal == 321927, "Index pilot differs")
    pilot_bytes = as_tsv(CitationPosition._fields, pilot)
    if args.phase == "pilot":
        publish(args.out / "pilot.tsv", pilot_bytes, allow_identical=True)
        return
    require((args.out / "pilot.tsv").read_bytes() == pilot_bytes, "Saved pilot differs")
    rows = measure(args.root)
    counts = Counter(r.route for r in rows)
    without_doi = sum(not r.doi for r in rows)
    require([r for r in rows if r.doi == CONTROL] == pilot and len(rows) == 233185
            and without_doi == 1223 and counts == {"reference_doi": 173899, "bibliography_doi": 57456,
            "record_pmid_only_reference": 1, "record_pmid_only_bibliography": 1826,
            "record_numbered_title": 3}, "Full counts or control differ")
    publish(args.out / "positions.tsv.gz", gzip_bytes(as_tsv(CitationPosition._fields, rows)), allow_identical=True)
    summary = dict(rows=len(rows), doi_keys=85133, unassigned_pmid_items=without_doi,
                   rows_by_route=counts, rows_by_cover_status=Counter(r.cover_status for r in rows),
                   prior_cover_census=773, current_census=774)
    publish(args.out / "summary.json", json.dumps(summary, indent=2, sort_keys=True).encode()+b"\n",
            allow_identical=True)


if __name__ == "__main__":
    main()
