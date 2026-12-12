"""Exercise strict source-role and strain requirements across an LPSN name transfer."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import trace_barberan_basonym_sources_20261212 as audit
from trace_barberan_basonym_sources_20261212 import registry_witness


@pytest.fixture
def inputs():
    types = ["EX-1", "DSM 11", "LMG 22"]
    current = {"id": 8, "basonym_id": 7, "type_strain_names": types,
               "publication_doi": "10.1000/transfer"}
    earlier = {"id": 7, "lpsn_correct_name_id": 8, "type_strain_names": types,
               "publication_doi": "10.1000/original"}
    fields = {"strain name": "EX-1", "article doi": "10.1000/original",
              "culture collection codes": "DSM=11|LMG=22"}
    source = {"type_status": [{"value": "yes"}], "raw_collection_fields": [{"literal": "DSM 11, LMG 22"}]}
    return current, earlier, fields, {"strain_designation": "EX-1"}, source


def test_original_article_and_transfer_remain_separate(inputs):
    state, witness = registry_witness(*inputs)
    assert state == "supported"
    assert witness["doi"] == "10.1000/original"
    assert witness["current_name_publication"] == "10.1000/transfer"
    assert witness["deposits"] == ["DSM 11", "LMG 22"]


@pytest.mark.parametrize(("index", "field", "value", "reason"), [
    (0, "basonym_id", 6, "no_reciprocal_basonym"),
    (1, "lpsn_correct_name_id", 9, "no_reciprocal_basonym"),
    (2, "article doi", "10.1000/transfer", "original_publication_disagrees"),
    (3, "strain_designation", "EX-2", "type_designation_unconfirmed"),
    (4, "type_status", [{"value": "no"}], "type_designation_unconfirmed"),
    (1, "type_strain_names", ["EX-1", "DSM 11", "LMG 022"], "fewer_than_two_shared_collection_banks"),
])
def test_incomplete_concordance_stays_open(inputs, index, field, value, reason):
    inputs[index][field] = value
    assert registry_witness(*inputs) == (reason, {})


def test_full_requires_authentic_pilot_before_opening_population(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "checked", lambda *args: pytest.fail("Population input opened"))
    with pytest.raises(FileNotFoundError):
        audit.measure(tmp_path, tmp_path, tmp_path, "full")
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(b"{}")
    pilot.chmod(0o600)
    with pytest.raises(ValueError, match="Invalid saved pilot"):
        audit.measure(tmp_path, tmp_path, tmp_path, "full")
