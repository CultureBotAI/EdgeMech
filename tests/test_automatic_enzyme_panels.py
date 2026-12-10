"""Synthetic controls for record-local enzyme/panel attribution and private publication."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("trace_automatic_enzyme_panels_20261210")


def test_repeated_refs_preserve_candidates_and_item_scoped_doi_and_pmid(tool):
    refs = [
        ("/1/Reference/0", {"@id": 5, "pubmed": 100}),
        ("/1/Reference/1", {"@id": "005", "doi/url": "https://example.org/x", "Pubmed-ID": "101"}),
        ("/1/Reference/2", {"@id": 6}),
    ]
    mentions = [
        {"role": "reference_doi", "reference_pointer": "/1/Reference/1"},
        {"role": "bibliography_doi", "reference_pointer": "/1/Reference/1"},
        {"role": "reference_doi", "reference_pointer": "/1/Reference/2"},
    ]
    parsed = tool.references(refs, mentions, {"@ref": [5, "005", 7, True]}, "/1/p/0")
    first, repeated, absent, invalid = parsed["tokens"]
    assert [t["pointer"] for t in parsed["tokens"]] == [f"/1/p/0/@ref/{i}" for i in range(4)]
    assert first["candidates"] == repeated["candidates"]
    assert first["status"] == repeated["status"] == "ambiguous_items"
    assert absent["status"] == invalid["status"] == "missing_item"
    a, b = first["candidates"]
    assert a["doi_mentions"] == [] and b["doi_mentions"] == mentions[:1]
    assert a["pmids"] == [{"pointer": "/1/Reference/0/pubmed", "raw": 100, "pmid": "100"}]
    assert b["urls"][0]["pointer"] == "/1/Reference/1/doi~1url"
    assert b["pmids"][0]["pointer"] == "/1/Reference/1/Pubmed-ID"


def test_raw_repeat_and_conflicting_field_signs_stay_unresolved(tool):
    panels = {"API EXAMPLE": [{"PAL": "+", "@ref": 6}, {"PAL": "-", "@ref": 7}, {"other": "+"}]}
    kit = {
        "api_kits": [
            {
                "kit_name": "api example",
                "wells": [
                    {"name": "PAL", "label": ["A different activity"], "ec_number": ["0.0.0.0"]},
                ],
            }
        ]
    }
    found = tool.named_panel(panels, "/1/p", "API Example", "+", [], [], kit)
    first, second, third = found["instances"]
    assert first["fields"] == [
        {"pointer": "/1/p/API EXAMPLE/0/PAL", "field": "PAL", "raw": "+", "polarity": "matches"}
    ]
    assert second["fields"][0]["polarity"] == "opposes"
    assert third["fields"] == [] and third["references"]["status"] == "missing_ref"
    assert found["field_derivation"] == found["chemistry_and_edition"] == "unresolved"
    assert found["served_kit_candidates"][0]["ec_number"] == ["0.0.0.0"]
    assert tool.named_panel({}, "", "API EXAMPLE", "-", [], [], kit)["instances"] == []


def test_automatic_filter_does_not_assign_bibliographic_entries(tool):
    raw = {
        "owner": {
            "title_or_catalogue": "Automatically annotated from API Sample",
            "typed_reference_dois": [],
        }
    }
    with_doi = {"owner": {**raw["owner"], "typed_reference_dois": [{"role": "reference_doi"}]}}
    assert tool.automatic_entries({"competing_enzyme_entries": [raw, with_doi]}) == [raw]


def test_publication_does_not_adopt_or_replace_a_competing_output(tool, tmp_path):
    path = tmp_path / "out.json"
    tool.publish(path, b"private")
    assert path.stat().st_mode & 0o777 == 0o600 and path.read_bytes() == b"private"
    path.chmod(0o644)
    with pytest.raises(FileExistsError):
        tool.publish(path, b"private")
    assert path.stat().st_mode & 0o777 == 0o644


def test_final_path_still_has_private_mode(tool, tmp_path, monkeypatch):
    path = tmp_path / "out.json"
    verify = tool.replay.read_private

    def change_mode_after_read(target, expected):
        verify(target, expected)
        target.chmod(0o644)

    monkeypatch.setattr(tool.replay, "read_private", change_mode_after_read)
    with pytest.raises(ValueError, match="identity changed"):
        tool.publish(path, b"private")


@pytest.mark.parametrize("changed", ["summary", "raw_sha256"])
def test_complete_pilot_pins_outer_metadata_as_well_as_its_row(
    tool, tmp_path, monkeypatch, changed
):
    record = {
        "phase": "pilot",
        "records": [{"example": 1}],
        "summary": {"records": 1},
        "raw_sha256": "a" * 64,
    }
    path = tmp_path / "pilot.json"
    path.write_bytes(tool.encoded(record))
    canonical = tool.digest(path.read_bytes())
    monkeypatch.setattr(tool, "PILOT", canonical)
    assert tool.accepted_pilot(path, canonical) == record
    path.write_bytes(tool.encoded({**record, changed: "different"}))
    with pytest.raises(ValueError):
        tool.accepted_pilot(path, tool.digest(path.read_bytes()))
    with pytest.raises(ValueError):
        tool.accepted_pilot(path, canonical)
