"""Preserve typed source-access counts in a catalogue-only census attachment."""

import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize("count", [1, False, 0.0, None])
def test_reader_extent_preserves_zero_article_credit(monkeypatch, count):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    evidence = importlib.import_module("gtdb_catalogue_citation_evidence_20261211")
    extent = {"assessor": dict(abstract_characters_read=0, article_pages_read=0, tables_read=0,
                               image_payloads=0, source_acquisitions=0, independent_genome_analysis=False,
                               pool_recomputed=False, staged_files_delivered_whole=23),
              "preparation": {"metadata_only": True, "publication_or_genome_analysis": False}}
    case = {"actual_reader_extent": extent,
            "source_input_preservation": dict(positive_files=23, all_current_pins_match=True,
                                              input_or_control_mutation=False)}
    assert evidence.verify_reading(case) == extent
    extent["assessor"]["article_pages_read"] = count
    with pytest.raises(ValueError, match="source consumption"):
        evidence.verify_reading(case)
