"""Exercise per-original source isolation and local text fingerprints, December 2026."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import prego_occurrence_citations_20261211 as lookup  # noqa: E402


def test_occurrence_identity_and_order():
    row = {"ordinal": 17, "occurrence_id": "x", "row_sha256": "y", "source_pmids": ["5", "5"],
           "registered_bacdive_med_pairs": {"5": []}}
    prior = {"5": {"bacdive_med_dois": {}, "selected_m1_fulltext": None}}
    added = {"5": {"status": "TEXT", "format": "europe_pmc_med_core", "source_sha256": "page",
                   "abstract_sha256": "abstract", "pmcid": None, "doi": "10.example/a"}}
    pages = {"page": {"requested": ["5", "8"], "response_file": "batch.json"}}
    case = lookup.one_case(row, row, row, prior, added, pages)
    assert case["release"]["source_pmids"] == ["5", "5"]
    assert [item["native_pmid"] for item in case["citations"]] == ["5"]
    assert "requested" not in case["citations"][0]["sources"][0]
    assert case["citations"][0]["bacdive_med_dois"] == []
    with pytest.raises(ValueError, match="identity"):
        lookup.one_case(row, {**row, "row_sha256": "other"}, row, prior, added, pages)
    with pytest.raises(ValueError, match="Repeated"):
        lookup.ordinal_rows([row, row])


def test_batched_med_matches_only_selected_identity_and_abstract():
    article = {"source": "MED", "id": "5", "pmid": "5", "abstractText": "<p>Article</p> "}
    other = {**article, "id": "6", "pmid": "6", "abstractText": "Peer content"}
    raw = json.dumps({"resultList": {"result": [other, article]}}).encode()
    source = {"format": "med_core", "sha256": lookup.digest(raw),
              "abstract_sha256": lookup.digest(article["abstractText"].encode())}
    case = {"citations": [{"native_pmid": "5", "sources": [source]}]}
    assert lookup.verify_source(raw, case)["matched_native_pmids"] == ["5"]
    with pytest.raises(ValueError, match="outside"):
        lookup.verify_source(raw + b"\n", case)
    source["abstract_sha256"] = lookup.digest(other["abstractText"].encode())
    with pytest.raises(ValueError, match="fingerprint"):
        lookup.verify_source(raw, case)


def test_jats_normalizes_xml_whitespace_and_binds_front_matter():
    raw = ('<article><front><article-meta><article-id pub-id-type="pmid">5</article-id>'
           '<abstract><p>  One <i>two</i>\n three\u00a0four. </p></abstract></article-meta></front>'
           '<back><article-id pub-id-type="pmid">6</article-id></back></article>').encode()
    src = {"format": "jats", "sha256": lookup.digest(raw),
           "abstract_sha256": lookup.digest("One two three\u00a0four.".encode())}
    article = {"native_pmid": "5", "sources": [src]}
    assert lookup.verify_source(raw, {"citations": [article]})["size_bytes"] == len(raw)
    with pytest.raises(ValueError, match="PMID"):
        lookup.verify_source(raw, {"citations": [{**article, "native_pmid": "6"}]})
