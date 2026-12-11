import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compiled_row_citation_evidence_20261211 import (  # noqa: E402
    NEUTRAL,
    contextual_parents,
    delivery,
    work_access,
)


def source_files():
    blobs = [x.encode() for x in NEUTRAL]
    access = {"source_groups": len(blobs), "text_originals_delivered_whole": len(blobs),
              "group_sha256": [hashlib.sha256(x).hexdigest() for x in blobs],
              "group_bytes": list(map(len, blobs)), "source_bytes": sum(map(len, blobs)),
              "exact_group_bytes_compared": True}
    for k in ("publication_body_read", "abstract_text_read", "assembly_analysis",
              "original_truncation_observed", "rendered_page_read"):
        access[k] = False
    return {"actual_source_delivery": access}, blobs


def test_raw_metadata_delivery():
    case, blobs = source_files()
    delivery(case, blobs)


@pytest.mark.parametrize("field,value", [("source_groups", 7.0), ("abstract_text_read", 0),
                                         ("source_bytes", 0), ("rendered_page_read", True)])
def test_delivery_or_reading_discrepancy_rejected(field, value):
    case, blobs = source_files()
    case["actual_source_delivery"][field] = value
    with pytest.raises(ValueError):
        delivery(case, blobs)


def parents(ref, pointer):
    return contextual_parents(
        {"record_index": 7, "field": "/7/category/key", "entries": [{"reference": ref, "reference_locator": pointer}]},
        b'"key":[{"@ref":10}]',
        b'{"@id":10,"doi/url":"https://jcm.brc.riken.jp/en/","authors":"Curators"},',
    )


def test_contextual_parent():
    assert parents(10, "/7/Reference/3")[0]["reference"] == 10


@pytest.mark.parametrize("ref,pointer", [(10.0, "/7/Reference/3"), (20, "/7/Reference/3"),
                                         (10, "/8/Reference/3"), (10, "/7/External links/literature/3")])
def test_contextual_pointer_scope(ref, pointer):
    with pytest.raises(ValueError):
        parents(ref, pointer)


@pytest.mark.parametrize("host,page", [("pmc.ncbi.nlm.nih.gov", "5"), ("elsewhere.invalid", "4"),
                                       ("pmc.ncbi.nlm.nih.gov.invalid", "4")])
def test_operator_work_must_match_provider_and_page(host, page):
    note, sources = operator_fixture(host, page)
    with pytest.raises(ValueError):
        work_access(note, sources)


def operator_fixture(host, page):
    note = (f"Printed page 4, Table 3 [paper](https://{host}/articles/PMC1234567/pdf/#page={page}) "
            "[summary](https://genomes.atcc.org/genomes/a0b0c0)")
    sources = [{"source": "ATCC assembly summary for test"},
               {"source": "Example, printed page4 Table3 Example comparison column",
                "targeted_extent": "Example column heading"}]
    return note, sources


def test_independent_reading_is_extracted_from_operator_sources():
    note, sources = operator_fixture("pmc.ncbi.nlm.nih.gov", "4")
    assert work_access(note, sources) == {"ATCC:a0b0c0": "assembly summary",
                                         "PMC1234567": "printed page 4, Table 3, selected Example comparison column"}
