"""Join two September BacDive citation methods at a verified census cutoff.

Inputs: sealed oxygen reference audit, catalogue supplement, non-subclass
census and per-DOI exports. Output: one private TSV on stdout. 2026-12-13.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

OXYGEN = (
    "bacdive-oxygen-1000605-field-and-keyword-20261213/full.json",
    "9b836bcb5834e04021298575987fcb1394588a9c6fb0c00ebecfd00d5f6ad4ce",
)
AGREEMENT = (
    "bacdive-oxygen-reference-agreement-independent-1098-20261213/full-4310.tsv",
    "36ebafce574e75f8bc93809c4766d2d946098c0d88757c278e89f761f03d8cd0",
)
CATALOGUE = (
    "catalogue-field-doi-positions-791-20261212/full-overlap.tsv",
    "0b77220673bf786698c3c5e342741bc51d45ae9356fc1c444e3f85c95d22dce8",
)
CUTOFFS = {
    1102: {
        "census_sha256": "a5ddbaf8992daf871680356c0977937666e75c80aa7500dbdad76578e8f95a7b",
        "export": "banana-musae-non-subclass-doi-1102-20261213",
        "registered": "b077437cd62fa44d68bf8ea15ff8cdd26da4c422dca9fc1be253c94f89c014e2",
        "publisher-inclusive": "cae9df80e19ddf4bee15b546cf97d8e511afe56c99a1ccbdefb3f7bd30c1b911",
    },
    1103: {
        "census_sha256": "793e68bbf9bc543f488493971ab6ec5d63bef3e4e9e45e2a6d05fd10c9d96c9b",
        "export": "pickle-218-6-non-subclass-doi-1103-20261213",
        "registered": "4c5024935eead5c9f1c3d54ed4aa3426571453df10be77eab77d9d2c8f10735a",
        "publisher-inclusive": "210f8c7a8075d64036076f40d9931944592a6f5dc147f6b6720ab9e495ac9eee",
    },
}
FROZEN_COLUMNS = {
    "eligible": "qualified_field",
    "mixed": "qualified_field_in_census",
    "public_m5": "qualified_field_in_census_public_m5",
    "registered_m5": "qualified_field_in_census_registered_m5",
}


def read_verified(root, source):
    name, expected = source
    data = (root / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Input digest mismatch: {name}")
    return data


def agreeing_citations(root):
    physical = {item["ordinal"]: item for item in json.loads(read_verified(root, OXYGEN))["rows"]}
    catalogue = csv.DictReader(io.StringIO(read_verified(root, CATALOGUE).decode()), delimiter="\t")
    catalogue_ordinals = {int(row["ordinal"]) for row in catalogue}
    agreements = {}
    for line in read_verified(root, AGREEMENT).decode().splitlines():
        ordinal, row_hash, _, status, nkeys, _, empty_paths, doi = line.split("\t")
        if status != "same_doi_on_all_references":
            continue
        ordinal = int(ordinal)
        item = physical[ordinal]
        if (
            nkeys != "1"
            or empty_paths != "0"
            or not doi
            or item["row_sha256"] != row_hash
            or item["candidate_dois"] != [doi]
        ):
            raise ValueError(f"Oxygen source disagreement at {ordinal}")
        if item["existing_strict_dois"] or ordinal in catalogue_ordinals:
            raise ValueError(f"Overlap with the frozen field sources at {ordinal}")
        agreements[ordinal] = (row_hash, doi)
    return agreements


def oxygen_counts(root, cutoff):
    agreements = agreeing_citations(root)
    counts = defaultdict(Counter)
    for _, doi in agreements.values():
        counts[doi]["eligible"] += 1
    with tempfile.TemporaryDirectory() as temp:
        # Open only the authenticated main-file bytes, independent of live sidecars.
        snapshot = Path(temp).resolve() / "cohort.sqlite"
        census = f"non-subclass-predicate-coverage-{cutoff}-20261213/cohort.sqlite"
        snapshot.write_bytes(read_verified(root, (census, CUTOFFS[cutoff]["census_sha256"])))
        with closing(sqlite3.connect(f"{snapshot.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
            query = "SELECT co,o,h FROM v WHERE scope='retained'"
            for cohort, ordinal, row_hash in db.execute(query):
                if ordinal in agreements:
                    expected_hash, doi = agreements[ordinal]
                    if row_hash != expected_hash:
                        raise ValueError(f"Census row hash differs at {ordinal}")
                    view = {
                        "combined": "mixed",
                        "public_origin": "public_m5",
                        "registered": "registered_m5",
                    }[cohort]
                    counts[doi][view] += 1
    return counts


def comparison(root, cutoff, roster, only_doi=None):
    counts = oxygen_counts(root, cutoff)
    snapshot = CUTOFFS[cutoff]
    path = f"{snapshot['export']}/{roster}/by-doi.tsv.gz"
    source = read_verified(root, (path, snapshot[roster]))
    table = csv.DictReader(io.StringIO(gzip.decompress(source).decode()), delimiter="\t")
    selected = []
    seen = set()
    for row in table:
        doi = row["doi"]
        if doi in seen:
            raise ValueError(f"Duplicate work key: {doi}")
        seen.add(doi)
        if only_doi is None or doi == only_doi:
            result = {"doi": doi}
            for view, column in FROZEN_COLUMNS.items():
                frozen = int(row[column])
                oxygen = counts.get(doi, {}).get(view, 0)
                result.update(
                    {
                        f"frozen_{view}": frozen,
                        f"oxygen_agreement_{view}": oxygen,
                        f"union_{view}": frozen + oxygen,
                    }
                )
            selected.append(result)
    if counts.keys() - seen:
        raise ValueError("An oxygen DOI is absent from the selected roster")
    if not selected:
        raise ValueError("The requested DOI is absent from the selected roster")
    return selected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--cutoff", required=True, choices=sorted(CUTOFFS), type=int)
    parser.add_argument("--roster", required=True, choices=("registered", "publisher-inclusive"))
    parser.add_argument("--doi", help="Emit a single roster row for the pilot")
    args = parser.parse_args()
    rows = comparison(args.evidence, args.cutoff, args.roster, args.doi)
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
