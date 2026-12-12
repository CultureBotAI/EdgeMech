"""Check dataset roles, separate native link identifiers, ambiguous references and full-register scope."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import verify_straininfo_record_citations_20261212 as si  # noqa: E402


def test_multiple_record_datasets_have_separate_local_owners_and_can_disagree():
    record = {
        "General": {"BacDive-ID": 8},
        "External links": {
            "straininfo link": [{"@ref": 11, "straininfo": 101}, {"@ref": "12", "straininfo": 999}]
        },
        "Reference": [
            {"@id": "11", "doi/url": "10.60712/SI-ID101.1"},
            {"@id": 12, "doi/url": "10.60712/SI-ID102.2"},
        ],
    }
    row = si.compare_native(3, record)
    a, b = row["citations"]
    assert a["item"] == "/3/Reference/0"
    assert a["owners"] == [
        {
            "owner": "/3/External links/straininfo link/0",
            "field": "/3/External links/straininfo link/0/straininfo",
            "raw_id": 101,
            "equal_numeric_id": True,
            "unique_numbered_item": True,
        }
    ]
    assert b["owners"][0]["equal_numeric_id"] is False
    record["Reference"].append({"@id": 11, "title": "Unrelated numbered item"})
    assert (
        si.compare_native(3, record)["citations"][0]["owners"][0]["unique_numbered_item"] is False
    )


def test_unlinked_doi_and_uncited_identifier_are_both_observable():
    rec = {
        "General": {"BacDive-ID": 10},
        "External links": {"straininfo link": {"@ref": 22, "straininfo": 1000}},
        "Reference": {"@id": 21, "doi/url": si.CONTROL},
    }
    row = si.compare_native(7, rec)
    assert row["links"][0]["bindings"] == [{"raw": 22, "items": []}]
    assert row["citations"][0]["owners"] == []


def test_only_full_registry_record_can_supply_the_cross_database_backlink():
    citation = {"doi": si.CONTROL}
    ids = [
        {"identifier": "SI-ID 1000", "identifierType": "StrainInfo ID"},
        {"identifier": "8", "identifierType": "BacDive ID"},
    ]
    alts = [
        {"alternateIdentifier": v["identifier"], "alternateIdentifierType": v["identifierType"]}
        for v in ids
    ]
    attrs = dict(
        doi=si.CONTROL,
        titles=[],
        types={"resourceTypeGeneral": "Dataset"},
        identifiers=ids,
        alternateIdentifiers=alts,
        url="https://straininfo.dsmz.de/strain/1000",
    )
    document = {"data": {"id": si.CONTROL, "attributes": attrs}}
    assert si.rich_control({"bacdive_id": 8}, citation, document)["identifiers"] == ids
    with pytest.raises(ValueError, match="identifier fields"):
        si.rich_control({"bacdive_id": 9}, citation, document)
    attrs["url"] = "https://straininfo.dsmz.de/strain/1001"
    with pytest.raises(ValueError, match="identifier fields"):
        si.rich_control({"bacdive_id": 8}, citation, document)


def test_full_scan_authenticates_control_before_reading_population(tmp_path, monkeypatch):
    monkeypatch.setattr(
        si, "assemble", lambda *args: pytest.fail("opened population before control")
    )
    output = tmp_path / "out"
    with pytest.raises(FileNotFoundError):
        si.run(tmp_path, tmp_path / "raw", output, "0" * 64)
    data = si.encode(
        {
            "inputs": dict(si.PINS, raw=si.RAW_SHA),
            "rows": [{"bacdive_id": 144235, "citations": [{"doi": si.CONTROL}]}],
        }
    )
    si.publish(output / "pilot.json", data)
    with pytest.raises(ValueError, match="digest differs"):
        si.run(tmp_path, tmp_path / "raw", output, "0" * 64)
    with pytest.raises(ValueError, match="digest differs"):
        si.run(tmp_path, tmp_path / "raw", output, si.digest(data))
