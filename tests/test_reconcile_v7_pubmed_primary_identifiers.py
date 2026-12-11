"""Check exact native position and source identity in the v7 and PubMed reconciliation."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import reconcile_v7_pubmed_primary_identifiers_20261211 as reader  # noqa: E402


def fixture():
    native = {"pmid": "13", "record_pointer": "/2", "item_pointer": "/2/External links/literature/7",
              "native_role": "bibliography", "openalex_status": "no_doi"}
    item = {**native, "v7_confirmed_doi": ""}
    row = {"article_elocation": [], "article_id_list": [], "normalized_keys": [], "status": reader.EMPTY,
           "response_sha256": "p", "article_index": 0, "native_items": [native["item_pointer"]]}
    page = {"requested": ["13"], "sha256": "p", "observed_utc": "2001-01-01"}
    return native, item, row, page


def test_exact_item_identity_and_assigned_doi_retained():
    native, item, row, page = fixture()
    item["v7_confirmed_doi"] = "10.9999/example"
    assert reader.join_one(native, item, row, page)[5] == "10.9999/example"
    for field in reader.IDENTITY:
        with pytest.raises(ValueError, match="Native record"):
            reader.join_one(native, {**item, field: "different"}, row, page)


def test_requires_empty_primary_fields_and_source_page_membership():
    native, item, row, page = fixture()
    for key in ("article_elocation", "article_id_list", "normalized_keys"):
        with pytest.raises(ValueError, match="Primary DOI"):
            reader.join_one(native, item, {**row, key: ["10.9999/present"]}, page)
    with pytest.raises(ValueError, match="Primary DOI"):
        reader.join_one(native, item, row, {**page, "requested": ["42"]})
