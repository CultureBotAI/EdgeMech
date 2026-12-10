"""Check full signed selection and private article-key attribution on invented records."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest
from test_compilation_gram_article_leads import example

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import trace_all_signed_gram_article_leads_20261210 as audit  # noqa: E402


def original(ordinal, strain, sign, keys):
    return {
        "ordinal": ordinal,
        "bacdive_id": strain,
        "sign": sign,
        "direct_doi_keys": keys,
        "occurrence_id": f"urn:example:{ordinal}",
        "row_sha256": f"{ordinal:064x}",
    }


def run_example(monkeypatch, gram="positive", comparator=False):
    dataset, identity, pair = example(gram=gram)
    sources = {key: val for key, val in pair.items() if key not in ("bacdive_id", "originals")}
    signed = [original(11, 888, "positive", [audit.COMPILATION]), original(29, 999, "negative", [])]
    if comparator:
        signed.append(original(12, 888, "negative", []))
    roster = {"occurrences": signed, "records_by_bacdive_id": {"888": [sources]}}
    pairs, ids, enrolled = audit.select_pairs(roster)
    assert enrolled == {11}
    assert 29 not in ids
    monkeypatch.setattr(
        audit,
        "raw_identities",
        lambda *args: (
            {4: identity},
            {("DSM", "100"): {4}, ("KCTC", "200"): {4}},
            {("A-", "1", ""): {4}},
        ),
    )
    table = audit.CompactCompilation([(1, dataset)])
    return audit.assess_pairs(pairs, ids, enrolled, table, None)


def test_citation_acquisition_and_prior_original_remain_separate(monkeypatch):
    rows = run_example(monkeypatch, comparator=True)
    assert rows[0]["comparator_occurrence_ids"] == ["urn:example:12"]
    result = audit.report("full", rows, [rows[0]["trace"]])
    assert result["same_sign_article_key_to_ordinals"] == {"10.1234/fixture": [11]}
    assert result["summary"]["independent_raw_roles_for_same_sign_leads"] == {"bibliography_doi": 1}
    modified = deepcopy(rows[0]["trace"])
    modified["compilation_links"] = []
    with pytest.raises(ValueError, match="established compilation trace"):
        audit.report("full", rows, [modified])


@pytest.mark.parametrize(
    ("comparator", "status"),
    [
        (False, "opposite_dataset_sign_without_released_comparator"),
        (True, "matches_comparator_sign"),
    ],
)
def test_opposite_table_does_not_supply_an_original_or_same_sign_lead(
    monkeypatch, comparator, status
):
    rows = run_example(monkeypatch, "negative", comparator)
    trace = rows[0]["trace"]
    assert trace["dataset_gram_comparison"] == status
    assert trace["identity_linked_article_doi"] == "10.1234/fixture"
    assert audit.report("full", rows, [])["same_sign_article_key_to_ordinals"] == {}
