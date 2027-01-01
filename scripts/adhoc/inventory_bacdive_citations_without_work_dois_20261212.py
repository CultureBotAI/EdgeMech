"""Inspect native citations on records outside the v11 work roster, 2026-12-12.

Inputs are the frozen BacDive array, September locator and witness tables, v11
work records and the 794-original ledger. Write an M1 source-accounting report
for EdgeMech #321. Source fields and exact record identifiers stay private.
"""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from collections import Counter
from pathlib import Path

import duckdb
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

PINS = {
    "all-bacdive-doi-locators/full/witnesses.parquet": "0e17b1d3d6e9d9d6465ca0cda051a3faaf050adda1132e709b369377c75c55bc",
    "bacdive-work-occurrence-v11-census794-20261212/full/work-records.tsv.gz": "ef5d5d227074373b08022ffe05ec227ae0def23a5e1d6d960d0f0537063f050e",
    "bridge-full/locators.parquet": "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b",
    "task202-citation-attachment-303-20261212/index-794.tsv": "4e3464fa2eb64bd1a364cbfb37c3f85a7e8d46e2b53553fca33fe19607fbe4c6",
}
PILOT = 1198
PILOT_SHA256 = "655801045cf3f683864f957dd745ddc3a149cf69fedd2f75ffb5665d6735a8a9"


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def reference_counts(value, counts):
    if isinstance(value, list):
        for element in value:
            reference_counts(element, counts)
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "@ref":
                for token in child if isinstance(child, list) else [child]:
                    counts[str(token)] += 1
            else:
                reference_counts(child, counts)


def objects(parent, field, pointer):
    """Accept the two native shapes and fail visibly on an unfamiliar item."""
    value = parent.get(field)
    if value is None:
        return
    if isinstance(value, dict):
        yield f"{pointer}/{field}", value
    else:
        require(isinstance(value, list), f"Unexpected collection at {pointer}/{field}")
        for index, item in enumerate(value):
            require(isinstance(item, dict), f"Unexpected item at {pointer}/{field}/{index}")
            yield f"{pointer}/{field}/{index}", item


def source_item(pointer, item):
    identity = {key: value for key, value in item.items() if
                key.lower() in {"@id", "doi/url", "doi", "url", "pubmed-id", "pubmed", "pmid"}}
    return {"pointer": pointer, "keys": sorted(item), "identifiers": identity,
            "item_projection_sha256": hashlib.sha256(encoded(item)).hexdigest()}


def sources(index, record):
    base = f"/{index}"
    counts = Counter()
    reference_counts(record, counts)
    numbered = []
    ids = Counter()
    for pointer, item in objects(record, "Reference", base):
        ref_id = item.get("@id")
        row = source_item(pointer, item)
        row["same_record_ref_tokens"] = counts[str(ref_id)] if ref_id is not None else 0
        numbered.append(row)
        if ref_id is not None:
            ids[str(ref_id)] += 1
    bibliography = [source_item(p, entry)
                    for link, container in objects(record, "External links", base)
                    for p, entry in objects(container, "literature", link)]
    return {"raw_index": index, "numbered": numbered, "bibliography": bibliography,
            "ref_tokens": sum(counts.values()),
            "tokens_with_one_numbered_item": sum(n for token, n in counts.items() if ids[token] == 1),
            "tokens_with_multiple_numbered_items": sum(n for token, n in counts.items() if ids[token] > 1)}


def population(db, folder, pilot):
    db.execute("""CREATE TEMP TABLE gap AS
        SELECT record_index, bacdive_id FROM read_parquet(?)
        ANTI JOIN (SELECT DISTINCT raw_record_index AS record_index, bacdive_id
                   FROM read_csv(?, delim='\t', header=true)) USING(record_index,bacdive_id)""",
               [str(folder / "witnesses.parquet"), str(folder / "work-records.tsv.gz")])
    require(db.execute("SELECT count(*),count(DISTINCT bacdive_id) FROM gap").fetchone()
            == (942, 942), "Different v11 uncovered records")
    if pilot:
        db.execute("DELETE FROM gap WHERE bacdive_id != ?", [PILOT])
    db.execute("""CREATE TEMP TABLE originals AS
        SELECT DISTINCT l.bacdive_id, l.row_number, l.occurrence_id FROM read_parquet(?) l
        JOIN gap USING(bacdive_id)""", [str(folder / "locators.parquet")])
    n, unique = db.execute("SELECT count(*),count(DISTINCT row_number) FROM originals").fetchone()
    require(n == unique and (pilot or n == 38584), "Ambiguous or unexpected release population")
    db.execute("CREATE TEMP TABLE census AS SELECT * FROM read_csv(?, delim='\t',header=true)",
               [str(folder / "index-794.tsv")])
    require(db.execute("""SELECT count(*) FROM originals JOIN census ON row_number=ordinal
                          WHERE originals.occurrence_id != census.occurrence_id""").fetchone() == (0,),
            "Census occurrence mismatch")
    rows = db.execute("""SELECT gap.bacdive_id, gap.record_index, count(o.row_number), min(o.row_number),
        list(c.ordinal ORDER BY c.ordinal) FILTER (WHERE c.ordinal IS NOT NULL)
        FROM gap LEFT JOIN originals o USING(bacdive_id) LEFT JOIN census c ON c.ordinal=o.row_number
        GROUP BY gap.bacdive_id, gap.record_index ORDER BY gap.record_index""").fetchall()
    return {index: {"bacdive_id": bid, "eligible_originals": count, "first_ordinal": first,
                    "census_ordinals": census or []} for bid, index, count, first, census in rows}


def run(args):
    prior = None
    if args.verified_pilot:
        prior = args.verified_pilot.read_bytes()
        require(hashlib.sha256(prior).hexdigest() == PILOT_SHA256, "Unverified pilot")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as scratch, duckdb.connect() as db:
        folder = Path(scratch)
        for name, pin in PINS.items():
            local = folder / Path(name).name
            shutil.copyfile(args.root / name, local)
            with local.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == pin, f"Wrong input {name}")
        selected = population(db, folder, args.pilot)
    data = []
    for index, record in iter_records(args.raw):
        if index in selected:
            row = selected[index]
            require(row["bacdive_id"] == record["General"]["BacDive-ID"], "Raw record mismatch")
            data.append({**row, **sources(index, record)})
    require(len(data) == len(selected), "Incomplete native inventory")
    control, = [row for row in data if row["bacdive_id"] == PILOT]
    ref, = control["numbered"]
    require(control["raw_index"] == 1095 and control["first_ordinal"] == 919570
            and not control["bibliography"] and ref["identifiers"] == {
                "@id": 4845, "doi/url": "https://www.dsmz.de/collection/catalogue/details/culture/DSM-12833"}
            and ref["same_record_ref_tokens"] > 0, "Unreproduced source control")
    report = {"phase": "pilot" if args.pilot else "full", "raw_sha256": RAW_SHA,
              "input_sha256": PINS, "records": data}
    if prior is not None:
        expected = {**report, "phase": "pilot", "records": [control]}
        require(prior == encoded(expected), "Pilot bytes differ")
    save_once(args.out, encoded(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    os.umask(0o077)
    run(parser.parse_args())
