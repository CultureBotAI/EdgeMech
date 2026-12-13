"""Compare mapped BacDive citations with documented attachments for a frozen census.

Inputs are four SHA-pinned local files. Output is one TSV row per census
original and candidate literal DOI, including its source qualification and
whether the citation ledger records it. EdgeMech review coverage, 2026-12-13.
"""

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def checked_inputs(root, manifest, manifest_digest):
    raw = manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest_digest:
        raise ValueError("Input manifest checksum mismatch")
    paths = {}
    entries = json.loads(raw)
    for name in ("census", "attachments", "map", "supplement"):
        entry = entries[name]
        path = (root / entry["file"]).resolve(strict=True)
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != entry["sha256"]:
                raise ValueError(f"Checksum mismatch for {name}")
        paths[name] = path
    return paths


def read_census(path):
    census = {}
    occurrences = set()
    with path.open(newline="") as source:
        for number, urn, digest, origin in csv.reader(source, delimiter="\t"):
            ordinal = int(number)
            if ordinal < 1 or ordinal in census or urn in occurrences or not origin:
                raise ValueError(f"Invalid census identity at {number}")
            if not re.fullmatch(r"urn:kg-microbe:occurrence:v1:[0-9a-f]{64}", urn):
                raise ValueError(f"Invalid occurrence ID at {number}")
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(f"Invalid release digest at {number}")
            census[ordinal] = urn, digest, origin
            occurrences.add(urn)
    if not census:
        raise ValueError("Empty census")
    return census


def mapped_rows(paths, census):
    # The manifest authenticates the exported database file itself.
    uri = paths["map"].as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for ordinal in census:
            yield from db.execute(
                "SELECT ordinal, occurrence_id, row_sha256, doi, family, qualification, sole_or_all "
                "FROM lookup WHERE ordinal = ?", (ordinal,)
            )
    supplement_classes = {
        "unique_source_field": 1,
        "alternative_fields_different_numbered_sources": 0,
    }
    with paths["supplement"].open(newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        required = {"ordinal", "occurrence_id", "row_sha256", "doi", "attribution"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Missing catalogue supplement columns")
        for row in reader:
            ordinal = int(row["ordinal"])
            if ordinal in census:
                qualification = row["attribution"]
                yield (ordinal, row["occurrence_id"], row["row_sha256"], row["doi"],
                       "catalogue level one", qualification, supplement_classes[qualification])


def comparison(paths, only_ordinal=None):
    census = read_census(paths["census"])
    if only_ordinal is not None:
        if only_ordinal not in census:
            raise ValueError("Pilot ordinal absent from census")
        census = {only_ordinal: census[only_ordinal]}

    recorded = {}
    with paths["attachments"].open(newline="") as source:
        for number, literal, indexed, urn, digest, family, qualification, strict in csv.reader(
            source, delimiter="\t"
        ):
            ordinal = int(number)
            if only_ordinal is not None and ordinal != only_ordinal:
                continue
            if ordinal not in census or census[ordinal][:2] != (urn, digest):
                raise ValueError(f"Attachment differs from census at {ordinal}")
            key = ordinal, literal
            if key in recorded or strict not in {"0", "1"} or not indexed:
                raise ValueError(f"Invalid attachment at {key}")
            recorded[key] = indexed, family, qualification, int(strict)

    result = {}
    for ordinal, urn, digest, doi, family, qualification, strict in mapped_rows(paths, census):
        key = ordinal, doi
        if census[ordinal][:2] != (urn, digest) or key in result:
            raise ValueError(f"Inconsistent mapped identity or repeated pair at {key}")
        if strict not in (0, 1) or not doi or not family or not qualification:
            raise ValueError(f"Invalid map entry at {key}")
        attachment = recorded.pop(key, None)
        if attachment is not None and (family, qualification, strict) != attachment[1:]:
            raise ValueError(f"Conflicting field qualification at {key}")
        result[key] = (ordinal, urn, digest, census[ordinal][2], doi, family, qualification,
                       strict, int(attachment is not None), attachment[0] if attachment else "")
    if recorded:
        raise ValueError(f"Attachment absent from source maps: {next(iter(recorded))}")
    return [result[key] for key in sorted(result)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--inputs-sha256", required=True)
    parser.add_argument("--ordinal", type=int, help="run the same comparison for one enrolled original")
    args = parser.parse_args()
    paths = checked_inputs(args.root, args.inputs, args.inputs_sha256)
    rows = comparison(paths, args.ordinal)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(("ordinal", "occurrence_id", "release_row_sha256", "origin", "literal_doi",
                     "map_family", "map_qualification", "qualifying_field", "documented_attachment",
                     "documented_indexed_work"))
    writer.writerows(rows)


if __name__ == "__main__":
    main()
