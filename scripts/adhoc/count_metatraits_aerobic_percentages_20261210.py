"""Count percentage values by original NCBITaxon subject on September MetaTraits aerobic edges.

Inputs are the frozen release TSV and the verified #335 eligibility census. Only
aggregate counts and source digests are published. December 10, 2026.
"""

import argparse
import hashlib
import re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from count_metatraits_accession_endpoints_20261209 import (
    BASE_SHA,
    RELEASE_SHA,
    authenticated_json,
    require,
)
from prepare_bacdive_citation_20261208 import encoded, save_once

HEADER_SHA = "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844"
CANARY_SHA = "fced5f14ecc08db638bd400f6262814c6f70bb899b035220b97b00096c8ff1eb"
PILOT_ROWS = {
    180763: "e9013090986eacdd8c90ab53b1fb063ff47fe5c29688793443abac717947f910",
    180764: "cd1de3ae88548a8d06644315d73ff72b057cc669fee0a85152010d3890e96660",
}
SOURCE = b"infores:metatraits"
PREDICATE, OBJECT = b"METPO:2000102", b"METPO:1000602"
TAXON = re.compile(rb"NCBITaxon:[0-9]+")
CLASSES = ("zero", "hundred", "intermediate", "missing", "invalid")


def percentage_class(literal):
    """Classify the percentage in the original column without imputing empty data."""
    if not literal:
        return "missing"
    try:
        number = Decimal(literal.decode("ascii"))
    except (InvalidOperation, UnicodeDecodeError):
        return "invalid"
    if not number.is_finite() or not 0 <= number <= 100:
        return "invalid"
    if number == 0:
        return "zero"
    return "hundred" if number == 100 else "intermediate"


def summarize(subjects):
    """Count each exact subject once and every original row at its physical multiplicity."""
    occurrences = Counter(dict.fromkeys(CLASSES, 0))
    subject_counts = Counter(dict.fromkeys(CLASSES, 0))
    combinations = {}
    for counts in subjects.values():
        labels = [key for key in CLASSES if counts[key]]
        key = "+".join(labels)
        if key not in combinations:
            combinations[key] = {"subjects": 0, "occurrences_by_class": Counter(), "subjects_by_row_count": Counter()}
        group = combinations[key]
        group["subjects"] += 1
        group["subjects_by_row_count"][sum(counts.values())] += 1
        group["occurrences_by_class"].update(counts)
        occurrences.update(counts)
        subject_counts.update(labels)
    return {
        "distinct_subjects": len(subjects),
        "original_occurrences": sum(occurrences.values()),
        "occurrences_by_class": occurrences,
        "subjects_with_each_class": subject_counts,
        "disjoint_subject_combinations": combinations,
    }


def scan(path, full, baseline):
    """Stream the original TSV once and authenticate each byte used for the selected scope."""
    prior = baseline["by_source"][SOURCE.decode()]
    require(baseline["edge_member_sha256"] == RELEASE_SHA and prior["excluded"] == 0,
            "The eligibility census must establish that all original rows of this source are eligible")
    digest = hashlib.sha256()
    subjects = defaultdict(Counter)
    pilot = {}
    source_rows = 0
    with path.open("rb") as source:
        header = source.readline()
        require(hashlib.sha256(header).hexdigest() == HEADER_SHA, "Different September release header")
        digest.update(header)
        ordinal = 0
        for ordinal, raw in enumerate(source, 1):
            if full:
                digest.update(raw)
            is_pilot = ordinal in PILOT_ROWS
            if is_pilot:
                require(hashlib.sha256(raw).hexdigest() == PILOT_ROWS[ordinal], "Different pilot row")
            if not is_pilot and (not full or b"\tinfores:metatraits\t" not in raw):
                continue
            fields = raw.split(b"\t", 11)
            if fields[4] != SOURCE:
                continue
            source_rows += 1
            if fields[1] == PREDICATE and fields[2] == OBJECT and TAXON.fullmatch(fields[0]):
                category = percentage_class(fields[10])
                subjects[fields[0]][category] += 1
                if is_pilot:
                    pilot[ordinal] = (fields[0], category)
            if not full and ordinal == max(PILOT_ROWS):
                break
    require(list(pilot) == list(PILOT_ROWS), "The two enrolled physical rows are required")
    (subject, first), (other, second) = pilot.values()
    require(subject == other and (first, second) == ("zero", "hundred"), "Different same-subject control")
    if full:
        require(digest.hexdigest() == RELEASE_SHA and ordinal == baseline["eligible"] + baseline["excluded"],
                "The full September release or physical row count differs")
        require(source_rows == prior["eligible"], "The complete producer scope differs from the eligibility census")
    return {
        "format": "metatraits-aerobic-percentage-counts/v1",
        "phase": "full" if full else "canary",
        "release_sha256": RELEASE_SHA,
        "eligibility_census_sha256": BASE_SHA,
        "whole_release_verified": full,
        "complete_eligible_producer_occurrences": source_rows if full else None,
        "cohort": {"primary_knowledge_source": SOURCE.decode(), "subject": TAXON.pattern.decode(),
                   "predicate": PREDICATE.decode(), "object": OBJECT.decode(), "column": "has_percentage"},
        "counts": summarize(subjects),
        "pilot_subject_in_this_scope": summarize({subject: subjects[subject]}),
        "scientific_review_credit": 0,
        "production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("edges", "baseline", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--verified-canary", type=Path)
    args = parser.parse_args()
    if args.phase == "full":
        require(args.verified_canary is not None, "Supply the reopened single-subject pilot")
        authenticated_json(args.verified_canary, CANARY_SHA)
    baseline = authenticated_json(args.baseline, BASE_SHA)
    data = encoded(scan(args.edges, args.phase == "full", baseline))
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Saved public aggregate differs")
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
