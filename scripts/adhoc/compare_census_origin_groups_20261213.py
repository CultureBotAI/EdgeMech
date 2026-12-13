"""Compare registered, public-origin and combined EdgeMech census groups, 2026-12-13.

For the public/local census coverage audit. Inputs are SHA-pinned four-column census
ledgers, one eight-column direct-citation classification, and the physical release
and eligibility manifests. The private JSON output measures the same classification
at each membership cutoff. It does not assign cases or backdate source registration.
"""

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from compare_field_witness_groups_20261213 import census_rows, check_physical, pinned, require
from prepare_bacdive_citation_20261208 import save_once

from edgemech.storage.parquet import file_hash

LEVELS = ("registered", "public_origin", "combined")
AUTHORED = {"authored", "authored_and_historical", "m1_only_six_axis"}
# Source-operator qualifications in the seven field maps and their catalogue supplement.
STRICT_QUALIFICATIONS = {
    "all_matching_bactotraits_fields", "all_matching_fields", "common_to_all_matching_fields",
    "matched_all_alternative_positions", "matched_unique_position", "own_name_reference",
    "qualified_owner", "reconstructed_single_generating_field", "single_matching_bactotraits_field",
    "single_matching_field",
}
NONSTRICT_QUALIFICATIONS = {
    "matched_some_alternative_positions", "outside_physically_mapped_population",
    "possible_owner_only", "some_matching_bactotraits_fields", "some_matching_fields",
    "some_matching_fields_only", "unresolved_source_position",
}


def check_combined_handoff(paths, specs):
    handoff = paths["combined_handoff"].absolute()
    members = {}
    for entry in handoff.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", entry)
        require(match, "Invalid combined handoff entry")
        digest, member = match.groups()
        relative = Path(member)
        require(not relative.is_absolute() and ".." not in relative.parts and relative not in members,
                f"Invalid or repeated combined handoff member: {member}")
        members[relative] = digest
    for name in ("combined", "direct_classification"):
        path = paths[name].absolute()
        require(path.is_relative_to(handoff.parent), f"{name} is outside the combined handoff")
        member = path.relative_to(handoff.parent)
        require(members.get(member) == specs[name]["sha256"],
                f"{name} path or digest differs from combined handoff: {member}")


def ledgers(paths):
    levels = {}
    previous_roles, previous_ids = {}, {}
    for level in LEVELS:
        roles, ids = census_rows(paths[level])
        require(all(ids.get(n) == ident and roles[n] == previous_roles[n]
                    for n, ident in previous_ids.items()), f"Inconsistent predecessor: {level}")
        local = {n for n, role in roles.items() if role == "m1_only_six_axis"}
        expected_local = ids.keys() - previous_ids.keys() if level == "combined" else set()
        require(local == expected_local, f"Unexpected M1-only membership: {level}")
        levels[level] = roles
        previous_roles, previous_ids = roles, ids
    return levels, previous_ids


def strict_works(path, identities):
    """Deduplicate indexed works per original. A strict literal may share a work with an alias."""
    bindings = defaultdict(set)
    seen = set()
    work_by_literal = {}
    qualifications = STRICT_QUALIFICATIONS | NONSTRICT_QUALIFICATIONS
    with path.open(encoding="utf-8", newline="") as stream:
        for number, literal, work, occurrence, digest, source_role, qualification, flag in csv.reader(
            stream, delimiter="\t"
        ):
            ordinal = int(number)
            require(identities.get(ordinal) == (occurrence, digest),
                    f"Citation identity differs at {ordinal}")
            require(all((literal, work, source_role)) and qualification in qualifications,
                    f"Invalid citation classification at {ordinal}")
            require(flag == ("1" if qualification in STRICT_QUALIFICATIONS else "0"),
                    f"Strict flag disagrees with {qualification} at {ordinal}")
            require((ordinal, literal) not in seen, f"Repeated literal citation at {ordinal}")
            seen.add((ordinal, literal))
            require(work_by_literal.setdefault(literal, work) == work,
                    f"Literal citation {literal} maps to different indexed works")
            if flag == "1":
                bindings[ordinal].add(work)
    return bindings


def counts(ordinals, roles, works):
    documented = [n for n in ordinals if n in roles]
    return {
        "documented": len(documented),
        "authored": sum(roles[n] in AUTHORED for n in documented),
        "strict_pairs": sum(len(works.get(n, ())) for n in documented),
        "strict_works": len({work for n in documented for work in works.get(n, ())}),
    }


def run(root, inputs, expected_hash, member, pilot, output):
    require(file_hash(inputs) == expected_hash, "Wrong inputs manifest hash")
    specs = json.loads(inputs.read_text())
    paths = {name: pinned(root, specs[name]) for name in
             (*LEVELS, "direct_classification", "combined_handoff", "release_manifest", "eligibility")}
    check_combined_handoff(paths, specs)
    levels, identities = ledgers(paths)
    works = strict_works(paths["direct_classification"], identities)
    if pilot is not None:
        require(pilot in identities, "Pilot original is absent from all ledgers")
        identities = {pilot: identities[pilot]}
    physical, eligible, _ = check_physical(paths["release_manifest"], member, paths["eligibility"],
                                          identities, {})
    by_group = defaultdict(list)
    for ordinal, group in physical.items():
        by_group[group].append(ordinal)
    groups = []
    for group, population in sorted(eligible.items()):
        source, predicate = group
        groups.append(dict(source=source.decode(), predicate=predicate.decode(), eligible=population,
                           **{k: counts(by_group[group], levels[k], works) for k in LEVELS}))
    summary = {k: dict(**counts(identities, levels[k], works),
                       authored_groups=sum(g[k]["authored"] > 0 for g in groups)) for k in LEVELS}
    data = dict(inputs_sha256=expected_hash, pilot_ordinal=pilot, eligible=sum(eligible.values()),
                summary=summary, groups=groups)
    save_once(output, (json.dumps(data, indent=2) + "\n").encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--inputs-sha256", required=True)
    parser.add_argument("--member", default="merged-kg_edges.tsv")
    parser.add_argument("--pilot-ordinal", type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run(args.root, args.inputs, args.inputs_sha256, args.member, args.pilot_ordinal, args.output)


if __name__ == "__main__":
    main()
