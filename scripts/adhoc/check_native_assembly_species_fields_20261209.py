"""Reopen three native species fields against versioned NCBI metadata for #467.

2026-12-09. Inputs are the September MicrobeDecoder CSV and the saved NCBI
Datasets JSON responses in native record order. Output is a field comparison
keyed by the original CSV record. Scientific judgments stay in the case files.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

CSV_SHA = "0c6ff730a108720a5d6972400f2bccf2eca8621713b62736abdf5df0fb188c95"
# Registry response hashes also distinguish supplying another genuine response.
REGISTRIES = (
    (15348, "GCF_014654535.1", "9b85f94eb36e54eb146ea969b0231ad06dcfd745c84a52064918dd7299228f63"),
    (15362, "GCF_039539845.1", "6d137c29e4f0758ff5040005aae52045a403d73e22c5c5b4a58176822f665f36"),
    (20503, "GCF_014284275.1", "3b2dec2f211a67ff1fa2b1bd5b804977ddba5d5ab1433b3954f66078df23958b"),
)


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Input differs from the authenticated source: {path.name}")
    return data


def compare(native, registries, cases):
    if len(cases) != len(registries):
        raise ValueError("Supply one registry response per selected native record, in record order")
    requested = {n for n, _, _ in cases}
    with io.TextIOWrapper(
        io.BytesIO(checked(native, CSV_SHA)), encoding="utf-8", errors="surrogateescape", newline=""
    ) as stream:
        rows = {i: row for i, row in enumerate(csv.DictReader(stream), 1) if i in requested}
    comparisons = []
    for (n, accession, sha), path in zip(cases, registries, strict=True):
        (report,) = json.loads(checked(path, sha))["reports"]
        row = rows[n]
        if report["accession"] != accession or row["GTDB_ID"] not in {
            "RS_" + accession,
            "GB_" + report["paired_accession"],
        }:
            raise ValueError(f"Native record {n} and the versioned assembly do not match")
        species = report["organism"]["organism_name"]
        comparisons.append(
            (
                n,
                row["GTDB_ID"],
                accession,
                row["NCBI_Species"],
                species,
                "matches" if row["NCBI_Species"] == species else "differs",
            )
        )
    return comparisons


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--registry", type=Path, action="append", required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    selected = REGISTRIES[:1] if args.phase == "canary" else REGISTRIES
    output = compare(args.csv, args.registry, selected)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(
        (
            "native_row",
            "native_assembly",
            "refseq_accession",
            "native_species",
            "registry_species",
            "comparison",
        )
    )
    writer.writerows(output)
