"""Check per-original addition, raw source roles and the accession canary guard."""

import importlib
import sys
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("replay_authored_accession_citations_20261210")


def test_per_original_gain_can_already_exist_elsewhere(helper):
    raw = {
        "role": "reference_doi",
        "normalized_doi": "paper",
        "pointer": "/12/r",
        "character_span": [0, 5],
    }
    direct = {
        "ordinal": 1,
        "occurrence_id": "first",
        "row_sha256": "row",
        "record_resolution": "all_ids_have_raw_records",
        "scope_disposition": "eligible",
        "release_locators": [],
        "strains": [{"resolution": "unique_raw_record", "records": [{"doi_occurrences": [raw]}]}],
    }
    entry = dict(direct, report_sha256="source")
    native = dict(
        direct,
        explicit_release_lookup=direct,
        accession_state="no_supported_accession",
        accession_routes=[],
        accepted_unique_accession_keys={},
    )
    first = helper.compare(entry, direct, native, {}, [])
    second = dict(
        first,
        ordinal=2,
        accession_state="saved_occurrence",
        explicit_typed_keys=[],
        accession_typed_keys=["paper"],
        additional_typed_keys_for_original=["paper"],
        accession_routes=[{"route": {"resolution": "unique_exact_accession"}}],
        accepted_unique_accession_keys={"field_pmid": ["123"], "bibliography_doi": ["paper"]},
    )
    total = helper.summarize([first, second])
    assert total["originals_gaining_typed_key"] == 1
    assert total["distinct_keys_in_union"] == 1
    assert total["accession_keys_absent_from_direct_population"] == []
    assert total["accepted_distinct_keys_by_role"]["field_pmid"] == 1
    other_role = deepcopy(direct)
    other_role["strains"][0]["records"][0]["doi_occurrences"][0]["role"] = "record_doi"
    with pytest.raises(ValueError, match="different original sources"):
        helper.compare(entry, other_role, native, {}, [])


def test_unrecognized_pilot_fails_before_source_read(helper, tmp_path, monkeypatch):
    pilot = tmp_path / "pilot.json.gz"
    pilot.write_bytes(b"replaced")
    pilot.chmod(0o600)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "replay",
            "--evidence",
            str(tmp_path),
            "--census",
            str(tmp_path),
            "--out",
            str(tmp_path / "result"),
            "--verified-pilot",
            str(pilot),
        ],
    )
    with pytest.raises(ValueError, match="Unrecognized pilot"):
        helper.main()
    assert not (tmp_path / "result").exists()
