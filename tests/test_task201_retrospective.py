"""Exercise Task201 envelope and one-original count invariants with synthetic data."""

import copy
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from enroll_rhea_case_201_20261212 import (  # noqa: E402
    verify_case_packet,
    verify_manifest,
    verify_retrospective_counts,
)


def test_self_consistent_replacement_packet(tmp_path):
    members = []
    for role in ("NEUTRAL", "OPERATOR"):
        member = tmp_path / role
        member.write_text(f"replacement {role}\n")
        digest = hashlib.sha256(member.read_bytes()).hexdigest()
        manifest = tmp_path / f"{role}.sha256"
        manifest.write_text(f"{digest}  {member.name}\n")
        members.append(f"{hashlib.sha256(manifest.read_bytes()).hexdigest()}  {manifest.name}\n")
        verify_manifest(manifest)
    handoff = tmp_path / "HANDOFF.sha256"
    handoff.write_text("".join(members))
    verify_manifest(handoff)
    with pytest.raises(ValueError, match="Manifest differs from retained digest"):
        verify_case_packet(tmp_path)


@pytest.fixture
def census_pair():
    empty = dict(
        eligible=1,
        authored=0,
        historical=0,
        authored_and_historical=0,
        public_report_only=0,
        documented_or_reported=0,
        outside_documented_or_reported=1,
    )
    groups = [dict(empty, source=f"source-{i}", predicate="p") for i in range(228)]
    groups.append(dict(empty, source="infores:rhea", predicate="biolink:close_match"))
    totals = {key: sum(r[key] for r in groups) for key in empty}
    previous = {"groups": groups, "totals": totals}
    current = copy.deepcopy(previous)
    for row in (current["groups"][-1], current["totals"]):
        row["authored"] += 1
        row["documented_or_reported"] += 1
        row["outside_documented_or_reported"] -= 1
    return previous, current


def test_one_original(census_pair):
    previous, current = census_pair
    assert verify_retrospective_counts(previous, current) == [
        {"prior": previous["groups"][-1], "current": current["groups"][-1]}
    ]


@pytest.mark.parametrize("scope", ["group", "totals"])
@pytest.mark.parametrize(
    "field",
    [
        "authored",
        "documented_or_reported",
        "outside_documented_or_reported",
        "eligible",
        "historical",
        "authored_and_historical",
        "public_report_only",
    ],
)
def test_incorrect_delta(census_pair, scope, field):
    previous, current = census_pair
    row = current["groups"][-1] if scope == "group" else current["totals"]
    row[field] += 1
    with pytest.raises(ValueError, match="Single-original coverage delta"):
        verify_retrospective_counts(previous, current)
