"""Compare the full primary and independently measured per-DOI vectors, 2026-12-10."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from bacdive_citation_json_20261208 import load_artifact_json
from bacdive_private_report_20261210 import publish

NAMES = {
    "unique_field_link": "unique_linked_reference",
    "ambiguous_field_link": "ambiguous_reference",
    "unlinked_reference": "unlinked_reference",
    "bibliography": "bibliography",
}


def compare(primary, independent):
    first = primary["doi_mention_counts"]
    second = independent["rows"]
    if not first or first.keys() != second.keys():
        raise ValueError("DOI key sets differ or are empty")
    strongest = Counter(dict.fromkeys(NAMES, 0))
    mixed = 0
    for doi, counts in first.items():
        if not counts or not counts.keys() <= NAMES.keys():
            raise ValueError("Unrecognized or empty primary count vector")
        if any(type(count) is not int or count < 1 for count in counts.values()):
            raise ValueError("Primary sparse counts must be positive integers")
        decoded = {column: counts.get(name, 0) for name, column in NAMES.items()}
        if decoded != second[doi]:
            raise ValueError("A DOI attribution vector differs")
        strongest[next(name for name in NAMES if name in counts)] += 1
        mixed += len(counts) > 1
    if dict(strongest) != primary["summary"]["keys_by_strongest_link_class"]:
        raise ValueError("Strongest-link summary differs")
    return {"exactly_matching_doi_vectors": len(first), "keys_with_multiple_classes": mixed}


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Input count report differs from supplied checksum")
    return load_artifact_json(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("primary", "independent"):
        parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    opts = parser.parse_args()
    result = compare(
        checked(opts.primary, opts.primary_sha256),
        checked(opts.independent, opts.independent_sha256),
    )
    result.update(primary_sha256=opts.primary_sha256, independent_sha256=opts.independent_sha256)
    payload = (json.dumps(result, sort_keys=True) + "\n").encode()
    publish(opts.output, payload, allow_identical=True)
    print(hashlib.sha256(payload).hexdigest())
