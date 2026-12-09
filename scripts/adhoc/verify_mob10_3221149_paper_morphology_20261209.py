"""Reopen the private MOB10 paper and released shape for ordinal 3221149, 2026-12-09.

Inputs are the #369 receipt, #367 projection, original publisher PDF, DOI and
PMID metadata, frozen release nodes and ontology. Only this nonblind case is
assessed. Exact paper locators are saved privately.
"""
import argparse
import json
import subprocess
from pathlib import Path

from check_bacdive_shape_keywords_20261209 import edge_rows, require
from link_bacdive_cell_shape_citations_20261209 import RELEASE, checked, digest, encoded, save_once
from verify_shape_raw_cross_reference_roster_20261209 import DOI, ORDINAL, PROJECTION

BASELINE = "b33c8c01a96fc1a4cf2be82286c4c0c2a9e347c97d9bd56c44479a4b0dba2625"
PDF = "983b8b1dc6350e7592c1f9be6fbf639e6658a7e4f60dde2a8aacebef8c613804"
METPO = "fbef7ad9b436b28c59d142876eac3d98ffcf1777edab33a67e35fabd841d391a"
SOURCE = "https://www.microbiologyresearch.org/deliver/fulltext/ijsem/58/5/1186.pdf?itemId=/content/journal/ijsem/10.1099/ijs.0.65593-0&mimeType=pdf"


def page_locator(pdf, number, pin, start, end):
    page = subprocess.check_output(["pdftotext", "-f", str(number), "-l", str(number), "-raw", str(pdf), "-"])
    require(digest(page) == pin and 0 <= start < end <= len(page), "Changed private paper projection")
    return {"pdf_page": number, "printed_page": 1185 + number, "poppler_projection": "-raw",
            "utf8_start": start, "utf8_end": end, "page_projection_sha256": pin}, page[start:end].decode()


def verify(kg, root, evidence, output):
    require(output.resolve().is_relative_to(root.resolve()) and root.stat().st_mode & 0o077 == 0,
            "Private evidence root required")
    source = json.loads(checked(root / "raw-only-crossref-pilot-3221149-v2.json", BASELINE))["one_bibliographic_pilot"]
    rows = checked(root / "compiler-shape-primary-full-v2/occurrences.jsonl", PROJECTION)
    row, = (r for line in rows.splitlines() if (r := json.loads(line))["row_number"] == ORDINAL)
    candidate, = row["compilation_row_candidates"]
    identity, = row["raw_identity"]
    deposits = ["ATCC BAA-1392", "DSM 18658", "VKM B-2454"]
    require(source["occurrence_id"] == row["occurrence_id"] and source["target_doi"]["normalized_doi"] == DOI
            and source["target_pubmed_literal"] == 18450711 and row["object"] == "METPO:1000668"
            and identity["species"] == "Singulisphaera acidiphila" and identity["strain_designation"] == "MOB10"
            and candidate["matching_deposits"] == deposits and candidate["same_taxon_name"] and candidate["same_designation"]
            and candidate["fields"]["cell shape"] == "cocci" and candidate["fields"]["article doi"] == DOI
            and row["retained_shape_by_pointer"] == {source["field_pointer"]: "coccus-shaped"}
            and row["computed_original_article_doi"] is None and row["disposition"] == "absent_or_incompatible_literal_cell_shape",
            "Changed scientific target, source terms or historical literal gate")
    release = kg / "data/merged/20260929"
    manifest = json.loads(checked(release / "manifest.json", RELEASE))
    node_sha = manifest["members"]["merged-kg_nodes.tsv"]["sha256"]
    _, node_rows = edge_rows(release / "merged-kg_nodes.tsv", node_sha, {1283})
    node_hash, node = node_rows[1283]
    graph, = json.loads(checked(kg / "data/raw/metpo.json", METPO))["graphs"]
    term, = (n for n in graph["nodes"] if n["id"] == "https://w3id.org/metpo/1000668")
    synonyms = [(s["pred"], s["val"]) for s in term["meta"]["synonyms"]]
    definition = term["meta"]["definition"]["val"]
    require(node[b"id"] == b"METPO:1000668" and node[b"name"].decode() == term["lbl"] == "coccus shaped"
            and node[b"category"] == b"biolink:OntologyClass|biolink:PhenotypicQuality"
            and node[b"description"].decode() == definition and "spherical or nearly spherical" in definition
            and synonyms == [("hasRelatedSynonym", "coccus"), ("hasRelatedSynonym", "coccus-shaped")]
            and node[b"synonym"].decode().split("|") == [v for _, v in synonyms], "Changed release term or synonyms")
    pdf = evidence / "publisher-pdf.response"
    checked(pdf, PDF)
    pmc = evidence / "europepmc.json"
    record, = json.loads(checked(pmc, "b6c1ba2f0ef5f8093d9dc7fdb50e1f0741851fcb78c5483b7ca756e2f34292ee"))["resultList"]["result"]
    require(record["id"] == "18450711" and record["doi"] == DOI and record["pageInfo"] == "1186-1193",
            "Changed publisher pagination or article identity")
    type_loc, type_text = page_locator(pdf, 1, "1fa03c999718b0bfd0744a74bf6a4a4cdd0b2088ff38c250c289517148153004", 2564, 2663)
    morphology, words = page_locator(pdf, 3, "bbc9ea35d9644c5fd7117bfc69e65f6502af8fdbe2e1c606f32159db59ac53f4", 1812, 1881)
    require("MOB10T" in type_text and all(d in type_text for d in deposits) and "MOB10T" in words
            and words.endswith("were spherical"), "Changed selected type or morphology text")
    morphology["short_exact_excerpt"] = words
    report = {"schema": "edgemech.private.single-occurrence-morphology.v1", "ordinal": ORDINAL,
              "occurrence_id": row["occurrence_id"], "release_row_sha256": row["row_sha256"], "release_sha256": RELEASE,
              "bibliographic_pilot_sha256": BASELINE, "compiler_projection_sha256": PROJECTION,
              "retained_field": source["field_pointer"], "retained_literal": "coccus-shaped", "compiled_literal": "cocci",
              "original_literal_disposition": row["disposition"], "original_computed_doi": None, "doi": DOI, "pmid": 18450711,
              "taxon": identity["species"], "type_strain": "MOB10", "matched_type_deposits": deposits,
              "publisher_pdf_url": SOURCE, "publisher_pdf_sha256": PDF, "publisher_pdf_bytes": pdf.stat().st_size,
              "pdf_rights": "unknown", "paper_identity_locator": type_loc, "paper_morphology_locator": morphology,
              "ontology_sha256": METPO, "object_member_sha256": node_sha, "object_ordinal": 1283, "object_row_sha256": node_hash,
              "object": row["object"], "label": term["lbl"], "related_synonyms": synonyms, "definition": definition,
              "lexical_authority": {"url": "https://openstax.org/books/microbiology/pages/3-3-unique-characteristics-of-prokaryotic-cells", "locator": "Figure 3.13 image description",
                                    "singular": "coccus", "plural": "cocci", "form": "spherical"},
              "one_case_semantic_assessment": "MOB10 was observed to have spherical mature cells. The retained and compiled cell-shape terms support the released coccus-shaped concept for this strain.",
              "family_rule_added": False, "native_scientific_review_saved": False,
              "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0}
    data = encoded(report)
    save_once(output, data)
    checked(output, digest(data))
    print(digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "private-root", "evidence", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    verify(args.kg, args.private_root, args.evidence, args.output)
