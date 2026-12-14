"""Compare DOI ownership on two released relation branches for Task116, 2026-12-11.

Inputs are the sealed METPO:2000037 ordinal/citation lookup and the September
release. Output is an operator-only comparison of released sibling ordinals.
The check does not replay historical source code or assign scientific credit.
"""

import argparse
import gzip
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once

LOOKUP_SHA = "6d317fcc218dc0ff63fb6f122b60322d54a460a0eaedadc51bb5aa31356ecdb9"
MEMBER_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
PREDICATE = b"METPO:2000037"
BRANCHES = {"RO:0000057", "RO:0002434"}
PILOT_RECORD = 10031
PILOT_PAIR = {3063188, 3063191}
PILOT_SHA = "bcbb6e13751899274e19fb8eb1633ed7b3a1aba9493a847ca23f2abf789ced98"


def load_entries(lookup, pilot_only):
    compressed = lookup.read_bytes()
    if hashlib.sha256(compressed).hexdigest() != LOOKUP_SHA:
        raise ValueError("Unexpected archived citation lookup")
    entries = {}
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        for line in stream:
            envelope = json.loads(line)
            record = envelope["record_index"]
            if pilot_only and record != PILOT_RECORD:
                continue
            for original in envelope["originals"]:
                ordinal = original["ordinal"]
                relation = original["producer_relation"]
                if ordinal in entries or relation not in BRANCHES:
                    raise ValueError("Duplicate ordinal or unknown producer relation")
                keys = {key for position in original["candidates"] for key in position["doi"]}
                entries[ordinal] = (record, relation, original["row_sha256"], keys)
    if not PILOT_PAIR.issubset(entries) or (not pilot_only and len(entries) != 284357):
        raise ValueError("Unexpected enrolled population")
    return entries


def released_groups(release, entries):
    digest = hashlib.sha256()
    groups = defaultdict(lambda: defaultdict(list))
    with release.open("rb") as stream:
        header = next(stream)
        digest.update(header)
        for ordinal, line in enumerate(stream, 1):
            digest.update(line)
            if ordinal not in entries:
                continue
            record, relation, expected_sha, _ = entries[ordinal]
            subject, predicate, target, raw_relation, source, _ = line.split(b"\t", 5)
            if hashlib.sha256(line).hexdigest() != expected_sha or (
                predicate,
                raw_relation.decode(),
                source,
            ) != (PREDICATE, relation, b"infores:bacdive"):
                raise ValueError(f"Release row or relation mismatch at {ordinal}")
            groups[record, subject, target][relation].append(ordinal)
    if digest.hexdigest() != MEMBER_SHA:
        raise ValueError("Unexpected complete release member")
    if sum(len(ordinals) for group in groups.values() for ordinals in group.values()) != len(
        entries
    ):
        raise ValueError("Missing physical release original")
    return groups


def compare(entries, groups):
    rows = []
    for by_relation in groups.values():
        if len(by_relation) != 2:
            continue
        for relation, ordinals in by_relation.items():
            siblings = sorted(
                n for branch, other in by_relation.items() if branch != relation for n in other
            )
            other_keys = {key for sibling in siblings for key in entries[sibling][3]}
            for ordinal in ordinals:
                record, _, _, own_keys = entries[ordinal]
                rows.append(
                    {
                        "ordinal": ordinal,
                        "record_index": record,
                        "relation": relation,
                        "other_relation_ordinals": siblings,
                        "own_candidate_dois": sorted(own_keys),
                        "other_relation_only_dois": sorted(other_keys - own_keys),
                    }
                )
    return sorted(rows, key=lambda row: row["ordinal"])


def run(release, lookup, verified_pilot):
    saved_pilot = None
    if verified_pilot is not None:
        saved_pilot = verified_pilot.read_bytes()
        if hashlib.sha256(saved_pilot).hexdigest() != PILOT_SHA:
            raise ValueError("Unexpected saved control")
    entries = load_entries(lookup, pilot_only=verified_pilot is None)
    rows = compare(entries, released_groups(release, entries))
    pilot_rows = [row for row in rows if row["record_index"] == PILOT_RECORD]
    if not all(
        any(
            row["ordinal"] == n and (PILOT_PAIR - {n}).issubset(row["other_relation_ordinals"])
            for row in pilot_rows
        )
        for n in PILOT_PAIR
    ):
        raise ValueError("Positive physical sibling control missing")

    def report(selected, phase, enrolled):
        return {
            "phase": phase,
            "release_sha256": MEMBER_SHA,
            "lookup_sha256": LOOKUP_SHA,
            "enrolled_originals": enrolled,
            "paired_originals": len(selected),
            "originals_with_other_relation_only_doi": sum(
                bool(row["other_relation_only_dois"]) for row in selected
            ),
            "distinct_other_relation_only_dois": len(
                {key for row in selected for key in row["other_relation_only_dois"]}
            ),
            "rows": selected,
        }

    pilot = report(pilot_rows, "pilot", sum(entry[0] == PILOT_RECORD for entry in entries.values()))
    if verified_pilot is None:
        return pilot
    if encoded(pilot) != saved_pilot:
        raise ValueError("Full population did not reproduce the saved control")
    return report(rows, "full", len(entries))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("release", "lookup", "out"):
        parser.add_argument("--" + field, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    save_once(args.out, encoded(run(args.release, args.lookup, args.verified_pilot)))


if __name__ == "__main__":
    main()
