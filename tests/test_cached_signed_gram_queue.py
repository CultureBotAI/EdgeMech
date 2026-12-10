import importlib
from pathlib import Path

import pytest


@pytest.fixture
def queue(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("queue_cached_signed_gram_reviews_20261210")


def observation(field, doi, resolution="unique"):
    mention = {"role": "reference_doi", "normalized_doi": doi, "pointer": field + "/doi"}
    item = {"pointer": field + "/item", "doi_mentions": [mention]}
    return {"field_pointer": field, "reference_field": field + "/ref",
            "bindings": [{"resolution": resolution, "raw_id": 4, "items": [item]}]}


def sources(compiler, article=None):
    row = {"ordinal": 1, "occurrence_id": "test", "sign": "positive", "row_sha256": "test-sha",
           "direct_doi_keys": [compiler]}
    trace = {"sign": row["sign"], "original": {"row_sha256": row["row_sha256"]},
             "same_sign_article_lead": article, "dataset_gram_comparison": "matches_compilation_owned_sign",
             "identity_witness": {"dataset_row": 17}, "identity_status": "qualified",
             "compilation_links": [{"reference_item": "/0/Reference/4"}]}
    return row, {1: {"occurrence_id": row["occurrence_id"], "trace": trace}}


def test_cache_does_not_promote_context_or_ambiguous_fields(queue):
    row, traces = sources(queue.COMPILER)
    fields = [observation("field1", queue.COMPILER), observation("field2", "article", "ambiguous")]
    assert queue.paper_routes(row, fields, traces, {queue.COMPILER: ["compilation"], "article": ["body"]}) == {}


def test_direct_and_compilation_routes_preserve_separate_witnesses(queue):
    row, traces = sources(queue.COMPILER, "article")
    row["direct_doi_keys"] = sorted([queue.COMPILER, "article"])
    fields = [observation("field1", queue.COMPILER), observation("field2", "article")]
    papers = queue.paper_routes(row, fields, traces, {"article": ["body"]})
    assert list(papers) == ["article"]
    assert papers["article"]["verified_m5_objects"] == ["body"]
    direct, secondary = papers["article"]["routes"]
    assert [w["field"] for w in direct["owners"]] == ["field2"]
    assert direct["owners"][0]["doi_mention"]["pointer"] == "field2/doi"
    assert secondary["identity_witness"] == {"dataset_row": 17}
    assert secondary["field_to_compilation"] == [{"reference_item": "/0/Reference/4"}]


def test_secondary_lead_requires_matching_sign(queue):
    row, traces = sources(queue.COMPILER, "article")
    traces[1]["trace"]["dataset_gram_comparison"] = "discordant"
    with pytest.raises(ValueError, match="strain or sign"):
        queue.paper_routes(row, [observation("field", queue.COMPILER)], traces, {"article": ["body"]})
