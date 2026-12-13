"""Index eligible originals associated with unresolved BacDive PMID items, 2026-12-13.

Inputs are the typed position roster, physical locator Parquet, frozen eligibility
certificate, and headerless physical census TSV. Print a per-PMID TSV to stdout.
Supplying --pmid exercises the same path for a single native bibliography work.
"""

import argparse
import csv
import sys
from pathlib import Path

import duckdb
from kg_microbe_curation.identity import occurrence_id


def census_occurrence_id(manifest: str, member_digest: str, ordinal: int, row_digest: str) -> str:
    return occurrence_id(
        manifest_sha256=manifest,
        member="merged-kg_edges.tsv",
        member_sha256=member_digest,
        row_number=ordinal,
        row_sha256=row_digest,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("positions", "bridge", "eligibility", "census"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--pmid")
    args = parser.parse_args()
    with duckdb.connect() as db:
        db.create_function("census_occurrence_id", census_occurrence_id)
        for name in ("positions", "bridge", "eligibility", "census"):
            path = getattr(args, name).resolve(strict=True)
            db.execute(f"SET VARIABLE {name}_path = ?", [str(path)])
        db.execute("SET VARIABLE target_pmid = ?", [args.pmid])
        db.execute(Path(__file__).with_suffix(".sql").read_text())
        writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
        writer.writerow(column[0] for column in db.description)
        writer.writerows(db.fetchall())


if __name__ == "__main__":
    main()
