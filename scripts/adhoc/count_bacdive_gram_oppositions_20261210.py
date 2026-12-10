"""December 10, 2026. Count the two explicit September BacDive Gram signs for KG #737.

Read the original edge TSV, verified scope census and one maintained occurrence lookup.
Write a private report with physical ordinals/hashes for opposed strain subjects only.
"""

import argparse
import hashlib
import os
import re
import stat
from collections import Counter, defaultdict
from pathlib import Path

from count_metatraits_accession_endpoints_20261209 import (
    BASE_SHA,
    RELEASE_SHA,
    authenticated_json,
    require,
)
from count_metatraits_aerobic_percentages_20261210 import HEADER_SHA
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import encoded, save_once

SOURCE = b"infores:bacdive"
PREDICATE = b"biolink:has_phenotype"
SIGNS = {b"METPO:1000698": "positive", b"METPO:1000699": "negative", b"METPO:1000700": "variable"}
STRAIN = re.compile(rb"kgmicrobe\.strain:bacdive_([1-9][0-9]*)")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def private_read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(stat.S_ISREG(opened.st_mode) and stat.S_IMODE(opened.st_mode) == 0o600, "Expected private file")
        content = stream.read()
        final = path.lstat()
        require(os.path.samestat(opened, final) and final.st_mode == opened.st_mode, "Private output changed")
    return content


def record(groups, others, raw, ordinal):
    """Retain each physical occurrence, including repeated identical original bytes."""
    subject, predicate, obj, _, primary, _rest = raw.split(b"\t", 5)
    if primary != SOURCE:
        return 0
    if predicate == PREDICATE and obj in SIGNS:
        sign = SIGNS[obj]
        numeric = STRAIN.fullmatch(subject)
        if numeric:
            groups[int(numeric[1])][sign].append({"ordinal": ordinal, "row_sha256": sha(raw)})
        else:
            others[sign] += 1
    return 1


def summarize(groups):
    profiles = {}
    opposed = []
    for bacdive_id in sorted(groups):
        signs = groups[bacdive_id]
        profile = tuple(s for s in ("positive", "negative") if s in signs)
        if not profile:
            continue
        label = "+".join(profile)
        bucket = profiles.setdefault(label, {"subjects": 0, "positive_rows": 0, "negative_rows": 0,
                                            "subjects_also_variable": 0, "variable_rows_on_these_subjects": 0})
        bucket["subjects"] += 1
        for sign in profile:
            bucket[sign + "_rows"] += len(signs[sign])
        bucket["subjects_also_variable"] += bool(signs.get("variable"))
        bucket["variable_rows_on_these_subjects"] += len(signs.get("variable", []))
        if len(profile) == 2:
            opposed.append({"bacdive_id": bacdive_id, "occurrences": dict(signs)})
    return profiles, opposed


def expected_pilot(lookup, lookup_sha, row):
    row_sha = sha(row)
    identifier = occurrence_id(manifest_sha256=lookup["release_manifest_sha256"], member="merged-kg_edges.tsv",
                               member_sha256=RELEASE_SHA, row_number=lookup["ordinal"], row_sha256=row_sha)
    require(lookup["edge_member_sha256"] == RELEASE_SHA and lookup["scope_disposition"] == "eligible"
            and lookup["row_sha256"] == row_sha and lookup["occurrence_id"] == identifier,
            "Unexpected single-occurrence lookup or raw row")
    groups = defaultdict(lambda: defaultdict(list))
    others = Counter()
    require(record(groups, others, row, lookup["ordinal"]) == 1 and len(groups) == 1,
            "Sample is outside the requested producer, subject, predicate or objects")
    profiles, _ = summarize(groups)
    require(len(profiles) == 1, "Select an explicit positive or negative sample")
    return {"phase": "canary", "release_sha256": RELEASE_SHA, "scope_census_sha256": BASE_SHA,
            "lookup_sha256": lookup_sha, "ordinal": lookup["ordinal"], "occurrence_id": lookup["occurrence_id"],
            "row_sha256": lookup["row_sha256"], "profiles": profiles, "whole_edge_member_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("edges", "baseline", "lookup", "sample-row", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--lookup-sha256", required=True)
    parser.add_argument("--verified-canary", type=Path)
    args = parser.parse_args()
    census = authenticated_json(args.baseline, BASE_SHA)
    eligible = census["by_source"][SOURCE.decode()]
    lookup = authenticated_json(args.lookup, args.lookup_sha256)
    require(census["edge_member_sha256"] == RELEASE_SHA and eligible["excluded"] == 0
            and lookup["scope_manifest_sha256"] == census["scope_manifest_sha256"]
            and lookup["release_manifest_sha256"] == census["release_manifest_sha256"],
            "Expected verified scope with zero excluded rows from this producer")
    row = args.sample_row.read_bytes()
    pilot = expected_pilot(lookup, args.lookup_sha256, row)
    full = args.verified_canary is not None
    if full:
        require(private_read(args.verified_canary) == encoded(pilot), "Use the complete verified pilot")
    groups = defaultdict(lambda: defaultdict(list))
    others = Counter()
    digest = hashlib.sha256()
    source_count = 0
    seen = False
    with args.edges.open("rb") as stream:
        header = stream.readline()
        require(sha(header) == HEADER_SHA, "Wrong edge header")
        digest.update(header)
        for ordinal, raw in enumerate(stream, 1):
            if ordinal == pilot["ordinal"]:
                require(raw == row, "Pilot differs from the physical release")
                seen = True
            if full:
                digest.update(raw)
            if (full or seen) and b"\tinfores:bacdive\t" in raw:
                source_count += record(groups, others, raw, ordinal)
            if seen and not full:
                break
    require(seen, "Sample was not observed")
    profiles, opposed = summarize(groups)
    if full:
        require(digest.hexdigest() == RELEASE_SHA and source_count == eligible["eligible"]
                and ordinal == census["eligible"] + census["excluded"], "Incomplete original release")
        report = {"phase": "full", "release_sha256": RELEASE_SHA, "scope_census_sha256": BASE_SHA,
                  "canary_sha256": sha(encoded(pilot)), "release_rows": ordinal, "eligible_bacdive_rows": source_count,
                  "predicate": PREDICATE.decode(), "primary_source": SOURCE.decode(),
                  "objects": {v: k.decode() for k, v in SIGNS.items()}, "subject_pattern": STRAIN.pattern.decode(),
                  "profiles": profiles, "opposed_subjects": opposed, "non_strain_rows_by_sign": dict(others),
                  "whole_edge_member_verified": True, "scientific_review_increment": 0}
    else:
        require(profiles == pilot["profiles"] and source_count == 1 and not others, "Pilot readback differs")
        report = pilot
    data = encoded(report)
    save_once(args.output, data)
    require(private_read(args.output) == data, "Saved result differs")
    print(sha(data), report["phase"])


if __name__ == "__main__":
    main()
