"""Run the independent #345 SQL readback against a private saved result (2026-12-09)."""
import argparse
import hashlib
import json
from pathlib import Path

import duckdb


def check(source, directory, ordinal):
    pair_file = directory / "pairs.jsonl"
    summary = json.loads((directory / "summary.json").read_bytes())
    if hashlib.sha256(pair_file.read_bytes()).hexdigest() != summary["pair_stream_sha256"]:
        raise ValueError("Saved pair stream digest mismatch")
    with duckdb.connect() as db:
        db.execute("SET VARIABLE source_file = ?", [str(source)])
        db.execute("SET VARIABLE pair_file = ?", [str(pair_file)])
        db.execute("SET VARIABLE selected_ordinal = ?", [ordinal])
        result = db.execute(Path(__file__).with_suffix(".sql").read_text())
        counts = dict(zip((d[0] for d in result.description), result.fetchone(), strict=True))
    expected = {
        "cohort_size": summary["cohort_occurrences_in_input"],
        "selected_occurrences": summary["selected_occurrences"],
        "occurrences_with_doi": summary["selected_occurrences_with_doi"],
        "multiple_doi_occurrences": summary["selected_occurrences_with_multiple_dois"],
        "dois_per_occurrence": {int(n): v for n, v in summary["distinct_dois_per_occurrence_histogram"].items()},
        "distinct_pairs": summary["distinct_occurrence_doi_pairs"],
        "source_paths": summary["owner_reference_token_paths"], "distinct_dois": summary["distinct_dois"],
        "repeat_assignments": summary["repeat_pair_fraction_after_first_per_doi"]["numerator"],
        "assignments_on_shared_dois": summary["pairs_whose_doi_occurs_on_multiple_occurrences"],
        "occurrences_per_doi": {int(n): v for n, v in summary["occurrences_per_doi_histogram"].items()},
    }
    expected_phase = "full" if ordinal is None else "one_ordinal"
    if (counts != expected or ordinal != summary["requested_ordinal"] or expected_phase != summary["phase"]
            or counts["distinct_pairs"] != summary["repeat_pair_fraction_after_first_per_doi"]["denominator"]
            or summary["scientific_review_credit"] != 0 or summary["paper_content_reviewed"] is not False
            or summary["generating_raw_version_certified"] is not False):
        raise ValueError(f"Saved counts differ from original: {counts}")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--occurrences", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="Existing result to verify")
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    print(json.dumps(check(args.occurrences, args.output, args.ordinal), sort_keys=True))
