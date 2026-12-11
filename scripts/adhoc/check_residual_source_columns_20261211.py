"""Count populated release-provenance columns on the residual roster for #321, 2026-12-11.

Inputs are the pinned September TSV, residual identities and predecessor counts.
Output is one physical control or aggregate counts, without source-cell contents.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import CONTROL, EDGES, RESIDUAL, pinned
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import require

COLUMNS = ("source_assertion_id", "source_citation", "source_citation_base64",
           "source_column", "source_record")
GROUPS = "52fbecf27ecf1b0d7c79646ad1d986d075bf43338edd2d34727cc78ca4f27ad3"
BASELINE = "f2101257a20ea6871f544cf05e78c84d195aa9fadfd32088411cc7dd0fc53b57"
OLD_CONTROL = "08d647c2f507466ef58a9b6250b2af46f36d4fa5da140ff7b9225182d88b227c"
EXCLUDED = "biolink:has_attribute"
EARLIER_COMPLETED = "METPO:2000067"


def inputs(root, pilot):
    groups_path = root / "bacdive-grouped-reference-routes-20261211/residual/residual-by-predicate.tsv"
    reader = csv.DictReader(pinned(groups_path, GROUPS).decode().splitlines(), delimiter="\t")
    groups = {row["predicate"]: int(row["unmapped_originals"]) for row in reader}
    baseline_path = root / "catalogue-level-one-source-ownership-20261211/full-final.json"
    baseline = json.loads(pinned(baseline_path, BASELINE))
    del groups[EARLIER_COMPLETED]
    require(sum(groups.values()) == 272818, "Predecessor partition changed")
    old_excluded = groups.pop(EXCLUDED)
    remaining_excluded = old_excluded - baseline["newly_mapped_in_predecessor_residual"]
    require(len(groups) == 8 and sum(groups.values()) == 240373
            and sum(groups.values()) + remaining_excluded == baseline["after_residual"],
            "Current residual denominator differs")
    table = root / "bacdive-residual-record-role-depth-20261211/physical-record-roles.tsv.gz"
    selected = {}
    with gzip.open(io.BytesIO(pinned(table, RESIDUAL)), "rt", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        require(next(reader)[:3] == ["row_number", "occurrence_id", "row_sha256"],
                "Residual identity header differs")
        for ordinal, occurrence, row_sha, *_ in reader:
            ordinal = int(ordinal)
            if pilot and ordinal != CONTROL:
                continue
            require(ordinal not in selected, "Duplicate residual ordinal")
            selected[ordinal] = (occurrence, row_sha)
    require(len(selected) == (1 if pilot else 272818)
            and selected[CONTROL][1] == OLD_CONTROL, "Residual selection differs")
    return groups, old_excluded, selected


def check(root, edges, pilot):
    groups, old_excluded, selected = inputs(root, pilot)
    member = hashlib.sha256()
    membership = hashlib.sha256()
    counts = Counter()
    populated = dict.fromkeys(COLUMNS, 0)
    any_populated = 0
    control = None
    with edges.open("rb") as stream:
        header = stream.readline()
        member.update(header)
        names = header.rstrip(b"\r\n").decode().split("\t")
        require(names[1] == "predicate" and len(names) == len(set(names)), "Release header differs")
        columns = [names.index(name) for name in COLUMNS]
        primary = names.index("primary_knowledge_source")
        for ordinal, line in enumerate(stream, 1):
            member.update(line)
            if ordinal not in selected:
                continue
            occurrence, row_sha = selected.pop(ordinal)
            predicate = line.split(b"\t", 2)[1].decode()
            counts[predicate] += 1
            if predicate == EXCLUDED:
                continue
            require(predicate in groups and digest(line) == row_sha, "Physical identity differs")
            cells = line.rstrip(b"\r\n").split(b"\t")
            require(len(cells) == len(names) and cells[primary] == b"infores:bacdive",
                    "Primary source or release row shape differs")
            present = {key: bool(cells[index].strip()) for key, index in zip(COLUMNS, columns)}
            for key, yes in present.items():
                populated[key] += yes
            any_populated += any(present.values())
            membership.update(f"{ordinal}\t{occurrence}\t{row_sha}\n".encode())
            if ordinal == CONTROL:
                control = {"ordinal": ordinal, "occurrence_id": occurrence,
                           "row_sha256": row_sha, "populated": present}
    require(member.hexdigest() == EDGES and not selected and control is not None,
            "Incomplete release or control")
    if not pilot:
        require(dict(counts) == {**groups, EXCLUDED: old_excluded}, "Physical partition differs")
    return {"mode": "pilot" if pilot else "full", "control": control,
            "release_sha256": EDGES, "residual_identities_sha256": RESIDUAL,
            "group_counts_sha256": GROUPS, "predecessor_coverage_sha256": BASELINE,
            "observed_originals": sum(counts.values()) - counts[EXCLUDED],
            "any_provenance_column_populated": any_populated, "populated_by_column": populated,
            "observed_identity_stream_sha256": membership.hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "edges", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    original = None
    if args.verified_pilot:
        original = json.loads(pinned(args.verified_pilot, VERIFIED_PILOT))
    result = check(args.root, args.edges, args.pilot)
    if original is not None:
        require(encoded(original["control"]) == encoded(result["control"]),
                "Reopened control differs")
    save_once(args.out, encoded(result))


VERIFIED_PILOT = "f0f8ba116fbe469fd2a439bfe745a7e2b9319dc6929b8cbb0810af51c467945b"

if __name__ == "__main__":
    main()
