"""Check neutral candidate selection and control ordering for the citation lookup."""
import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_observation_field_citations_20261211 as lookup  # noqa: E402


def test_observation_retains_only_the_dated_source_position():
    field = {"type": ["chemical"], "chebi_id": ["1"]}
    kits = {"API test": {"a": field, "b": field, "c": field, "d": {"type": ["other"]},
                         "e": {"type": ["chemical"], "chebi_id": []}}}
    owner = {"b": "-", "@ref": [7, 8], "a": "+", "c": [], "d": "+", "e": "+"}
    rows = lookup.observation_sources({lookup.SECTION: {"API test": owner}}, kits, {"API test": {"+"}})
    assert rows == {"kgmicrobe.assay:API_test_a": [("panel", [0, None, 2], owner)]}
    assert not lookup.observation_sources({lookup.SECTION: {"API test": [owner]}}, kits, {"API test": {"+"}})


def test_different_panel_cells_can_share_a_normalized_identifier():
    field = {"type": ["chemical"], "chebi_id": ["1"]}
    kits = {"API x y": {"a": field}, "API x_y": {"a": field}}
    obj = {lookup.SECTION: {name: {"a": "-"} for name in kits}}
    rows = lookup.observation_sources(obj, kits, {name: {"-"} for name in kits})
    assert [r[1] for r in rows["kgmicrobe.assay:API_x_y_a"]] == [[0, None, 0], [1, None, 0]]


def test_wrong_control_refuses_before_expansion(tmp_path, monkeypatch):
    saved = tmp_path / "pilot.json.gz"
    saved.write_bytes(b"incorrect")
    saved.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["lookup", "--root", "absent", "--kg", "absent", "--out", str(tmp_path), "--full"])
    with pytest.raises(ValueError, match="before population access"):
        lookup.main()


def test_standalone_verifier_rejects_changed_control_even_with_consistent_counts(tmp_path):
    row = dict(ordinal=15, row_sha256="right", producer=[[2, "p"]], source_class="unique_panel",
               candidates=[dict(source="panel", position=[1, None, 0], reference_bindings=[], doi=[], pmid=[])])
    original = dict(record_index=2, originals=[row], citation_items={})
    path = tmp_path / "rows.jsonl.gz"
    altered = dict(original, originals=[dict(row, row_sha256="different")])
    path.write_bytes(gzip.compress(lookup.encode(altered)))
    with pytest.raises(ValueError, match="Bound control differs"):
        lookup.verify(path, lookup.digest(path.read_bytes()), {}, control_record=original)
    path.write_bytes(gzip.compress(lookup.encode(dict(original, originals=[dict(row, ordinal=16)]))))
    with pytest.raises(ValueError, match="lacks its bound control"):
        lookup.verify(path, lookup.digest(path.read_bytes()), {}, control_record=original)


def test_standalone_verifier_rejects_self_consistent_replacement_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(lookup, "verify", lambda *args, **kwargs: {
        "counts": {"originals": 1}, "by_class": {"unique_panel": {"with_typed_doi": 1}}})
    lookup.verify_saved(tmp_path, False)
    summary = tmp_path / "summary.json"
    summary.write_bytes(lookup.encode({"lookup_sha256": "new-byte-stream"}))
    summary.chmod(0o600)
    with pytest.raises(ValueError, match="differs from measured version"):
        lookup.verify_saved(tmp_path, True)
