"""Regression checks for residual DOI-to-record cover bounds, EdgeMech #321, 2026-12-12."""

import gzip
import importlib
import itertools
import random
from pathlib import Path

import pytest


@pytest.fixture
def cover(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compact_supplemental_doi_records_20261212")


def exhaustive_cover(members):
    records = sorted(set().union(*members.values()))
    for size in range(len(records) + 1):
        for choice in itertools.combinations(records, size):
            if all(not rs.isdisjoint(choice) for rs in members.values()):
                return size
    raise AssertionError("No cover")


def test_reductions_and_bounded_search_preserve_cardinality(cover):
    rng = random.Random(795)
    for _ in range(100):
        members = {str(i): set(rng.sample(range(1, 8), rng.randint(1, 4))) for i in range(8)}
        prior = {doi: min(records) for doi, records in members.items()}
        optimum = exhaustive_cover(members)
        for limit in (0, 1000):
            plan = cover.make_plan(members, prior, limit)
            assert plan["lower_bound"] <= optimum <= plan["upper_bound"] <= len(set(prior.values()))
            assert all(record in members[k] for k, record in plan["record_for_key"].items())
            assert set(plan["record_for_key"]) == set(members)
            if limit:
                assert plan["optimal"] and plan["upper_bound"] == optimum


def test_overlapping_triangle_cannot_use_the_packing_as_an_exact_answer(cover):
    members = {"a": {1, 2}, "b": {2, 3}, "c": {1, 3}}
    prior = {"a": 1, "b": 2, "c": 3}
    stopped = cover.make_plan(members, prior, 0)
    assert (stopped["lower_bound"], stopped["upper_bound"], stopped["optimal"]) == (1, 2, False)
    exact = cover.make_plan(members, prior, 10)
    assert exact["upper_bound"] == exact["lower_bound"] == 2


def test_sealed_candidates_and_prior_records(cover, tmp_path):
    routes = tmp_path / "routes.csv.gz"
    candidates = tmp_path / "candidates.csv.gz"
    routes.write_bytes(gzip.compress(("\n".join([
        ",".join(cover.ROUTE_COLUMNS),
        "all_literal,a,1,supplemental_record,44,id,hash",
        "all_literal,b,3,required_record,45,id,hash",
        "excluding_straininfo,a,2,supplemental_record,46,id,hash",
    ]) + "\n").encode()))
    data = b"scope,doi,bacdive_id\nall_literal,a,1\nexcluding_straininfo,a,2\n"
    for extra, error in [
        (b"all_literal,a,3\n", "Already reached"),
        (b"all_literal,a,1\n", "duplicate"),
        (b"all_literal,b,2\n", "outside the residual"),
        (b"all_literal,a\n", "number of fields"),
    ]:
        candidates.write_bytes(gzip.compress(data + extra))
        with pytest.raises(ValueError, match=error):
            cover.load_memberships(
                candidates, cover.digest(candidates.read_bytes()), routes, cover.digest(routes.read_bytes())
            )
    candidates.write_bytes(gzip.compress(data))
    with pytest.raises(ValueError, match="checksum"):
        cover.load_memberships(candidates, "bad", routes, cover.digest(routes.read_bytes()))
