"""Protect the article-body search and the distinction between dataset and uncategorized keys."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def depth(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("identify_assembly_database_only_citations_20261209")


def test_article_scope_keeps_inline_accessions_and_excludes_back_matter(depth):
    xml = b"""<OAI><metadata><article article-type="review-article"><front><article-meta>
    <article-id pub-id-type="pmcid">PMC7723251</article-id>
    <article-id pub-id-type="pmid">32701423</article-id>
    <article-id pub-id-type="doi">10.1099/ijsem.0.004332</article-id></article-meta></front>
    <body><sec><title>LPSN</title><p>GCF_<italic>123</italic>.10. Embedded XGCF_456.1.</p>
    <table-wrap><table><tr><td>GCA_007.1</td></tr></table></table-wrap></sec></body>
    <back><ref>GCF_777.1</ref></back></article></metadata></OAI>"""
    assert depth.article_body(xml)["literal_assembly_accessions"] == ["GCA_007.1", "GCF_123.10"]
    with pytest.raises(ValueError, match="identity"):
        depth.article_body(xml.replace(b"32701423", b"1"))


def test_retrieval_queue_uses_corrected_record_and_keeps_other_unclassified_keys(depth):
    def record(index, keys):
        return {
            "raw_index": index,
            "typed_mentions": [
                {"normalized_doi": key, "role": role, "resource_type": kind}
                for key, role, kind in keys
            ],
        }

    db_article = (depth.DOI, "reference_doi", "unclassified_by_inventory")
    strain = ("10.60712/si-id10.1", "reference_doi", "straininfo_strain_dataset")
    db_version = ("10.13145/example", "record_doi", "bacdive_record_version")
    rows = [
        {
            "ordinal": i,
            "citation_record_indices": idx,
            "raw_record_indices": [99],
            "assembly": f"GCF_{i}.1",
            "occurrence_id": str(i),
        }
        for i, idx in [(1, [1]), (2, [2]), (3, [])]
    ]
    original = {
        "format": "edgemech-microbedecoder-assembly-record-dois/v2",
        "release_occurrences": rows,
        "bacdive_source_records": [
            record(1, [db_article, strain, db_version]),
            record(2, [db_article, ("10.1/x", "bibliography_doi", "unclassified_by_inventory")]),
        ],
    }
    answer = depth.assess(
        original, {"literal_assembly_accessions": ["GCF_1.10", "GCF_2.1"]}, "full"
    )
    assert [r["ordinal"] for r in answer["source_field_gap_occurrences"]] == [1]
    assert answer["outstanding_acquisition_count"] is None
    prior = {
        "ordinal": 1,
        "occurrence_id": "1",
        "identity": {
            "versioned_assembly": {"assembly": "GCF_1.1"},
            "primary_article": {"doi": "10.1/elsewhere", "pmcid": "PMC1", "locator": "table 1"},
        },
    }
    reused = depth.assess(original, {"literal_assembly_accessions": []}, "full", prior)
    assert reused["source_field_gap_occurrences"] == answer["source_field_gap_occurrences"]
    assert reused["independently_located_primary_examples"][0]["doi"] == "10.1/elsewhere"
    assert reused["outstanding_acquisition_count"] is None
    prior["identity"]["versioned_assembly"]["assembly"] = "GCF_1.10"
    with pytest.raises(ValueError, match="different assembly"):
        depth.assess(original, {"literal_assembly_accessions": []}, "full", prior)
    assert answer["counts"] == {
        "eligible_occurrences_examined": 3,
        "cites_lpsn_article": 2,
        "exact_version_in_article_body": 1,
        "no_unique_citation_record": 1,
    }
    assert answer["production_credit"] == answer["scientific_credit"] == 0
