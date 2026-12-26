"""Keep the single coccus spelling rule and its identity and source boundaries."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from overlay_bacdive_cocci_article_leads_20261209 import (
    HOLD,
    ORDINAL,
    PAPER,
    PDF,
    attach_inspection,
    proposal,
)


def row():
    return {
        "disposition": HOLD, "computed_original_article_doi": None, "object": "METPO:1000668", "row_number": 1,
        "occurrence_id": "o", "row_sha256": "r", "raw_identity": [{}], "raw_cross_references_by_compiler_owner": {},
        "raw_collection_fields": [{"literal": "DSM 12, JCM 13"}], "retained_shape_by_pointer": {"/1/x": "coccus-shaped"},
        "literal_compiler_source_paths": [], "compilation_row_candidates": [{
            "data_row": 10, "fields": {"cell shape": "cocci", "article doi": "10.5555/A",
                                       "culture collection codes": "DSM=12|JCM=13"},
            "matching_deposits": ["DSM 12", "JCM 13"], "same_taxon_name": True, "same_designation": True,
            "conflicting_collection_accessions": [],
        }],
    }


def test_one_exact_pair_only():
    example = row()
    assert proposal(example)["normalized_doi"] == "10.5555/a"
    for source, retained in [("ovoid/coccobacillus", "ovoid-shaped"), ("spirillum/corkscrew", "spiral-shaped"),
                             ("coccus/cocci", "coccus-shaped"), ("cocci", "ovoid-shaped")]:
        example["compilation_row_candidates"][0]["fields"]["cell shape"] = source
        example["retained_shape_by_pointer"] = {"/1/x": retained}
        assert proposal(example) is None


def test_competing_identities_accessions_and_raw_dois_stay_held():
    example = row()
    match, = example["compilation_row_candidates"]
    example["compilation_row_candidates"] = [match, match]
    assert proposal(example) is None
    example["compilation_row_candidates"] = [match]
    match["conflicting_collection_accessions"] = ["JCM"]
    assert proposal(example) is None
    match["conflicting_collection_accessions"] = []
    example["raw_cross_references_by_compiler_owner"] = {"r": [{"state": "unique_target", "targets": [
        {"doi_leads": [{"role": "reference_doi", "normalized_doi": "10.5555/b"}]}]}]}
    assert proposal(example) is None


def test_inspection_marks_only_its_occurrence_and_separates_pdf_from_receipt():
    article = {"occurrence_id": "o", "doi": "10.5555/mob", "publisher_pdf_sha256": PDF}
    lead = {"ordinal": ORDINAL, "occurrence_id": "o", "normalized_doi": article["doi"]}
    attach_inspection(lead, article)
    assert lead["inspected_paper_pdf_sha256"] == PDF
    assert lead["paper_inspection_receipt_sha256"] == PAPER
    assert PDF != PAPER
    lead["ordinal"] += 1
    attach_inspection(lead, article)
    assert lead["inspected_paper_pdf_sha256"] is None
    assert lead["paper_inspection_receipt_sha256"] is None
