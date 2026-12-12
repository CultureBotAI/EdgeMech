"""Locate every v10 BacDive citation key on a native record, EdgeMech #321, 2026-12-12.

Read the frozen work index, locator bridge and 773-original census. Write one
physical witness per DOI and record-count bounds, with and without census credit.
"""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from append_pubmed_doi_spellings_20261211 import as_tsv
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from join_portable_doi_census_20261211 import tsv_rows
from update_work_occurrence_census_20261212 import PINS, encoded, ledger
from verify_bacdive_med_completeness_20261210 import checked_file, require

CENSUS = (
    "task169-census-282-20261212/handoff/exact-773.tsv",
    "7d558783949bac2514f71cc1cfad3758e3ed98ce012143b886c32772f7d25013",
)
CONTROL = "10.1001/archinte.159.13.1437"
COLUMNS = (
    "doi",
    "record_status",
    "bacdive_id",
    "eligible_ordinal",
    "occurrence_id",
    "distinct_native_records_for_key",
    "source_roles",
)


def verified_bridge(filename, expected):
    return pq.ParquetFile(pa.BufferReader(checked_file(filename, expected)))


def bridge_rows(db, bridge, ordinals):
    columns = ["row_number", "bacdive_id", "occurrence_id"]
    schema = pa.schema([bridge.schema_arrow.field(name) for name in columns])
    batches = pa.RecordBatchReader.from_batches(schema, bridge.iter_batches(columns=columns))
    db.register("record_bridge", batches)
    selected = pa.table({"ordinal": pa.array(sorted(ordinals), type=pa.int64())})
    db.register("chosen_ordinals", selected)
    rows = db.execute("""
        SELECT DISTINCT row_number, bacdive_id, occurrence_id FROM record_bridge
        JOIN chosen_ordinals ON row_number = ordinal
    """).fetchall()
    result = {ordinal: (record, occurrence) for ordinal, record, occurrence in rows}
    require(len(rows) == len(result), "Multiple BacDive or occurrence identities for one ordinal")
    return result


def select_records(membership, existing):
    """Credit existing witnesses, select unavoidable records, then maximize remaining gain."""
    remaining = {
        doi: records for doi, records in membership.items() if not existing.intersection(records)
    }
    required = {next(iter(records)) for records in remaining.values() if len(records) == 1}
    residual = {
        doi: records for doi, records in remaining.items() if not required.intersection(records)
    }
    by_record = defaultdict(set)
    for doi, records in residual.items():
        for record in records:
            by_record[record].add(doi)
    # A single new record can cover at most one key in this disjoint collection.
    conflicts = {
        doi: set().union(*(by_record[r] for r in records)) for doi, records in residual.items()
    }
    packed = []
    unexamined = set(residual)
    while unexamined:
        doi = min(unexamined, key=lambda k: (len(conflicts[k] & unexamined), k))
        packed.append(doi)
        unexamined.difference_update(conflicts[doi])
    chosen = []
    while by_record:
        record = min(by_record, key=lambda r: (-len(by_record[r]), r))
        chosen.append(record)
        for doi in tuple(by_record[record]):
            for other in residual[doi]:
                by_record[other].remove(doi)
                if not by_record[other]:
                    del by_record[other]
    counts = {
        "keys_already_represented": len(membership) - len(remaining),
        "keys_without_existing_record": len(remaining),
        "single_record_keys_still_outside": sum(len(v) == 1 for v in remaining.values()),
        "required_additional_records": len(required),
        "remaining_keys_after_required_records": len(residual),
        "disjoint_residual_keys": len(packed),
        "additional_record_lower_bound": len(required) + len(packed),
        "additional_greedy_records_beyond_required": len(chosen),
        "constructive_additional_record_upper_bound": len(required) + len(chosen),
    }
    return sorted(required), chosen, counts, packed


