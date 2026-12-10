"""Exercise sign-specific ownership independently of record or bibliography membership."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from join_opposed_gram_references_20261210 import bind_pair, summary  # noqa: E402


def test_opposite_signs_and_same_record_bibliography_are_not_interchangeable():
    member = {"bacdive_id": 42, "occurrences": {"positive": [1, 2], "negative": [3]}}
    record = {"Morphology": {"cell morphology": [{"gram stain": "positive", "@ref": [1, "002"]},
                                                  {"gram stain": "negative", "@ref": 3},
                                                  {"gram stain": "variable"}]},
              "Reference": [{"@id": 1, "pubmed": 99}, {"@id": 2, "catalogue": "A"},
                            {"@id": "3"}, {"@id": 3}]}
    field_doi = {"role": "reference_doi", "reference_pointer": "/0/Reference/0", "normalized_doi": "a"}
    ambiguous = {"role": "reference_doi", "reference_pointer": "/0/Reference/2", "normalized_doi": "b"}
    bibliography = {"role": "bibliography_doi", "reference_pointer": None, "normalized_doi": "c"}
    result = bind_pair(record, 0, member, [field_doi, ambiguous, bibliography])
    assert result["record_doi_mentions"] == [field_doi, ambiguous, bibliography]
    positive, catalogue = result["observations"]["positive"][0]["bindings"]
    assert positive["items"][0]["doi_mentions"] == [field_doi]
    assert positive["items"][0]["pubmed"] == 99
    assert catalogue["items"][0]["catalogue"] == "A"
    assert result["other_gram_values"] == [{"pointer": "/0/Morphology/cell morphology/2/gram stain",
                                           "raw_value": "variable"}]
    negative = result["observations"]["negative"][0]["bindings"][0]
    assert negative["resolution"] == "ambiguous" and len(negative["items"]) == 2
    counts = summary([result])
    assert counts["negative"]["occurrences_with_field_doi"] == 0
    assert counts["negative"]["occurrences_with_unresolved_or_ambiguous_reference"] == 1
    assert counts["positive"]["occurrences_with_field_doi"] == 2
    assert counts["positive"]["distinct_field_doi_keys"] == 1


def test_missing_field_or_reference_is_preserved():
    member = {"bacdive_id": 5, "occurrences": {"positive": [11], "negative": [12]}}
    record = {"Morphology": [{"cell morphology": {"gram stain": "negative"}}]}
    result = bind_pair(record, 7, member, [])
    assert result["observations"]["positive"] == []
    [field] = result["observations"]["negative"]
    assert field["field_pointer"] == "/7/Morphology/0/cell morphology/gram stain"
    assert field["reference_field"] is None
    assert field["bindings"] == [{"raw_id": None, "resolution": "unresolved", "items": []}]
    counts = summary([result])
    assert counts["positive"]["occurrences_with_matching_field"] == 0
    assert counts["negative"]["occurrences_with_matching_field"] == 1
