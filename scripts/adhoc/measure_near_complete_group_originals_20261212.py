"""Verify near-complete September group identities for the dated census, 2026-12-12.

Reads the frozen scope, release member, coverage and case indexes, and scheduler exclusions.
Emits only group counts, physical occurrence triples and existing census roles.
"""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from nonblind_six_axis_coverage_20261209 import MANIFEST, MEMBER, MEMBER_SHA, SCOPE, pinned, require
from reconcile_native_authored_coverage_20261210 import publish
from review_source_predicate_coverage_20261211 import enrollment

GROUP_SHA = "6e7497b68faa7b0e7eb3326e8e7e9201fed4c470657c50022b26bca08b8af534"
CENSUS_SHA = "18b3d57189b39cc934c9d31e036528297fa305992865150ab262cf9cb09b1438"
EXACT_SHA = "f888ebf5f107713f9b80b85954297eb53132c9fae1e341cc14fcd989c862298d"
EXCLUSIONS_SHA = "e241a40c538adacd2f18969323aa0be3ef485ef73c3cd390157c5f07b921774b"
CASE_INDEX_SHA = "284e9868888c04a86c7f4da9d3ecc5f418368f6f771484fdc67a7f7f61776eb0"
CONTROL = ("infores:madin_etal", "biolink:has_attribute")


def check_indexes(args):
    enrolled, _ = enrollment(args.census, CENSUS_SHA)
    expected = [
        f"{n}\t{r['occurrence_id']}\t{r['row_sha256']}\t{r['role']}"
        for n, r in sorted(enrolled.items())
    ]
    require(pinned(args.exact, EXACT_SHA).decode().splitlines() == expected, "Exact census differs")
    exclusions = pinned(args.exclusions, EXCLUSIONS_SHA).decode().splitlines()
    require(exclusions == [str(n) for n in sorted(enrolled)], "Scheduling exclusions differ")
    coverage = json.loads(pinned(args.groups, GROUP_SHA))
    require(
        (coverage["scope_sha256"], coverage["release_sha256"], coverage["census_sha256"])
        == (SCOPE, MEMBER_SHA, CENSUS_SHA),
        "Incompatible group inputs",
    )
    groups = {
        (r["source"], r["predicate"]): r
        for r in coverage["groups"]
        if 1 <= r["outside_documented_or_reported"] <= 8
    }
    return enrolled, groups


def witness(ordinal, ident, digest, enrolled):
    row = enrolled.get(ordinal)
    if row:
        require(
            (ident, digest) == (row["occurrence_id"], row["row_sha256"]), "Census triple differs"
        )
    return dict(
        ordinal=ordinal,
        occurrence_id=ident,
        row_sha256=digest,
        census_role=row["role"] if row else None,
    )


def staged_control(path, enrolled):
    rows = []
    for name, checksum in json.loads(pinned(path, CASE_INDEX_SHA)).items():
        case = json.loads(pinned(path.parent / name, checksum))
        require(name == f"case-{case['ordinal']}.json", "Staged original differs")
        row = case["release"]
        require(
            (row["primary_knowledge_source"], row["predicate"]) == CONTROL, "Staged group differs"
        )
        rows.append(
            witness(case["ordinal"], case["occurrence_id"], case["release_row_sha256"], enrolled)
        )
    return sorted(rows, key=lambda row: row["ordinal"])


def physical(release, scope_dir, selected, enrolled):
    manifest = json.loads(pinned(release / "manifest.json", MANIFEST))
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    require(
        manifest["members"][MEMBER]["sha256"] == scope["edge_member_sha256"] == MEMBER_SHA,
        "Wrong member",
    )
    targets = {(s.encode(), p.encode()): [] for s, p in selected}
    member_hash = hashlib.sha256()
    next_ordinal = 1
    with (release / MEMBER).open("rb") as stream:
        header = next(stream)
        member_hash.update(header)
        require(
            header.split(b"\t")[:5]
            == [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"],
            "Release columns differ",
        )
        for part in scope["partitions"]:
            first, last = part["first"], part["last"]
            require(first == next_ordinal, "Discontinuous scope")
            bits = zlib.decompress(pinned(scope_dir / part["file"], part["sha256"]))
            require(
                len(bits) == (last - first + 8) // 8
                and hashlib.sha256(bits).hexdigest() == part["bitmap_sha256"],
                "Invalid scope bitmap",
            )
            for offset, ordinal in enumerate(range(first, last + 1)):
                raw = next(stream)
                member_hash.update(raw)
                if not bits[offset // 8] & (1 << (offset % 8)):
                    continue
                _, predicate, _, _, source, _ = raw.split(b"\t", 5)
                rows = targets.get((source, predicate))
                if rows is None:
                    continue
                digest = hashlib.sha256(raw).hexdigest()
                ident = occurrence_id(
                    manifest_sha256=MANIFEST,
                    member=MEMBER,
                    member_sha256=MEMBER_SHA,
                    row_number=ordinal,
                    row_sha256=digest,
                )
                if ordinal in enrolled:
                    require(
                        enrolled[ordinal]["primary_knowledge_source"] == source.decode(),
                        "Census source differs",
                    )
                rows.append(witness(ordinal, ident, digest, enrolled))
            next_ordinal = last + 1
        require(
            not stream.read(1) and next_ordinal - 1 == manifest["members"][MEMBER]["rows"],
            "Member extent differs",
        )
    require(member_hash.hexdigest() == MEMBER_SHA, "Release digest differs")
    return {(s.decode(), p.decode()): rows for (s, p), rows in targets.items()}


def group_record(group, rows):
    outside = sum(r["census_role"] is None for r in rows)
    require(
        (len(rows), len(rows) - outside, outside)
        == (
            group["eligible"],
            group["documented_or_reported"],
            group["outside_documented_or_reported"],
        ),
        "Group counts differ",
    )
    return dict(
        source=group["source"],
        predicate=group["predicate"],
        eligible=len(rows),
        outside=outside,
        documented=len(rows) - outside,
        originals=rows,
    )


def report(phase, groups):
    return dict(
        phase=phase,
        release_sha256=MEMBER_SHA,
        scope_sha256=SCOPE,
        group_table_sha256=GROUP_SHA,
        census_sha256=CENSUS_SHA,
        exact_sha256=EXACT_SHA,
        exclusions_sha256=EXCLUSIONS_SHA,
        control_case_index_sha256=CASE_INDEX_SHA,
        groups=groups,
    )


def verify_saved(path, control):
    expected = (json.dumps(report("pilot", [control]), sort_keys=True, indent=2) + "\n").encode()
    require(
        path.read_bytes() == expected, "Saved pilot differs from complete staged identity control"
    )


def run(args):
    enrolled, groups = check_indexes(args)
    staged = group_record(groups[CONTROL], staged_control(args.control_index, enrolled))
    if args.verified_pilot:
        verify_saved(args.verified_pilot, staged)
        selected = groups
    else:
        selected = {CONTROL: groups[CONTROL]}
    found = physical(args.release, args.scope, selected, enrolled)
    require(
        group_record(groups[CONTROL], found[CONTROL]) == staged,
        "Physical control differs from staged cases",
    )
    return report(
        "full" if args.verified_pilot else "pilot",
        [group_record(selected[pair], found[pair]) for pair in sorted(selected)],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "release",
        "scope",
        "groups",
        "census",
        "exact",
        "exclusions",
        "control-index",
        "out",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    phases = parser.add_mutually_exclusive_group(required=True)
    phases.add_argument("--pilot", action="store_true")
    phases.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    publish(args.out, run(args))


if __name__ == "__main__":
    main()
