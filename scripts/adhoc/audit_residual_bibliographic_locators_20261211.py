"""Check the retained diagnostic against the residual published-DOI roster, 2026-12-11.

For the bibliographic audit. Read the pinned physical roster, residual census, release,
producer, retained diagnostic and native reference catalogue. Save only private
bibliographic locators and dispositions. Start with --pilot, then --verified-pilot.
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

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from compare_release_doi_field_candidates_20261211 import RESIDUAL, physical_roster
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require
from verify_retained_item_citation_20261211 import (
    CATALOGUE,
    DIAGNOSTICS,
    PRODUCER,
    RELEASE,
    catalogue_match,
    columns,
    item_match,
)

ROSTER_MANIFEST = "f1fa32fdb1ad6c177956ecf6111eab89c03ed9b7d8e5b9ff2afad35b1374c7b3"


def select_roster(root):
    roster, _, _ = physical_roster(root, ROSTER_MANIFEST, False)
    packed = checked_file(root / RESIDUAL[0], RESIDUAL[1])
    selection = {}
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
        for row in csv.DictReader(io.TextIOWrapper(stream), delimiter="\t"):
            ordinal = int(row["row_number"])
            if ordinal in roster:
                expected = roster[ordinal]
                require(ordinal not in selection and expected["row_sha256"] == row["row_sha256"],
                        "Residual physical identity is repeated or differs")
                selection[ordinal] = expected
    require(len(selection) == 361, "Unexpected residual roster size")
    return selection


def read_release(path, selection):
    selected = {}
    with path.open("rb") as stream:
        first = next(stream)
        header = columns(first)
        fingerprint = hashlib.sha256(first)
        last = max(selection)
        for ordinal, raw in enumerate(stream, 1):
            fingerprint.update(raw)
            if ordinal in selection:
                expected = selection[ordinal]
                row = dict(zip(header, columns(raw), strict=True))
                require(digest(raw) == expected["row_sha256"] and row["predicate"] == expected["predicate"],
                        "Released row differs from roster")
                selected[ordinal] = row
            if ordinal == last:
                for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                    fingerprint.update(chunk)
                break
    require(fingerprint.hexdigest() == RELEASE and selected.keys() == selection.keys(),
            "Unexpected or incomplete release")
    return selected


def read_producer(path, selected):
    with path.open("rb") as stream:
        first = next(stream)
        header = columns(first)
        targets = {
            n: ("\t".join(row[field] for field in header) + "\n").encode()
            for n, row in selected.items()
        }
        hits = {target: [] for target in targets.values()}
        fingerprint = hashlib.sha256(first)
        for line, raw in enumerate(stream, 2):
            fingerprint.update(raw)
            if raw in hits:
                hits[raw].append(line)
    require(fingerprint.hexdigest() == PRODUCER, "Unexpected producer input")
    return {n: (hits[target], digest(target)) for n, target in targets.items()}


def assess(row, physical, producer, diagnostic_rows, connection):
    doi = row["doi"]
    result = dict(ordinal=int(row["ordinal"]), doi=doi, row_sha256=row["row_sha256"])
    matches, producer_sha = producer
    if len(matches) != 1:
        return dict(result, status="producer_row_absent" if not matches else "producer_row_nonunique")
    result.update(producer_line=matches[0], producer_row_sha256=producer_sha)
    if len(diagnostic_rows) != 1:
        return dict(result, status="no_retained_item" if not diagnostic_rows else "nonunique_retained_item")
    line, raw = diagnostic_rows[0]
    try:
        _, item_sha, item = item_match(physical, doi, raw)
    except ValueError as error:
        if str(error) != "Retained diagnostic, released publications or producer identifier differ":
            raise
        return dict(result, status="retained_item_does_not_match")
    result.update(retained_diagnostic_line=line, retained_diagnostic_row_sha256=item_sha)
    try:
        locator = catalogue_match(connection, item, doi)
    except ValueError as error:
        if str(error) == "Expected one numbered reference on the item":
            return dict(result, status="no_single_item_reference")
        if str(error) == "Native item, unique numbered reference and literal DOI must agree":
            return dict(result, status="no_unique_numbered_doi_match")
        raise
    return dict(result, **locator, status="matched_item_reference_doi")


def run(args):
    selected = select_roster(args.root)
    pilot_ordinal = min(selected)
    if args.pilot:
        selected = {pilot_ordinal: selected[pilot_ordinal]}
    physical = read_release(args.release, selected)
    producer = read_producer(args.producer, physical)
    diagnostics = defaultdict(list)
    for line, raw in enumerate(checked_file(args.diagnostics, DIAGNOSTICS).splitlines(True), 1):
        diagnostics[json.loads(raw)["local_id"]].append((line, raw))
    rows = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked_file(args.catalogue, CATALOGUE))
        for n, row in sorted(selected.items()):
            item_rows = diagnostics[physical[n]["object"]]
            result = assess(row, physical[n], producer[n], item_rows, db)
            if n == pilot_ordinal:
                require(result["status"] == "matched_item_reference_doi", "First physical control unresolved")
                if args.verified_pilot:
                    require(protected(args.verified_pilot) == encode(result), "Saved control differs")
            rows.append(result)
    if args.pilot:
        return rows[0]
    return dict(rows=rows, statuses=Counter(r["status"] for r in rows))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "producer", "diagnostics", "catalogue", "out"):
        cli.add_argument("--" + name, required=True, type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    output = encode(run(args))
    publish(args.out, output)
    require(protected(args.out) == output, "Saved output differs")


if __name__ == "__main__":
    main()
