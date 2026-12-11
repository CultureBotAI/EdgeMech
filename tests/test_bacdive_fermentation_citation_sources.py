"""Test relation-bound citation ownership, retained alternatives and real-control gating."""
import gzip
import json
import sqlite3
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_activity_field_citations_20261211 as activity  # noqa: E402
import bacdive_fermentation_citation_sources_20261211 as route  # noqa: E402
import bacdive_signed_utilization_sources_20261211 as signed  # noqa: E402
import compare_bacdive_fermentation_citations_20261211 as coverage  # noqa: E402
from bacdive_seven_family_key_union_20261211 import candidates  # noqa: E402


def fixtures():
    entry = {signed.KIND: "fixture", signed.SIGN: "-", "Chebi-ID": 7, "@ref": 2}
    records = [entry, dict(entry, **{"@ref": 4}), dict(entry, **{signed.SIGN: "+"})]
    panel = {"u": "-", "v": "weak", "w": "+", "x": [], "extra": "-", "@ref": 3}
    well = {"type": ["chemical"], "chebi_id": ["CHEBI:7", "CHEBI:7"]}
    record = {route.SECTION: {signed.BLOCK: records, "API test": panel}}
    panels = {"API test": ({"-"}, dict.fromkeys("uvwx", well))}
    return record, {("fixture", "-")}, panels


def test_relation_chooses_own_parent_despite_identical_target(monkeypatch):
    record, kinds, panels = fixtures()
    pointers = {str(i): [str(i)] for i in (2, 3, 4)}
    papers = {str(i): {"role": "reference_doi", "dois": [["pointer", "key", f"d{i}"]]} for i in (2, 3)}
    monkeypatch.setattr(activity, "record_citations", lambda *a: (papers, pointers))
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
           CREATE TABLE records(record_index, bacdive_id);
           INSERT INTO records VALUES (5, 1);
           CREATE TABLE released(n, bid, target, hash, pin, changed, relation);
           CREATE TABLE produced(n, pin, hash);
        """)
        for n, relation in enumerate((route.ENTRY_RELATION, route.PANEL_RELATION), 1):
            db.execute("INSERT INTO released VALUES (?,?,?,?,?,?,?)", (n, 1, "CHEBI:7", n, str(n)*64, 0, relation))
            db.execute("INSERT INTO produced VALUES (?,?,?)", (n, str(9)*64, n))
        counts = Counter()
        saved = activity.emit_record(db, db, record, 5, 1, kinds, panels, counts,
                                     relations=route.RELATIONS, field_reader=route.source_fields)
    entry, panel = saved["originals"]
    assert [c["position"] for c in entry["candidates"]] == [[0, 0, 1], [0, 1, 1]]
    assert entry["source_class"] == "multiple_entry"
    assert coverage.alternatives(entry) == "multiple_positions_different_owners"
    assert candidates(entry) == (set(), set(), {"d2"})
    assert panel["source_class"] == "unique_panel"
    assert candidates(panel) == ({"d3"}, set(), {"d3"})
    assert panel["candidates"][0]["position"] == [1, None, 0]
    assert counts["also_has_other_relation_position"] == 2


def test_positions_with_one_owner_vs_missing_or_tied_reference():
    case = {"reference_bindings": [{"candidate_items": ["x"]}]}
    second = {"reference_bindings": [{"candidate_items": ["x"]}]}
    row = {"candidates": [case, second]}
    assert coverage.alternatives(row) == "multiple_positions_same_owners"
    second["reference_bindings"][0]["candidate_items"].append("y")
    assert coverage.alternatives(row) == "multiple_positions_incomplete_ownership"


def test_full_refuses_unenrolled_receipt_before_opening_any_population_input(tmp_path):
    pilot = tmp_path / "pilot.jsonl.gz"
    blob = gzip.compress(b"{}")
    pilot.write_bytes(blob)
    pilot.chmod(0o600)
    receipt = tmp_path / "pilot-verification.json"
    receipt.write_text(json.dumps({"lookup_sha256": route.digest(blob)}))
    receipt.chmod(0o600)
    args = SimpleNamespace(out=tmp_path, full=True, pilot_verification=route.digest(receipt.read_bytes()))
    with pytest.raises(ValueError, match="Pilot receipt"):
        route.run(args)


def test_family_selects_only_its_own_panels_and_property(tmp_path, monkeypatch):
    earlier = replace(route.PREVIOUS, predicate="old", panels=1)
    later = replace(route.ADDITIONAL, predicate="new", panels=2)
    kits = [{"kit_name": name, "metpo_predicates": {"negative": {"id": term}}}
            for name, term in [("first", "new"), ("second", "new"), ("third", "old")]]
    monkeypatch.setattr(route, "historical_selectors", lambda *args: ({k["kit_name"]: {} for k in kits}, set()))
    monkeypatch.setattr(route, "checked_file", lambda *args: json.dumps({"api_kits": kits}).encode())
    monkeypatch.setattr(route, "entry_selectors", lambda raw, predicate: {predicate})
    assert route.selectors(tmp_path, tmp_path, family=earlier) == ({"old"}, {"third": ({"-"}, {})})
    assert route.selectors(tmp_path, tmp_path, family=later) == (
        {"new"}, {"first": ({"-"}, {}), "second": ({"-"}, {})})


def test_distinct_panels_for_one_target_preserve_both_local_reference_owners():
    record, kinds, panels = fixtures()
    second = {"extra": "-", "@ref": 15}
    record[route.SECTION]["API second"] = second
    panels["API second"] = ({"-"}, {"extra": {"type": ["chemical"], "chebi_id": ["CHEBI:7"]}})
    matches = route.source_fields(record, kinds, panels)[route.PANEL_RELATION, "CHEBI:7"]
    assert [(p, parent["@ref"]) for _, p, parent in matches] == [([1, None, 0], 3), ([2, None, 0], 15)]


def test_cumulative_source_modes_preserve_the_established_order():
    assert list(coverage.predecessors(route.PREVIOUS)) == []
    assert [f.predicate for f, *_ in coverage.predecessors(route.ADDITIONAL)] == [route.PREVIOUS.predicate]
    assert [f.predicate for f, *_ in coverage.predecessors(route.SOURCE_38)] == [
        route.PREVIOUS.predicate, route.ADDITIONAL.predicate]
