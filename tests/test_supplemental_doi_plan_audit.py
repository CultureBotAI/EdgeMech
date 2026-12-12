"""Check independently verifiable lower bounds for record cover plans."""

import gzip
import hashlib
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def auditor(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("audit_supplemental_doi_plan_20261212")


@pytest.fixture
def verify(auditor):
    return auditor.verify_certificate


def test_one_representative_can_cover_multiple_forced_keys(verify):
    raw = {"a": {1, 2}, "b": {2, 3}}
    stage = {"replacement": {"1": 2, "3": 2}, "single_choice": {"a": 2, "b": 2}}
    plan = {
        "keys": 2,
        "prior_records": 2,
        "record_for_key": {"a": 2, "b": 2},
        "records": [2],
        "reductions": [stage],
        "components": [],
        "lower_bound": 1,
        "upper_bound": 1,
        "optimal": True,
    }
    prior = {"a": 1, "b": 3}
    assert verify(raw, plan, prior)["forced_by_round"] == [1]
    stage["replacement"]["1"] = 3
    with pytest.raises(ValueError, match="dominance"):
        verify(raw, plan, prior)


def test_exact_component_rejects_a_smaller_feasible_cover(verify):
    raw = {"a": {1, 2}, "b": {2, 3}}
    part = {
        "keys": ["a", "b"],
        "disjoint_keys": ["a"],
        "records": [1, 3],
        "exact": True,
        "lower_bound": 2,
    }
    plan = {
        "keys": 2,
        "prior_records": 2,
        "record_for_key": {"a": 1, "b": 3},
        "records": [1, 3],
        "reductions": [],
        "components": [part],
        "lower_bound": 2,
        "upper_bound": 2,
        "optimal": True,
    }
    with pytest.raises(ValueError, match="smaller component"):
        verify(raw, plan, {"a": 1, "b": 3})


def test_replacements_must_end_at_an_available_record(verify):
    raw = {"a": {1, 2}}
    plan = {
        "keys": 1,
        "prior_records": 1,
        "record_for_key": {"a": 1},
        "records": [1],
        "reductions": [{"replacement": {"1": 2, "2": 1}, "single_choice": {}}],
    }
    with pytest.raises(ValueError, match="cycle"):
        verify(raw, plan, {"a": 2})


@pytest.mark.parametrize("padding", [[1, 2, 99, 100], [1, 2, 1, 2]])
def test_unavailable_or_repeated_component_records_cannot_inflate_a_bound(verify, padding):
    raw = {"x": {1, 2}, "y": {1, 2}, "a": {3, 4, 5}, "b": {3, 4, 5}, "c": {3, 4, 5}}
    plan = {
        "keys": 5,
        "prior_records": 5,
        "record_for_key": {"x": 1, "y": 2, "a": 3, "b": 4, "c": 5},
        "records": [1, 2, 3, 4, 5],
        "reductions": [],
        "components": [
            {
                "keys": ["x", "y"],
                "records": padding,
                "disjoint_keys": ["x"],
                "exact": True,
                "lower_bound": 4,
            },
            {
                "keys": ["a", "b", "c"],
                "records": [3],
                "disjoint_keys": ["a"],
                "exact": True,
                "lower_bound": 1,
            },
        ],
        "lower_bound": 5,
        "upper_bound": 5,
        "optimal": True,
    }
    with pytest.raises(ValueError, match="Invalid component records"):
        verify(raw, plan, plan["record_for_key"])


@pytest.mark.parametrize("label, value", [("keys", 2), ("prior_records", 2)])
def test_declared_counts_are_checked(verify, label, value):
    plan = {"keys": 1, "prior_records": 1, label: value}
    with pytest.raises(ValueError, match="Declared"):
        verify({"a": {1}}, plan, {"a": 1})


def test_prior_routes_reject_an_unknown_label_or_conflicting_classification(auditor):
    row = dict(scope="all_literal", doi="d", bacdive_id="1", route="in_census")
    with pytest.raises(ValueError, match="Unknown previous route"):
        auditor.prior_supplemental_routes([dict(row, route="census_record")])
    with pytest.raises(ValueError, match="Repeated prior key"):
        auditor.prior_supplemental_routes([row, dict(row, route="supplemental_record")])


def test_zero_residual_scope_and_census_integrity(tmp_path, auditor):
    def save(name, contents):
        path = tmp_path / name
        path.write_bytes(contents)
        return path

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def save_json(name, data):
        return save(name, json.dumps(data).encode())

    scopes = ("all_literal", "excluding_straininfo")
    routes = "scope,doi,bacdive_id,route\n" + "".join(f"{s},d,1,in_census\n" for s in scopes)
    args = SimpleNamespace(
        routes=save("routes.csv.gz", gzip.compress(routes.encode())),
        candidates=save("candidates.csv.gz", gzip.compress(b"scope,doi,bacdive_id\n")),
        mentions=tmp_path / "native.parquet",
        witnesses=save("witnesses", b"empty witness fixture"),
        bridge=save("bridge", b"empty bridge fixture"),
        census=save("census.tsv", b"1\tfixture\n"),
        exclusions=save("exclusions.txt", b""),
        partitions="unused",
        glpsol=tmp_path / "must-not-execute",
    )
    args.census_sha256 = digest(args.census)
    args.exclusions_sha256 = digest(args.exclusions)
    with auditor.duckdb.connect() as connection:
        connection.sql(
            "SELECT 'd' normalized_doi, 'reference_doi' AS role, 1 AS bacdive_id"
        ).write_parquet(str(args.mentions))
    empty = {
        "keys": 0,
        "prior_records": 0,
        "records": [],
        "record_for_key": {},
        "reductions": [],
        "components": [],
        "lower_bound": 0,
        "upper_bound": 0,
        "optimal": True,
    }
    args.plan = save_json(
        "plan.json",
        {
            "inputs": {"candidates": digest(args.candidates), "routes": digest(args.routes)},
            "scopes": {s: empty for s in scopes},
        },
    )
    args.eligibility = save_json(
        "eligible.json",
        {
            "graph_occurrences": {"excluded": {"any_explicit_locator": 0}},
            "release_manifest_sha256": "fixture",
            "edge_member_sha256": "fixture",
            "bridge_sha256": digest(args.bridge),
        },
    )
    args.native_manifest = save_json(
        "native.json",
        {
            "release_manifest_sha256": "fixture",
            "release_edge_member_sha256": "fixture",
            "eligibility_join_sha256": digest(args.eligibility),
            "witnesses": {"sha256": digest(args.witnesses)},
            "mentions": {"sha256": digest(args.mentions)},
        },
    )
    result = auditor.audit(args)
    assert result["record_witnesses_verified"] == 0
    assert result["census_sha256"] == digest(args.census)
    assert result["exclusions_sha256"] == digest(args.exclusions)
    for scope in scopes:
        assert result["scopes"][scope]["independent_glpk_optimum"] == 0
        assert result["scopes"][scope]["mandatory_records"] == 0
    args.census.write_bytes(b"")
    with pytest.raises(ValueError, match="SHA-256 for census"):
        auditor.audit(args)
    args.census.write_bytes(b"1\tfixture\n")
    args.exclusions.write_bytes(b"d\n")
    with pytest.raises(ValueError, match="SHA-256 for exclusions"):
        auditor.audit(args)
