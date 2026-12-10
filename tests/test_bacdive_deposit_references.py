"""Test collection ownership, reference ambiguity and bibliography scope on small deposited records."""

import sys
from collections import defaultdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import audit_bacdive_deposit_references_20261210 as audit  # noqa: E402

FIELD = "/17/External links/culture collection no."
OBJ = "kgmicrobe.strain:CC-2"
ORIGINAL = {
    "ordinal": 1,
    "row_sha256": "a" * 64,
    "occurrence_id": "original",
    "bacdive_id": 8,
    "target": OBJ,
}


def refs(ids, original_items, mentions):
    parent = {"@ref": ids}
    raw = {"Reference": original_items}
    return audit.reference_group(
        raw, 17, parent, "/17/External links", {"doi_occurrences": mentions}
    )


def mention(index, ref_id, doi, role="reference_doi"):
    p = f"/17/Reference/{index}"
    return {
        "pointer": p + "/doi~1url",
        "role": role,
        "reference_pointer": p,
        "reference_id": str(ref_id),
        "normalized_doi": doi,
    }


def test_unique_parent_item_with_other_bibliography_and_version():
    group = refs(
        "003",
        [{"@id": 3}, {"@id": 4}],
        [
            mention(0, 3, "own"),
            mention(1, 4, "other"),
            mention(0, 3, "not-own", "bibliography_doi"),
        ],
    )
    raw = {
        17: {
            "tokens": {OBJ: [[FIELD, "CC 2"]]},
            "fields": {FIELD: group},
            "typed_record_mentions": {
                "reference_doi": [["p", "own"], ["q", "other"]],
                "bibliography_doi": [["x", "separate"], ["xx", "own"]],
                "record_doi": [["v", "version"]],
            },
        }
    }
    row = audit.bind(ORIGINAL, ({8: [17]}, {OBJ: {17, 19}}, raw))
    assert row["own_reference_dois"] == ["own"] and row["other_record_owners"] == [19]
    assert group["items"][0]["candidates"][0]["item"] == "/17/Reference/0"
    counts = audit.summary([row], raw)["original_counts_on_unique_raw_record"]
    assert counts["own_doi_also_in_own_record_bibliography"] == 1
    assert counts["has_other_reference_or_bibliography_key"] == counts["record_version_doi"] == 1


@pytest.mark.parametrize(
    ("ids", "raw_ids", "status"),
    [
        ([], [2], "no_reference_id"),
        (["unknown"], [2], "invalid_reference_id"),
        (["02", 2], [2], "repeated_reference_id"),
        ([2], [2, "02"], "ambiguous_reference_item"),
        ([2, 3], [2], "missing_reference_item"),
        ([2, 3], [2, 3], "unique_reference_items"),
    ],
)
def test_reference_id_status_does_not_collapse_distinct_owners(ids, raw_ids, status):
    group = refs(ids, [{"@id": i} for i in raw_ids], [])
    assert group["status"] == status
    raw = {17: {"tokens": {OBJ: [[FIELD, "CC 2"]]}, "fields": {FIELD: group}}}
    row = audit.bind(ORIGINAL, ({8: [17]}, {}, raw))
    assert row["disposition"] == status and row["own_reference_dois"] == []


def test_bilateral_ambiguity_and_exact_token_normalization():
    owners = defaultdict(set)
    raw = {"External links": [{"culture collection no.": "CC 2, CC-2, CC 20, cc 2", "@ref": 3}]}
    matches = audit.raw_parents(raw, 17, {OBJ}, owners)[0][2]
    assert matches == [(OBJ, "CC 2"), (OBJ, "CC-2")]
    raw_records = {17: {"tokens": {OBJ: [[FIELD, t] for _, t in matches]}}}
    row = audit.bind(ORIGINAL, ({8: [17]}, owners, raw_records))
    assert row["disposition"] == "ambiguous_matching_token" and not row["own_reference_dois"]
    raw_records[18] = {"tokens": {}}
    assert (
        audit.bind(ORIGINAL, ({8: [17, 18]}, owners, raw_records))["disposition"]
        == "duplicate_raw_id"
    )
    assert audit.bind(ORIGINAL, ({}, owners, raw_records))["disposition"] == "missing_raw_id"
