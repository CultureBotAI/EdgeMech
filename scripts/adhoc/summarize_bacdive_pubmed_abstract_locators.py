# Summarize M1's 996-PMID abstract locator table against the frozen v10 residual.
# Inputs are two pinned TSVs. Output is a one-row CSV. EdgeMech, 2026-12-12.
import argparse
import csv
import hashlib
import io
import sys
from pathlib import Path

LOCATOR_SHA256 = "7f78d7652f00aec75c7e29ba71fd7fe40f35eb9566635312bb5590c8eb82d9f2"
RESIDUAL_SHA256 = "bab2215a34108fc5ce92ba1561e3fc7e286a58e0bcb1ec13d3ba01896e5c90bf"


def verified_rows(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Expected the complete verified input at {path}")
    return csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""), delimiter="\t")


def position(row):
    return row["pmid"], row["record_pointer"], row["item_pointer"]


def pmid_count(positions):
    return len({pmid for pmid, _, _ in positions})


def summarize(locator_file, residual_file):
    records = list(verified_rows(locator_file, LOCATOR_SHA256))
    residual = {position(row) for row in verified_rows(residual_file, RESIDUAL_SHA256)}
    present = [row for row in records if row["abstract_nonblank"] == "1"]
    located = {position(row) for row in present}
    unresolved_with_text = located & residual
    outside_archive = residual - {position(row) for row in records}
    case_pairs = {
        (ordinal, row["item_pointer"])
        for row in present
        for ordinal in row["case_ordinals_in_saved_779_comparison"].split(",")
        if ordinal
    }
    return {
        "pmids_with_abstract_fields": pmid_count(located),
        "native_positions": len(located),
        "v10_unresolved_pmids_with_abstracts": pmid_count(unresolved_with_text),
        "v10_unresolved_positions_with_abstracts": len(unresolved_with_text),
        "v10_residual_pmids_outside_archive": pmid_count(outside_archive),
        "v10_residual_positions_outside_archive": len(outside_archive),
        "cases_in_saved_779_comparison": len({ordinal for ordinal, _ in case_pairs}),
        "same_record_items_at_779": len({pointer for _, pointer in case_pairs}),
        "same_record_case_item_pairs_at_779": len(case_pairs),
    }


def main():
    parser = argparse.ArgumentParser(description="Summarize the verified full locator replay.")
    parser.add_argument("locator_file", type=Path)
    parser.add_argument("residual_file", type=Path)
    args = parser.parse_args()
    result = summarize(args.locator_file, args.residual_file)
    writer = csv.DictWriter(sys.stdout, fieldnames=result, lineterminator="\n")
    writer.writeheader()
    writer.writerow(result)


if __name__ == "__main__":
    main()
