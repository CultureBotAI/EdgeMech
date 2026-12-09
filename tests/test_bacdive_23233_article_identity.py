"""Keep the two type strains, field references and article roles distinct in issue 366."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import overlay_bacdive_23233_article_identity_20261209 as overlay


def citation_fixture():
    authority = json.loads(overlay.AUTHORITY.read_bytes())
    field = "/94/Morphology/cell morphology/0"
    reference = "/94/Reference/0"
    literal = authority["printed_ahead_of_print_doi"]
    pair = {
        "row_number": 3296293, "bacdive_id": 13, "raw_record_indices": [94], "normalized_doi": literal,
        "occurrence_id": "fixture", "row_sha256": "fixture", "producer_rows": [],
        "source_paths": [{"raw_token": literal, "owner_pointer": field, "field_pointer": field + "/cell shape",
                          "ref_pointer": field + "/@ref", "reference_pointer": reference,
                          "pointer": reference + "/doi~1url", "entry_raw_reference_id": 23233,
                          "field_raw_reference_id": 23233}],
    }
    record = {
        "General": {"BacDive-ID": 13}, "Name and taxonomic classification": {"species": "Acetobacter malorum"},
        "Morphology": {"cell morphology": [{"@ref": 23233, "cell shape": "ellipsoidal"}]},
        "Reference": [{"@id": 23233, "doi/url": literal, "title": authority["indexed_article"]["title"]}],
        "External links": {"culture collection no.": "DSM 14337, LMG 1746"},
    }
    return pair, record, authority


def test_two_strains_in_one_paper_do_not_exchange_accessions_or_verdicts():
    pair, record, authority = citation_fixture()
    result = overlay.bind_citation(pair, record, authority)
    assert result["exact_shared_collection_accessions"] == ["DSM 14337", "LMG 1746"]
    assert result["paper_support_for_this_specific_shape"] == "not_assessed_by_this_overlay"
    record["External links"]["culture collection no."] = "DSM 14362, LMG 1625"
    with pytest.raises(ValueError, match="collection"):
        overlay.bind_citation(pair, record, authority)


def test_raw_title_and_field_owner_are_required_even_with_matching_literal_doi():
    pair, record, authority = citation_fixture()
    record["Reference"][0]["title"] = authority["observed_redirect"]["target_title"]
    with pytest.raises(ValueError, match="bibliographic"):
        overlay.bind_citation(pair, record, authority)
    record["Reference"][0]["title"] = authority["indexed_article"]["title"]
    record["Morphology"]["cell morphology"][0]["@ref"] = "23233"
    with pytest.raises(ValueError, match="bibliographic"):
        overlay.bind_citation(pair, record, authority)
