"""Test the selected variable observation and source-role aggregation on synthetic records."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from trace_variable_gram_references_20261211 import field_identifiers, traced_record  # noqa: E402


def test_other_gram_observation_and_bibliography_are_not_owners():
    raw = {
        "General": {"BacDive-ID": 42},
        "Morphology": {
            "cell morphology": [
                {"gram stain": "variable", "@ref": 8},
                {"gram stain": "positive", "@ref": 7},
            ]
        },
        "Reference": [{"@id": 8, "pubmed": 23}, {"@id": 7, "pubmed": 24}],
    }
    mentions = [
        {"role": "reference_doi", "reference_pointer": "/3/Reference/0", "normalized_doi": "first"},
        {
            "role": "reference_doi",
            "reference_pointer": "/3/Reference/1",
            "normalized_doi": "second",
        },
        {"role": "bibliography_doi", "normalized_doi": "third"},
    ]
    record = traced_record(raw, 3, mentions, "variable")
    assert (
        record["candidate_fields"][0]["field_pointer"]
        == "/3/Morphology/cell morphology/0/gram stain"
    )
    assert record["other_gram_field_count"] == 1
    assert field_identifiers([record]) == {
        "field_extent": "single_field",
        "doi_possible": ["first"],
        "doi_common": ["first"],
        "pmid_possible": ["23"],
        "pmid_common": ["23"],
    }


def test_general_keyword_has_its_own_parent_and_empty_alternative_remains():
    raw = {
        "General": {"BacDive-ID": 42, "keywords": ["variable"], "@ref": 4},
        "Morphology": {"cell morphology": {"gram stain": "variable"}},
        "Reference": {"@id": 4, "pubmed": "34"},
    }
    record = traced_record(raw, 3, [], "variable")
    assert record["candidate_fields"][1]["field_pointer"] == "/3/General/keywords/0"
    assert record["candidate_fields"][1]["reference_field"] == "/3/General/@ref"
    result = field_identifiers([record])
    assert result["field_extent"] == "multiple_fields"
    assert result["pmid_possible"] == ["34"]
    assert result["pmid_common"] == []


def test_ambiguous_reference_retains_candidates_without_promoting_a_pmid():
    raw = {
        "General": {"BacDive-ID": 42},
        "Morphology": {"cell morphology": {"gram stain": "variable", "@ref": 4}},
        "Reference": [{"@id": 4, "pubmed": "34"}, {"@id": 4, "pubmed": "35"}],
    }
    record = traced_record(raw, 3, [], "variable")
    assert record["candidate_fields"][0]["bindings"][0]["resolution"] == "ambiguous"
    assert field_identifiers([record])["pmid_possible"] == []
    assert field_identifiers([record, record])["field_extent"] == "record_missing_or_ambiguous"


def test_corrupt_control_refuses_before_source_traversal(tmp_path, monkeypatch):
    import pytest
    import trace_variable_gram_references_20261211 as trace

    fake = tmp_path / "pilot"
    fake.write_bytes(b"changed")
    fake.chmod(0o600)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "check",
            "--b",
            str(tmp_path),
            "--kg",
            str(tmp_path),
            "--scope",
            str(tmp_path),
            "--census",
            str(tmp_path),
            "--out",
            str(tmp_path / "full"),
            "--control-ordinal",
            "1",
            "--verified-pilot",
            str(fake),
        ],
    )
    with pytest.raises(ValueError, match="fingerprint"):
        trace.main()


def test_keyword_case_layout_and_shared_metpo_path_are_distinct():
    from trace_variable_gram_references_20261211 import keyword_owners

    hits, audit = keyword_owners(
        {"keywords": ["Variable", " variable ", "variable", "var-iable"]}, "variable"
    )
    assert hits == [
        ("/0", "Variable", ["direct_keyword_map"]),
        ("/1", " variable ", ["shared_metpo_keyword_path"]),
        ("/2", "variable", ["direct_keyword_map", "shared_metpo_keyword_path"]),
    ]
    assert (audit["directly_mapped_fields"], audit["shared_path_fields"]) == (2, 2)
    assert keyword_owners({"keywords": "variable"}, "variable")[0] == [
        ("", "variable", ["shared_metpo_keyword_path"])
    ]
    assert keyword_owners({"keywords": "Variable"}, "variable")[0] == []
    assert keyword_owners({}, "variable")[1]["layout"] == "missing"
    assert keyword_owners({"keywords": []}, "variable")[1]["layout"] == "list"


def test_capitalized_keyword_keeps_its_literal_and_actual_general_owner():
    raw = {
        "General": {"BacDive-ID": 42, "keywords": ["Variable"], "@ref": 8},
        "Reference": {"@id": 8, "pubmed": 23},
    }
    record = traced_record(raw, 3, [], "variable")
    (item,) = record["candidate_fields"]
    assert (item["raw_value"], item["field_pointer"], item["reference_field"]) == (
        "Variable",
        "/3/General/keywords/0",
        "/3/General/@ref",
    )
    assert item["generator_routes"] == ["direct_keyword_map"]
    assert field_identifiers([record])["pmid_common"] == ["23"]
