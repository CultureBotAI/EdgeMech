"""Count DOI keys and physical originals by cached holding for #321, 2026-12-11.

Inputs: the release-to-record per-work mapping JSON, its independent Arrow
summary, and the 16-column portable literal-DOI TSV.gz. Print counts only.
"""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

LABELS = {"reference_doi": "numbered_only", "bibliography_doi": "bibliography_only",
          "bibliography_doi+reference_doi": "both", "neither": "neither"}
PORTABLE = {"pilot": "900756d78393e8cad586677b4c363e31ef4941bf7e0b90776b44aa6d12a9a564",
            "full": "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832"}


def summarize(by_doi, independent, table):
    profile = {key: {LABELS[role]: count for role, count in roles.items()}
               for key, roles in by_doi.items()}
    encoded = json.dumps(profile, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(encoded).hexdigest() != independent["per_doi_role_counts_sha256"]:
        raise ValueError("The per-work weights differ from the independent physical scan")
    weights = {key: sum(roles.values()) for key, roles in profile.items()}
    if independent["rows_by_doi_count"] != {"1": sum(weights.values())}:
        raise ValueError("Pair counts cannot be interpreted as distinct physical originals")
    totals = defaultdict(Counter)
    for row in table:
        key = row["literal_doi"]
        if key not in by_doi:
            continue
        weight = weights.pop(key)  # A repeat in the portable table cannot count twice.
        for cohort, hosts in (("M1", ["m1"]), ("M5", ["m5"]), ("union", ["m1", "m5"])):
            if any(row[host + "_body"] == "1" for host in hosts):
                label = "body"
            elif any(row[host + "_held"] == "1" for host in hosts):
                label = "other_bytes"
            else:
                label = "no_verified_bytes"
            totals[cohort, label]["doi_keys"] += 1
            totals[cohort, label]["originals"] += weight
    if weights:
        raise ValueError("Portable table lacks a physical-release DOI")
    return {cohort: {label: dict(counts) for (host, label), counts in totals.items()
                     if host == cohort} for cohort in ("M1", "M5", "union")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("by_work", type=Path)
    parser.add_argument("independent", type=Path)
    parser.add_argument("portable", type=Path)
    args = parser.parse_args()
    independent = json.loads(args.independent.read_bytes())
    with args.portable.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != PORTABLE[independent["scope"]]:
            raise ValueError("Portable DOI table digest differs")
    with gzip.open(args.portable, "rt", encoding="utf-8", newline="") as stream:
        result = summarize(json.loads(args.by_work.read_bytes())["by_doi"], independent,
                           csv.DictReader(stream, delimiter="\t"))
    print(json.dumps(result, sort_keys=True, indent=2))
