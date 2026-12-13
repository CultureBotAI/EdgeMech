"""Count collection citations that would cross BacDive records via a shared deposit ID.

Inputs are pinned September collection evidence, field DOI index and physical census.
Writes aggregate JSON to stdout for the EdgeMech coverage audit, 2026-12-13.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

REPORT_SHA = "075992bce97618b50061ec4947fc35e8c449c32ca4bb16eaa9d930fa6e6e70e8"
INDEX_SHA = "98caabb784646acb61f77b0f461a718a596835340b8ba17234ef63f466539230"


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def census_rows(data):
    result = {}
    for ordinal, occurrence, digest, _role in csv.reader(io.StringIO(data.decode()), delimiter="\t"):
        ordinal = int(ordinal)
        if ordinal in result:
            raise ValueError("Repeated census ordinal")
        result[ordinal] = (occurrence, digest)
    return result


def field_pairs(index_path, selected):
    if file_digest(index_path) != INDEX_SHA:
        raise ValueError("Wrong field index")
    uri = index_path.resolve().as_uri() + "?mode=ro&immutable=1"
    pairs = defaultdict(set)
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.execute("CREATE TEMP TABLE selected (ordinal INTEGER PRIMARY KEY)")
        connection.executemany("INSERT INTO selected VALUES (?)", ((n,) for n in selected))
        query = """
            SELECT l.ordinal, l.occurrence_id, l.row_sha256, l.doi
            FROM selected AS s JOIN lookup AS l ON l.ordinal=s.ordinal
            WHERE l.sole_or_all=1
        """
        for ordinal, occurrence, digest, doi in connection.execute(query):
            row = selected[ordinal]
            if (occurrence, digest) != (row["occurrence_id"], row["row_sha256"]):
                raise ValueError(f"Field-index identity mismatch for {ordinal}")
            pairs[ordinal].add(doi)
    return pairs


def count_shared(rows, strict, census):
    census_ordinals = {occurrence: ordinal for ordinal, (occurrence, _) in census.items()}
    if len(census_ordinals) != len(census):
        raise ValueError("Repeated census occurrence ID")
    groups = defaultdict(list)
    totals = Counter()
    foreign_keys = set()
    for row in rows:
        ordinal = row["ordinal"]
        identity = (row["occurrence_id"], row["row_sha256"])
        enrolled = ordinal in census
        if (enrolled and census[ordinal] != identity) or census_ordinals.get(identity[0], ordinal) != ordinal:
            raise ValueError(f"Census identity mismatch for {ordinal}")
        typed = set(row["own_reference_dois"])
        qualified = strict.get(ordinal, set())
        owned = typed & qualified
        totals["physical_originals"] += 1
        totals["originals_in_census"] += enrolled
        totals["typed_pairs_in_collection_report"] += len(typed)
        totals["qualifying_pairs_in_index"] += len(qualified)
        totals["pairs_supported_by_both"] += len(owned)
        groups[row["target"]].append((row["bacdive_id"], owned, enrolled))

    for members in groups.values():
        if len({record for record, _, _ in members}) < 2:
            continue
        totals["shared_deposit_identifiers"] += 1
        totals["originals_at_shared_identifiers"] += len(members)
        owners = defaultdict(set)
        for record, own, _ in members:
            for doi in own:
                owners[doi].add(record)
        affected = False
        for record, own, enrolled in members:
            foreign = {doi for doi, claimants in owners.items() if doi not in own and claimants - {record}}
            if not foreign:
                continue
            affected = True
            totals["receiving_originals"] += 1
            totals["cross_record_pairs"] += len(foreign)
            totals["receiving_originals_without_an_own_qualifying_doi"] += not own
            if enrolled:
                totals["enrolled_receiving_originals"] += 1
                totals["cross_record_pairs_on_enrolled_originals"] += len(foreign)
            foreign_keys.update(foreign)
        totals["shared_identifiers_with_cross_record_pairs"] += affected

    names = (
        "physical_originals originals_in_census typed_pairs_in_collection_report "
        "qualifying_pairs_in_index pairs_supported_by_both shared_deposit_identifiers "
        "originals_at_shared_identifiers shared_identifiers_with_cross_record_pairs "
        "receiving_originals receiving_originals_without_an_own_qualifying_doi cross_record_pairs "
        "enrolled_receiving_originals cross_record_pairs_on_enrolled_originals"
    ).split()
    counts = {name: totals[name] for name in names}
    counts.update(distinct_deposit_identifiers=len(groups), distinct_cross_record_dois=len(foreign_keys))
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "index", "ledger"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ledger-sha256", required=True)
    parser.add_argument("--target", help="Count one exact deposit CURIE for a pilot")
    args = parser.parse_args()
    compressed = args.report.read_bytes()
    if hashlib.sha256(compressed).hexdigest() != REPORT_SHA:
        raise ValueError("Wrong September collection evidence")
    ledger = args.ledger.read_bytes()
    if hashlib.sha256(ledger).hexdigest() != args.ledger_sha256:
        raise ValueError("Wrong physical census")
    census = census_rows(ledger)
    rows = json.loads(gzip.decompress(compressed))["rows"]
    if args.target is not None:
        rows = [row for row in rows if row["target"] == args.target]
    selected = {row["ordinal"]: row for row in rows}
    if not rows or len(selected) != len(rows):
        raise ValueError("Empty selection or repeated source ordinal")
    counts = count_shared(rows, field_pairs(args.index, selected), census)
    result = {
        "report_sha256": REPORT_SHA, "index_sha256": INDEX_SHA,
        "ledger_sha256": args.ledger_sha256, "census_size": len(census),
        "target": args.target, "counts": counts,
        "scope": "A cross-record pair has a DOI supported on another record with the same "
                 "released deposit CURIE and lacks that two-source support on the receiving "
                 "original. These candidate pairs confer no field attribution or review credit.",
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
