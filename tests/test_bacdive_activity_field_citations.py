"""Exercise source-candidate reconstruction and protected pilot ordering on neutral fixtures."""
import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_activity_field_citations_20261211 as lookup  # noqa: E402
import verify_activity_field_sources_20261211 as audit  # noqa: E402


def test_convergent_source_positions_keep_each_reference():
    panel = {"alpha": {"type": ["enzyme"], "ec_number": ["1"], "go_terms": ["g"]}}
    entry = {"ec": "1", "activity": "-", "@ref": 5}
    r = {lookup.SECTION: {"enzymes": [entry], "API fixture": {"alpha": "-", "@ref": 8}}}
    labels = lookup.field_sources(r, {"API fixture": panel}, {"-"})
    assert set(labels) == {"EC:1", "g", "kgmicrobe.assay:API_fixture_alpha"}
    items = {"r1": {"dois": [["p", "10.1/a", "10.1/a"]]},
             "r2": {"pmids": {"p": [12, "12"]}}}
    sources = [lookup.candidate(e, {"5": ["r1"], "8": ["r2"]}, items) for e in labels["EC:1"]]
    assert lookup.source_class(sources, False, 1) == "convergent_entry_and_panel"
    assert [(s["position"], s["doi"], s["pmid"]) for s in sources] == [
        ([0, 0, 1], ["10.1/a"], []), ([1, None, 0], [], ["12"])]
    assert "alpha" not in json.dumps(sources)
    assert "fixture" not in json.dumps(sources)


def test_excludes_unmodeled_or_other_outcomes_and_deduplicates_targets():
    well = {"type": ["enzyme"], "ec_number": ["1", "1"], "go_terms": []}
    r = {lookup.SECTION: {"API fixture": {"ignore": "-", "one": "-", "two": "+"}}}
    fields = lookup.field_sources(r, {"API fixture": {"one": well, "two": well}}, {"-"})
    assert len(fields["EC:1"]) == 1
    assert len(fields) == 2


def test_missing_and_multi_candidate_ancestry():
    variants = [("entry", [1, None, 0], {"@ref": [5, 7, 9]}), ("entry", [0, None, 0], {})]
    sources = [lookup.candidate(e, {"5": ["b", "a"], "7": ["z"]}, {"a": {"pmids": {"p": [10, "10"]}}})
               for e in variants]
    assert [v["candidate_items"] for v in sources[0]["reference_bindings"]] == [["a", "b"], ["z"], []]
    assert sources[0]["pmid"] == []
    assert lookup.source_class(sources, False, 1) == "multiple_entry"
    assert lookup.source_class([], False, 1) == "unresolved_raw_field"
    assert lookup.source_class(sources, True, 1) == "unresolved_finalization"
    assert lookup.source_class(sources, False, 2) == "unresolved_producer"


def test_bad_pilot_refused_before_opening_inputs(tmp_path, monkeypatch):
    pilot = tmp_path / "pilot.json.gz"
    pilot.write_bytes(b"changed")
    pilot.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["lookup", "--root", "absent", "--kg", "absent", "--out", str(tmp_path), "--full"])
    with pytest.raises(ValueError, match="before population"):
        lookup.main()


def test_auditor_recomputes_item_dois_before_credit(tmp_path):
    entry = dict(source="entry", position=[1, 0, 2], reference_bindings=[dict(candidate_items=["p"])],
                 doi=["10.1/a"], pmid=[])
    row = dict(ordinal=5, row_sha256="pin", producer=[[9, "pin"]], source_class="unique_entry", candidates=[entry])
    record = dict(originals=[row], citation_items={"p": {"dois": [["p/doi", "10.1/a", "10.1/a"]]}})
    path = tmp_path / "one.gz"
    path.write_bytes(gzip.compress(lookup.encode(record)))
    result = audit.verify(path, lookup.digest(path.read_bytes()), {})
    assert result["counts"]["distinct_single_candidate_doi_keys"] == 1
    entry["doi"].clear()
    path.write_bytes(gzip.compress(lookup.encode(record)))
    with pytest.raises(ValueError, match="Candidate identifiers differ"):
        audit.verify(path, lookup.digest(path.read_bytes()), {})
