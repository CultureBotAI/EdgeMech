"""Check that a planned native position is bound to its own acquired article identifiers."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import project_case_pmc_receipts_20261212 as comparison  # noqa: E402


def inputs():
    uid, cid, pointer = "12", "PMC123", "/3/External links/literature/2"
    projection = {"response_sha256":"a", "receipt_sha256":"b", "observed_utc":"2026-12-12T01:02:03Z",
                  "article_ids":{"pmid":[uid], "pmcid":[cid], "doi":["10.1234/test"]}}
    converter = {"pmcid":cid, "converter_response_sha256":"c", "converter_result_index":2}
    plan = {**converter,"needs_front_matter":True, "native_items":[pointer]}
    case = {"pmid":uid,"record_pointer":"/3","item_pointer":pointer,"cases":[{"ordinal":1}],
            "coverage":{"pmc_plan":converter}}
    return case, comparison.row(uid,plan,projection,"PMC front matter"),plan,projection


def test_compare_actual_article_doi_and_reject_changed_deposit(monkeypatch, tmp_path):
    case, actual, plan, projection = inputs()
    def read(path, pmid, pmcid, *, offline):
        assert path == tmp_path and offline is True and (pmid,pmcid) == ("12","PMC123")
        return projection
    monkeypatch.setattr(comparison, "source",read)
    saved = comparison.project(case,actual,plan,tmp_path)
    assert saved["article_id_dois"] == ["10.1234/test"]
    with pytest.raises(ValueError,match="article projection"):
        comparison.project(case,{**actual,"article_id_dois":[]},plan,tmp_path)


@pytest.mark.parametrize("change", [{"record_pointer":"/4"}, {"item_pointer":"/3/Reference/2"}, {"pmid":"13"}])
def test_mismatched_position_fails_before_access(change, tmp_path):
    case, actual, plan, _ = inputs()
    with pytest.raises(ValueError,match="planned case"):
        comparison.project({**case,**change},actual,plan,tmp_path)


@pytest.mark.parametrize("left,right", [(True, 1), (1, True), (1.0, 1), (1, 1.0), (-1, -1)])
def test_converter_coordinates_must_be_nonnegative_integers(left, right, tmp_path):
    case, actual, plan, _ = inputs()
    case["coverage"]["pmc_plan"]["converter_result_index"] = left
    plan["converter_result_index"] = right
    with pytest.raises(ValueError, match="identifier-converter"):
        comparison.project(case, actual, plan, tmp_path)
