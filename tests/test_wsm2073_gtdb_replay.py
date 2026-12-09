"""Reject a subject, value or multiplicity borrowed from another replay (#491)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from replay_wsm2073_gtdb_shape_20261209 import (
    CANDIDATE,
    HEAD,
    SPECIES,
    check_output,
    sha,
    snapshot_auxiliary,
)


def tables(subject):
    edge = {
        "subject": subject,
        "predicate": "biolink:has_phenotype",
        "object": "METPO:1000681",
        "relation": "RO:0002200",
        "primary_knowledge_source": "infores:gtdb-metatraits",
        "knowledge_level": "observation",
        "agent_type": "automated_agent",
        "has_percentage": "100.0",
    }
    nodes = [
        {"id": subject, "name": SPECIES, "category": "biolink:OrganismTaxon"},
        {"id": "METPO:1000681", "name": "rod shaped", "category": "biolink:PhenotypicQuality"},
    ]
    return {"edges": {"rows": [edge]}, "nodes": {"rows": nodes}}


def test_only_the_requested_revisions_subject_is_valid():
    baseline = tables("NCBITaxon:754035")
    candidate = tables("GTDB:s__Mesorhizobium_australicum")
    check_output(baseline, HEAD)
    check_output(candidate, CANDIDATE)
    with pytest.raises(ValueError, match="assertion"):
        check_output(baseline, CANDIDATE)
    with pytest.raises(ValueError, match="assertion"):
        check_output(candidate, HEAD)


def test_percentage_node_semantics_and_extra_mappings_are_checked():
    for part, field, value in (
        ("edges", "has_percentage", "0.0"),
        ("nodes", "category", "biolink:NamedThing"),
    ):
        result = tables("NCBITaxon:754035")
        result[part]["rows"][0][field] = value
        with pytest.raises(ValueError):
            check_output(result, HEAD)
    result = tables("NCBITaxon:754035")
    result["edges"]["rows"].append(result["edges"]["rows"][0].copy())
    with pytest.raises(ValueError, match="number"):
        check_output(result, HEAD)


def test_auxiliary_snapshot_is_independent_of_upstream_path_and_bytes(tmp_path):
    original = tmp_path / "original"
    scratch = tmp_path / "scratch"
    original.write_bytes(b"pinned content")
    snapshot_auxiliary(original, scratch, sha(b"pinned content"))
    original.write_bytes(b"concurrent upstream rewrite")
    assert scratch.read_bytes() == b"pinned content"
    assert original.stat().st_ino != scratch.stat().st_ino
    assert not scratch.is_symlink()
    assert scratch.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        snapshot_auxiliary(original, scratch, sha(b"concurrent upstream rewrite"))
    with pytest.raises(ValueError, match="Wrong auxiliary"):
        snapshot_auxiliary(original, tmp_path / "different", sha(b"pinned content"))
