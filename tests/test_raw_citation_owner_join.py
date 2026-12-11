"""Require the actual record-local source item and its own DOI-bearing reference."""

import copy
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from reconcile_retained_raw_citation_owners_20261211 import direct_item  # noqa: E402


def example():
    item = {"@ref": 17, "synthetic_input": True}
    record = {"General": {"BacDive-ID": 3}, "metadata": {"fields": [copy.deepcopy(item)]},
              "Reference": [{"@id": 17, "doi/url": "https://doi.org/10.1234/Test"}]}
    diagnostic = {"record_id": 3, "record_position": 5, "source_record": item,
                  "source_path": ["metadata", "fields", 0]}
    locator = {"doi": "10.1234/test", "numbered_reference_id": 17,
               "owner_pointer_sha256": hashlib.sha256(b"/4/metadata/fields/0").hexdigest(),
               "numbered_doi_pointer": "/4/Reference/0/doi~1url"}
    return record, diagnostic, locator


def test_exact_raw_parent_and_its_own_citation():
    assert direct_item(4, *example()) == "exact_raw_item_and_immediate_numbered_doi"


@pytest.mark.parametrize("case", ["typed_content", "sibling", "wrong_record", "different_literal",
                                  "duplicate_id", "padded_duplicate_id", "number_type"])
def test_other_positions_or_identifiers_are_held(case):
    record, diagnostic, locator = example()
    if case == "typed_content":
        record["metadata"]["fields"][0]["synthetic_input"] = 1
    elif case == "sibling":
        diagnostic["source_path"][-1] = 1
        record["metadata"]["fields"].append(diagnostic["source_record"])
    elif case == "wrong_record":
        record["General"]["BacDive-ID"] = 4
    elif case == "different_literal":
        record["Reference"][0]["doi/url"] = "10.1234/other"
    elif case == "duplicate_id":
        record["Reference"].append(copy.deepcopy(record["Reference"][0]))
    elif case == "padded_duplicate_id":
        record["Reference"].append({"@id": " 017 ", "doi/url": "10.1234/other"})
    else:
        diagnostic["source_record"]["@ref"] = record["metadata"]["fields"][0]["@ref"] = 17.0
    assert direct_item(4, record, diagnostic, locator) != "exact_raw_item_and_immediate_numbered_doi"