def measure(root, pilot_only):
    census = ledger(checked_file(root / CENSUS[0], CENSUS[1]))
    work_dir = root / "bacdive-work-occurrence-index-20261212/verified"
    keys = {
        r["doi"]: int(r["bacdive_records"])
        for r in tsv_rows(checked_file(work_dir / "works.tsv.gz", PINS["keys"]))
        if not pilot_only or r["doi"] == CONTROL
    }
    membership = defaultdict(dict)
    outside = {}
    for row in tsv_rows(checked_file(work_dir / "work-records.tsv.gz", PINS["records"])):
        doi = row["doi"]
        if pilot_only and doi != CONTROL:
            continue
        record = int(row["bacdive_id"])
        require(record not in membership[doi], "Repeated DOI/record pair")
        membership[doi][record] = row["source_roles"]
        first = int(row["first_outside_ordinal"]) if row["first_outside_ordinal"] else None
        require(outside.setdefault(record, first) == first, "Inconsistent record witness")
    require(
        keys == {d: len(rs) for d, rs in membership.items()}, "DOI roster or source counts differ"
    )

    bridge = verified_bridge(root / "bridge-full/locators.parquet", PINS["bridge"])
    existing = {}
    with duckdb.connect(config={"threads": 2}) as db:
        for n, (record, occurrence) in sorted(bridge_rows(db, bridge, census).items()):
            require(census[n][0] == occurrence, "Census and bridge occurrence differ")
            if record in outside:
                existing.setdefault(record, n)
        _, _, all_counts, all_packed = select_records(membership, set())
        required, greedy, counts, packed = select_records(membership, set(existing))
        chosen = list(sorted(existing, key=existing.get)) + required + greedy
        order = {record: rank for rank, record in enumerate(chosen)}
        witnesses = {**existing, **{record: outside[record] for record in required + greedy}}
        require(
            all(outside[r] and outside[r] not in census for r in required + greedy),
            "Index cursor needs replacement for the new census",
        )
        physical = bridge_rows(db, bridge, witnesses.values())
    for record, n in witnesses.items():
        require(
            n in physical and physical[n][0] == record, "Witness does not locate its cited record"
        )
    status = {r: "census" for r in existing}
    status.update(dict.fromkeys(required, "required"))
    status.update(dict.fromkeys(greedy, "greedy"))
    rows = []
    for doi, records in sorted(membership.items()):
        selected = min(order.keys() & records.keys(), key=order.get)
        n = witnesses[selected]
        rows.append(
            (doi, status[selected], selected, n, physical[n][1], len(records), records[selected])
        )
    certificates = {}
    for filename, selected_keys in (
        ("disjoint-residual-records.tsv.gz", packed),
        ("all-keys-disjoint-residual-records.tsv.gz", all_packed),
    ):
        certificates[filename] = [
            (doi, record) for doi in selected_keys for record in sorted(membership[doi])
        ]
    return (
        rows,
        certificates,
        {
            "census_originals": len(census),
            "doi_keys": len(keys),
            "doi_record_links": sum(keys.values()),
            "native_records": len(outside),
            "all_keys_with_no_prior_credit": all_counts,
            "after_773_census_credit": counts,
            "cited_records_in_census": len(existing),
            "witness_keys_by_status": dict(Counter(row[1] for row in rows)),
            "input_sha256": {
                **{k: PINS[k] for k in ("keys", "records", "bridge")},
                "census": CENSUS[1],
            },
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    pilot, _, _ = measure(args.root, True)
    require(
        len(pilot) == 1
        and pilot[0][:4] == (CONTROL, "required", 14488, 321927)
        and pilot[0][-1] == "bibliography_doi",
        "Named singleton witness differs",
    )
    control = as_tsv(COLUMNS, pilot)
    if args.phase == "pilot":
        publish(args.out / "pilot.tsv", control, allow_identical=True)
        return
    require((args.out / "pilot.tsv").read_bytes() == control, "Saved physical control differs")
    rows, certificates, summary = measure(args.root, False)
    require(pilot[0] in rows, "Full witness table lost its singleton control")
    publish(
        args.out / "doi-record-witnesses.tsv.gz",
        gzip_bytes(as_tsv(COLUMNS, rows)),
        allow_identical=True,
    )
    for filename, disjoint_records in certificates.items():
        publish(
            args.out / filename,
            gzip_bytes(as_tsv(("doi", "bacdive_id"), disjoint_records)),
            allow_identical=True,
        )
    publish(args.out / "summary.json", encoded(summary), allow_identical=True)


if __name__ == "__main__":
    main()
