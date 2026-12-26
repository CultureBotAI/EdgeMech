"""EdgeMech #345 regression tests for release binding and source diagnostics."""

import importlib
import json
import sqlite3
import zlib
from contextlib import closing, nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def helpers(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))


def test_replay_checkout_and_exact_findings(tmp_path, monkeypatch):
    replay = importlib.import_module("replay_bacdive_140893_house_rule_20261209")
    monkeypatch.setattr(replay.subprocess, "check_output", lambda *a, **k: "unrelated")
    with pytest.raises(ValueError, match="release base"):
        replay.replay(tmp_path, tmp_path)
    receipt = replay.PACKET.with_name("bacdive-140893-project-convention-20261209.json")
    examples = json.loads(receipt.read_bytes())["upstream_endpoint_diagnostics"]
    house = SimpleNamespace(severity="INFO", examples=examples,
                            message="2 edges conform only under a house allowance, not the model (2 rules)")
    summary = SimpleNamespace(severity="INFO", message="Domain/range OK across 1 constrained edges")
    assert replay.checked_diagnostics([house, summary]) == examples
    for findings in ([house], [house, summary, summary], [house, house]):
        with pytest.raises(ValueError, match="finding"):
            replay.checked_diagnostics(findings)
    house.examples = [examples[0], examples[0]]
    with pytest.raises(ValueError, match="convention"):
        replay.checked_diagnostics([house, summary])


def test_shape_parent_must_itself_advertise_and_alias_must_be_unique(monkeypatch):
    audit = importlib.import_module("check_bacdive_shape_keywords_20261209")
    routing = b"bacdive_field\tmetpo_parent_id\nother\tX\ncell_shape\tMETPO:1000666\n"
    aliases = b"subject_label_normalized\tsubject_label\tobject_id\nconflict\tconflict\tX\n"
    monkeypatch.setattr(audit, "source", lambda kg, name: routing if "routing" in name else aliases)
    sheet = b"ID\tbacdive keyword synonym\nX\tGeneral.keywords\nY\tshape|conflict\n"
    assert audit.licensed_aliases(None, sheet, {"shape": "Y", "conflict": "Y"}) == {"shape": "Y"}
    assert not audit.registered_keyword_path(None, sheet)[1]
    assert audit.registered_keyword_path(None, sheet + b"METPO:1000666\tGeneral.keywords\n")[1]
    cases = [dict(raw_record_index=1, exact_shape_keywords=["tag"] * i) for i in (0, 2)]
    assert audit.keyword_counts(cases) == dict(distinct_raw_records=1,
                                               matching_tags_per_occurrence={"0": 1, "2": 1})


def test_invalid_and_partially_catalogued_owner(monkeypatch):
    audit = importlib.import_module("count_bacdive_shape_field_joins_20261209")
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE metadata(key, value);
            INSERT INTO metadata VALUES ('phase', 'full');
            CREATE TABLE records(record_index, bacdive_id);
            CREATE TABLE reference_entries(record_index, reference_id, pointer);
            CREATE TABLE doi_occurrences(record_index, reference_pointer, reference_id, role, normalized_doi);
            CREATE TABLE field_reference_links(record_index, owner_pointer, reference_id);
            INSERT INTO field_reference_links VALUES(1,'/1/Morphology/cell morphology',NULL);
        """)
        db.execute("INSERT INTO metadata VALUES ('raw_sha256',?)", (audit.RAW,))
        monkeypatch.setattr(audit, "verified_catalog", lambda *_: nullcontext(db))
        _, dois, states, references = audit.field_dois(None, set())
        known = states[1, "/1/Morphology/cell morphology"]
        assert not dois and known == {None: "invalid_reference"}
        assert audit.uncatalogued_owner({"@ref": [None, 3]}, {}, references.get(1, {}), known) == (
            {"raw_missing_reference"}, set())
        assert list(audit.section_objects([[{"@id": 1}]], "/1/Reference")) == [
            ("/1/Reference/0/0", {"@id": 1})]


@pytest.mark.parametrize("bitmap", [b"", b"\x01\x00", b"\x02"])
def test_invalid_bitmap_even_with_correct_digest(tmp_path, monkeypatch, bitmap):
    audit = importlib.import_module("count_bacdive_shape_field_joins_20261209")
    link = importlib.import_module("link_bacdive_cell_shape_citations_20261209")
    compressed = zlib.compress(bitmap)
    (tmp_path / "part").write_bytes(compressed)
    part = dict(first=1, last=1, file="part", sha256=audit.sha(compressed), bitmap_sha256=audit.sha(bitmap))
    manifest = json.dumps(dict(release_manifest_sha256=link.RELEASE, edge_member_sha256="edges",
                               partitions=[part])).encode()
    (tmp_path / "selected-scope-manifest.json").write_bytes(manifest)
    for module in (audit, link):
        monkeypatch.setattr(module, "SCOPE", audit.sha(manifest))
    with pytest.raises(ValueError, match="bitmap"):
        audit.eligible_ordinals(tmp_path)
    with pytest.raises(ValueError, match="bitmap"):
        link.masks(tmp_path, "edges")


def test_model_ancestry_and_producer_integrity(tmp_path):
    model = importlib.import_module("check_bacdive_140893_shape_model_20261209")
    classes = {"item": {"is_a": "base", "mixins": ["other"]}, "base": {}, "other": {"is_a": "base"}}
    assert model.ancestry(classes, "item") == set(classes)
    compare = importlib.import_module("compare_bacdive_shape_control_producers_20261209")
    data = b"id\tname\n" + compare.SUBJECT + b"\tname\n"
    path = tmp_path / "nodes.tsv"
    path.write_bytes(data)
    descriptor = dict(bytes=len(data), sha256=compare.digest(data))
    assert compare.pinned_member(path, descriptor, "node")["rows"][0]["row_number"] == 1
    path.write_bytes(data + b"x\ty\n")
    with pytest.raises(ValueError, match="Changed member"):
        compare.pinned_member(path, descriptor, "node")
