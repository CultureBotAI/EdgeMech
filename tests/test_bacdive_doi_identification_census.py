"""Check disjoint literal DOI accounting and the separate citation-identity overlay."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from bacdive_doi_identification_census_20261210 import census, read_accepted_med  # noqa: E402


def sources():
    keys = {
        "dataset": {"resource_type_from_scheme": "StrainInfo dataset", "same_item_pmids": {},
                    "mentions": {"bibliography_doi": 4}},
        "paired": {"resource_type_from_scheme": "unclassified", "same_item_pmids": {"1": {}, "2": {}},
                   "mentions": {"reference_doi": 1, "bibliography_doi": 1}},
        "other": {"resource_type_from_scheme": "unclassified", "same_item_pmids": {},
                  "mentions": {"reference_doi": 3}},
    }
    pairs = [{"raw_doi": "paired", "raw_pmid": pmid, "status": status}
             for pmid, status in [("1", "DOI_MATCH"), ("2", "DOI_DIFFERS")]]
    return keys, {"other": {"state": "missing_at_both_registries"}}, {
        "other": {"indexed_doi": "paired", "raw_items": [{"doi_pointer": "x"}, {"doi_pointer": "y"}]},
    }, pairs


def test_two_reported_pmids_and_alias_target_keep_one_row_per_literal():
    result = census(*sources())
    summary = result["summary"]
    assert summary["literal_keys"] == 3 and summary["same_item_pairs"] == 2
    assert summary["same_item_key_status_combinations"] == {"DOI_DIFFERS + DOI_MATCH": 1}
    assert summary["identification_by_literal"] == {
        "straininfo_scheme_only": 1, "med_exact_with_other_pair_status": 1,
        "external_citation_identity_only": 1,
    }
    assert summary["external_citation_items"] == 2
    assert summary["external_acquisition_dois_outside_selected_keys"] == 0
    assert summary["typed_mentions_by_group"]["same_item_med"] == {"reference_doi": 1, "bibliography_doi": 1}
    assert result["literal_dois"]["other"]["registry_status"] == "missing_at_both_registries"


@pytest.mark.parametrize("change", ["missing_med", "duplicate_med", "extra_med", "cross_group",
                                    "missing_registry", "alias_on_registered", "extra_registry"])
def test_missing_extra_or_overlapping_inputs_refused(change):
    keys, registry, aliases, pairs = sources()
    if change == "missing_med":
        pairs.pop()
    elif change == "duplicate_med":
        pairs.append(pairs[0])
    elif change == "extra_med":
        pairs.append({"raw_doi": "absent", "raw_pmid": "3", "status": "DOI_DIFFERS"})
    elif change == "cross_group":
        registry["dataset"] = registry["other"]
    elif change == "missing_registry":
        registry.clear()
    elif change == "extra_registry":
        registry["added"] = registry["other"]
    else:
        registry["other"] = {"state": "resolved", "provider": "Crossref", "metadata": {"type": "book"}}
    with pytest.raises(ValueError):
        census(keys, registry, aliases, pairs)


def test_absence_and_lookup_failure_remain_explicit():
    keys, registry, _, pairs = sources()
    pairs[0]["status"] = "PMID_NOT_RETURNED"
    pairs[1]["status"] = "INDEXED_DOI_ABSENT"
    registry["other"] = {"state": "registry_error"}
    summary = census(keys, registry, {}, pairs)["summary"]
    assert summary["same_item_pair_status"] == {"PMID_NOT_RETURNED": 1, "INDEXED_DOI_ABSENT": 1}
    assert summary["identification_by_literal"]["med_no_exact_doi_confirmation"] == 1
    assert summary["residual_registry_states"] == {"registry_error": 1}


def test_full_refuses_replacement_table_and_matching_receipt(tmp_path, monkeypatch):
    table = tmp_path / "table.gz"
    receipt = tmp_path / "receipt.json"

    def write_pair(publication_type):
        table.write_bytes(gzip.compress(json.dumps({
            "pairs": [{"status": "DOI_MATCH", "indexed_publication_type": publication_type}],
        }).encode(), mtime=0))
        receipt.write_text(json.dumps({
            "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
            "counts_by_pair": {"DOI_MATCH": 1},
        }))
        return hashlib.sha256(receipt.read_bytes()).hexdigest()

    original = write_pair("journal article")
    monkeypatch.setattr("bacdive_doi_identification_census_20261210.FULL_RECEIPT", original)
    _, accepted = read_accepted_med("full", table, receipt, original)
    assert accepted["pairs"][0]["indexed_publication_type"] == "journal article"
    revised = write_pair("book")
    with pytest.raises(ValueError, match="reviewed MED receipt"):
        read_accepted_med("full", table, receipt, revised)
