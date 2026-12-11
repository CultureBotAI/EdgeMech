"""Synthetic immediate-field reference checks for the September metadata lookup."""
import gzip
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_signed_utilization_sources_20261211 as lookup  # noqa: E402
import compare_signed_utilization_coverage_20261211 as union  # noqa: E402


def test_existing_possible_only_key_is_promoted_without_counting_it_as_new():
    change = union.key_increments({"known", "new"}, {"known", "new", "alternative"},
                                  {"old"}, {"old", "known"})
    assert change == {"qualified_added": ["known", "new"], "any_added": ["alternative", "new"],
                      "previous_possible_promoted": ["known"], "qualified_union": 3, "any_union": 4}


def test_duplicate_positions_and_absent_field_reference_stay_separate():
    first = {lookup.KIND: "a", lookup.SIGN: "s", "Chebi-ID": "1", "@ref": 2}
    second = {lookup.KIND: "a", lookup.SIGN: "s", "Chebi-ID": "1"}
    record = {lookup.SECTION: {"neighbor": {"@ref": 3}, lookup.BLOCK: [first, second, None]}}
    fields = lookup.field_sources(record, {("a", "s")}, None)
    assert fields == {"CHEBI:1": [("entry", [1, 0, 1], first), ("entry", [1, 1, 1], second)]}


def test_singleton_and_nonmatching_selectors():
    item = {lookup.KIND: "a", lookup.SIGN: "s", "Chebi-ID": "4"}
    record = {lookup.SECTION: {lookup.BLOCK: item}}
    assert lookup.field_sources(record, {("a", "s")}, None)["CHEBI:4"] == [("entry", [0, None, 1], item)]
    assert not lookup.field_sources(record, {("a", "other")}, None)
    assert not lookup.field_sources({}, {("a", "s")}, None)


def test_prior_is_bound_to_the_same_parent_and_physical_line():
    source = {"position": [1, 3, 0], "doi": ["x"], "reference_bindings": [
        {"candidate_items": ["/12/Reference/0"], "reference_id": "71"}]}
    row = {"row_sha256": "a", "source_class": "unique_entry", "producer": [[18, "b"]], "candidates": [source]}
    prior = {"row_sha256": "a", "publications": "doi:x", "producer_rows": [{"physical_line": 19, "row_sha256": "b"}],
             "raw_items": [{"observation_pointer": f"/12/{lookup.SECTION}/{lookup.BLOCK}/3", "raw_ref": [71],
                            "candidate_reference_items": [["/12/Reference/0"]], "ambiguous_or_missing_reference": False}]}
    lookup.compare_prior(row, prior, 12)
    source["position"][1] = 4
    with pytest.raises(ValueError, match="Earlier field"):
        lookup.compare_prior(row, prior, 12)


def test_replacing_persisted_pilot_during_full_verification_is_refused(tmp_path, monkeypatch):
    prior_dir = tmp_path / lookup.PRIOR
    prior_dir.mkdir()
    prior = [dict(ordinal=i, predicate=lookup.PREDICATE, row_sha256="synthetic") for i in range(345)]
    for attr, name, rows in (("PRIOR_PILOT", "canary-fixed.json", prior[:1]),
                             ("PRIOR_FULL", "full-fixed.json", prior)):
        source = json.dumps({"rows": rows}).encode()
        (prior_dir / name).write_bytes(source)
        monkeypatch.setattr(lookup, attr, lookup.digest(source))
    out = tmp_path / "results"
    out.mkdir()
    original = {"control": 1}
    blob = gzip.compress(json.dumps(original).encode())
    pilot = out / "pilot.jsonl.gz"
    pilot.write_bytes(blob)
    receipt = json.dumps({"lookup_sha256": lookup.digest(blob)}).encode()
    (out / "pilot-verification.json").write_bytes(receipt)

    def fake_compute(root, kg, stage, single, **kwargs):
        if not single:
            pilot.write_bytes(gzip.compress(b'{"control": 2}'))
        result = stage / "result"
        result.write_bytes(blob)
        return result, None, {"records": 1}

    def fake_verify(path, pin, expected, control_record):
        assert control_record == original
        return {"counts": {"originals": lookup.POPULATION, "records": 1}}

    monkeypatch.setattr(lookup, "compute", fake_compute)
    monkeypatch.setattr(lookup, "verify", fake_verify)
    monkeypatch.setattr(lookup, "source_counts", lambda *args: {})
    args = SimpleNamespace(root=tmp_path, kg=tmp_path, out=out, full=True,
                           pilot_verification=lookup.digest(receipt))
    with pytest.raises(ValueError, match="enrolled digest"):
        lookup.run(args)
    assert not (out / "originals.jsonl.gz").exists()
