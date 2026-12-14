"""Compare released endpoint DOI occurrences with the existing BacDive DOI coverage.

Task165, 2026-12-12. Inputs are a dated citation index, coverage TSV and its
summary. Emits a private JSON pilot or full sidecar. The original coverage
table and its citation routes are immutable inputs.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

COHORTS = ("authored", "historical_only", "reported_only")


def coverage_sets(compressed, summary):
    roster = set()
    linked = set()
    with gzip.open(io.BytesIO(compressed), "rt", newline="", encoding="utf-8") as handle:
        rows = csv.DictReader(handle, delimiter="\t")
        for row in rows:
            key = row["doi"]
            if not key or key in roster:
                raise ValueError(f"Empty or repeated DOI key: {key!r}")
            roster.add(key)
            counts = [int(row[f"{cohort}_any_saved_link"]) for cohort in COHORTS]
            if min(counts) < 0:
                raise ValueError(f"Negative case count for {key}")
            if any(counts):
                linked.add(key)
    if (len(roster), len(linked)) != (summary["lookup_keys"], summary["keys_with_any_case_link"]):
        raise ValueError("Coverage table and summary have different denominators")
    return roster, linked


def projection(cases, roster, linked):
    rows = []
    for case in cases:
        for identifier in case["release_literal_identifiers"]:
            if identifier["kind"] == "doi" and identifier["field"] in {"subject", "object"}:
                key = identifier["key"]
                rows.append({
                    "ordinal": case["ordinal"],
                    "occurrence_id": case["occurrence_id"],
                    "release_row_sha256": case["row_sha256"],
                    "census_role": case["census_role"],
                    "source": case["primary_knowledge_source"],
                    "field": identifier["field"],
                    "literal": identifier["literal"],
                    "span": identifier["span"],
                    "doi_key": key,
                    "on_roster": key in roster,
                    "has_standard_case_link": key in linked,
                })
    return sorted(rows, key=lambda row: (row["ordinal"], row["field"], row["span"]))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("index", type=Path)
    cli.add_argument("coverage", type=Path)
    cli.add_argument("summary", type=Path)
    cli.add_argument("--coverage-sha256", required=True)
    cli.add_argument("--summary-sha256", required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot-ordinal", type=int)
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()

    inputs = {"case_index": args.index.read_bytes(), "coverage": args.coverage.read_bytes(),
              "summary": args.summary.read_bytes()}
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in inputs.items()}
    if pins["summary"] != args.summary_sha256 or pins["coverage"] != args.coverage_sha256:
        raise ValueError("Coverage or summary differs from its sealed digest")
    summary = json.loads(inputs["summary"])
    if pins["case_index"] != summary["source_sha256"]["cases"]:
        raise ValueError("Case index differs from its pinned summary")
    cases = json.loads(inputs["case_index"])["originals"]
    by_ordinal = {case["ordinal"]: case for case in cases}
    if len(by_ordinal) != len(cases) or len(cases) != summary["documented_originals"]:
        raise ValueError("Census size or ordinal uniqueness differs")
    roster, linked = coverage_sets(inputs["coverage"], summary)
    pilot_bytes = args.verified_pilot.read_bytes() if args.verified_pilot else None
    ordinal = json.loads(pilot_bytes)["pilot_ordinal"] if pilot_bytes is not None else args.pilot_ordinal
    if type(ordinal) is not int or ordinal not in by_ordinal:
        raise ValueError("Pilot ordinal is not an integer in this census")
    pilot_rows = projection([by_ordinal[ordinal]], roster, linked)
    if not pilot_rows:
        raise ValueError("The chosen positive control has no release endpoint DOI")
    pilot = {"pilot_ordinal": ordinal, "inputs": pins, "rows": pilot_rows}
    if args.verified_pilot is None:
        return pilot
    if pilot_bytes != encode_report(pilot):
        raise ValueError("The saved pilot differs from the current input projection")

    rows = projection(cases, roster, linked)
    endpoint_keys = {row["doi_key"] for row in rows}
    endpoint_originals = {(row["census_role"], row["ordinal"]) for row in rows}
    return {
        "inputs": pins,
        "verified_pilot_sha256": hashlib.sha256(pilot_bytes).hexdigest(),
        "originals_examined": len(cases),
        "endpoint_originals_by_role": dict(sorted(Counter(role for role, _ in endpoint_originals).items())),
        "endpoint_mentions": len(rows),
        "distinct_endpoint_dois": len(endpoint_keys),
        "endpoint_keys_outside_roster": sorted(endpoint_keys - roster),
        "endpoint_keys_with_standard_links": sorted(endpoint_keys & linked),
        "endpoint_keys_added_by_union": sorted((endpoint_keys & roster) - linked),
        "standard_linked_work_keys": len(linked),
        "standard_or_endpoint_linked_work_keys_on_roster": len(linked | (endpoint_keys & roster)),
        "rows": rows,
    }


def encode_report(report):
    return (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


if __name__ == "__main__":
    sys.stdout.buffer.write(encode_report(main()))
