"""Guard field attribution, API completeness and current versus held abstract coverage."""

import json
import sys
from pathlib import Path
from urllib.parse import urlencode

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import field_med_abstract_access_20261210 as access  # noqa: E402


def cache_page(directory, items, requested=("17",), total=None):
    query = access.query_for(requested)
    address = access.ENDPOINT + "?" + urlencode(dict(query=query, resultType="core", format="json",
                                                     pageSize=len(requested)))
    page = {"hitCount": len(items) if total is None else total,
            "request": {"queryString": query, "resultType": "core", "pageSize": len(requested)},
            "resultList": {"result": items}}
    path = directory / (access.digest(address.encode()) + ".json")
    path.write_text(json.dumps(page))
    path.chmod(0o600)


@pytest.mark.parametrize("change", [{"source": "PMC"}, {"pmid": "18"}, {"id": "18", "pmid": "18"}])
def test_wrong_record_is_refused(tmp_path, change):
    item = {"id": "17", "source": "MED", "pmid": "17", **change}
    cache_page(tmp_path, [item])
    with pytest.raises(ValueError, match="MED identity"):
        access.read_page(tmp_path, ["17"], False)


def test_truncated_page_is_refused(tmp_path):
    cache_page(tmp_path, [], total=1)
    with pytest.raises(ValueError, match="omitted records"):
        access.read_page(tmp_path, ["17"], False)


def test_returned_abstract_can_be_reopened_without_a_network_request(tmp_path):
    item = {"id": "17", "pmid": "17", "source": "MED", "doi": "10.0000/Test", "abstractText": "Example."}
    cache_page(tmp_path, [item])
    rows, proof = access.read_page(tmp_path, ["17"], False)
    assert rows["17"]["abstract_sha256"] == access.digest(b"Example.")
    assert rows["17"]["doi"] == "10.0000/test"
    assert rows["17"]["response_sha256"] == proof["sha256"]


def test_paper_from_another_direct_field_key_can_already_cover_the_same_original():
    rows = [(1, "first", "a", {"x", "y"}, []), (2, "second", "b", {"x"}, []),
            (3, "third", "c", set(), [])]
    keys = {"x": {"has_exact_core_abstract": True, "has_reused_abstract": False}}
    holdings = {"y": {"m1": [{"kind": "fulltext"}]}}
    result = access.summarize_originals(rows, keys, holdings)
    assert result["originals"] == 3
    assert result["exact_core_abstract"] == 2
    assert result["core_abstract_without_held_text"] == 1
    assert result["m1_held_text"] == 1 and result["m5_held_text"] == 0


def test_pair_example_and_field_example_must_be_the_same_raw_item():
    owner = {"doi_pointer": "/55/Reference/3/doi", "bacdive_id": 919}
    other = {"doi_pointer": "/55/Reference/4/doi", "bacdive_id": 919}
    record = {"examples": {"raw_owner_link": owner},
              "same_item_pmids": {"15": {"reference_doi": other}, "16": {"reference_doi": owner},
                                  "17": {"bibliography_doi": other}}}
    assert access.item_examples(record, "15")["same_field_reference_witness"] is False
    assert access.item_examples(record, "16")["same_field_reference_witness"] is True
    assert access.item_examples(record, "17")["same_field_reference_witness"] is False
