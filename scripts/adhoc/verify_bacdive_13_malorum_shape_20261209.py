"""Replay the single #368 deposit-matched morphology draft, 2026-12-09.

Inputs are the 20260929 KG-Microbe checkout, pinned #368 and model receipts, and
the original TU Delft PDF. Output is one private JSON readback without paper text.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

import yaml
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_140893_shape_preparation_20261209 import checked, require, tsv_rows

from edgemech.occurrence_review import CATEGORIES

PACKET = Path(__file__).resolve().parents[2] / "docs/reviews/bacdive-13-3296293-shape-20261209.yaml"
PACKET_SHA = "276d47d790246b17da1076a6c7ffc218626d3e9182f8867558b34dde61b4df9e"


def document_page(pdf, number):
    # Extract from the same authenticated bytes on every page.
    command = ["pdftotext", "-f", str(number), "-l", str(number), "-raw", "-", "-"]
    return subprocess.run(command, input=pdf, capture_output=True, check=True).stdout.decode()


def check_paper(pdf, paper):
    require(len(pdf) == paper["pdf_bytes"], "PDF byte length differs")
    roster = document_page(pdf, 2)
    require(re.search(r"A\. malorum sp\. nov\.\s+LMG 1746T[^\n]*\nA\. orleanensis", roster),
            "Table 1 membership differs")
    key = document_page(pdf, 5)
    require("Table 3." in key and re.search(r"2, A\. malorum sp\. nov\. \(nl1\)", key),
            "Table 3 study count differs")
    body = document_page(pdf, 7)
    heading = "Description of Acetobacter malorum sp. nov."
    require(body.count(heading) == 1, "Species description heading differs")
    shape = re.search(r"Cells are Gram-negative, ([^,\n]+),", body.split(heading)[1])
    require(shape and shape[1] == paper["outline_word_in_paper"], "Morphology passage differs")
    continuation = document_page(pdf, 8)
    require(re.search(r"type strain\s*is LMG 1746T?\s*\(l\s*DSM 14337T?\)", continuation),
            "Species-description type-strain equivalence differs")


def check_receipts(packet, overlay, model):
    r, b, a, p = (packet[k] for k in ("release", "bacdive", "authorities", "paper"))
    [source] = [row for row in overlay["citations"] if row["ordinal"] == r["ordinal"]]
    [mapped] = [row for row in model["rows"] if row["ordinal"] == r["ordinal"]]
    for row in (source, mapped):
        require((row["occurrence_id"], row["row_sha256"]) == (r["occurrence_id"], r["row_sha256"]),
                "Receipt selects another occurrence")
    require(overlay["raw_bacdive_sha256"] == b["raw_json_sha256"]
            and overlay["generating_raw_version_certified"] is b["generating_raw_version_certified"] is False,
            "Retained raw or historical source status differs")
    source_fields = {"bacdive_id": "record_id", "species": "species", "raw_shape": "raw_value",
                     "field_pointer": "field_pointer", "field_reference_pointer": "ref_pointer",
                     "reference_id": "reference_id", "title_pointer": "title_pointer",
                     "collection_pointer": "collection_pointer", "literal_doi_pointer": "literal_doi_pointer",
                     "literal_printed_doi": "literal_printed_doi", "observed_redirect_doi": "observed_unrelated_redirect_doi",
                     "title_matched_doi": "title_and_deposit_matched_doi", "exact_shared_collection_accessions": "deposits"}
    require(all(source[k] == b[v] for k, v in source_fields.items())
            and (source["reference_title"], source["title_matched_doi"], source["title_matched_pmid"]) ==
                (p["title"], p["doi"], p["pmid"])
            and source["producer_rows"] == [{"row_number": b["producer_ordinal"], "sha256": b["producer_row_sha256"]}],
            "Field citation, producer or paper identity differs")
    require(model["release_manifest_sha256"] == overlay["release_manifest_sha256"] == r["manifest_sha256"]
            and all(model[k] == a[k] for k in ("model_version", "schema_sha256", "metpo_sha256"))
            and (mapped["object_curie"], mapped["relation"]) == (r["object"], r["relation"])
            and mapped["relation_exact_mapping"] is True and mapped["upstream_warnings"] == []
            and (mapped["strict_domain"], mapped["strict_range"], mapped["project_outcome"]) ==
                ("fails", "fails", "accepted_under_house_rule"), "Model or formal/project interpretation differs")
    for endpoint in ("subject", "object"):
        item = mapped[endpoint]
        require(item["members"] == [[a[f"{endpoint}_node_ordinal"], a[f"{endpoint}_node_sha256"]]]
                and item["binding"] == "unique" and item["all_categories_described"], "Endpoint binding differs")
    require(all(mapped["object"][k] for k in ("ontology_shape_descendant", "ontology_definition_matches_node",
                                              "ontology_label_matches_node")), "Shape ontology differs")


def check_release(kg, packet):
    r, b, a = (packet[k] for k in ("release", "bacdive", "authorities"))
    directory = kg / "data/merged/20260929"
    manifest = json.loads(checked(directory / "manifest.json", r["manifest_sha256"]))
    member = "merged-kg_edges.tsv"
    oid = occurrence_id(manifest_sha256=r["manifest_sha256"], member=member,
                        member_sha256=manifest["members"][member]["sha256"],
                        row_number=r["ordinal"], row_sha256=r["row_sha256"])
    require(oid == r["occurrence_id"], "Release occurrence identifier differs")
    [edge] = tsv_rows(directory, manifest, member, {r["ordinal"]: r["row_sha256"]})
    keys = ("subject", "predicate", "object", "relation", "primary_knowledge_source", "publications")
    require(all(edge[k] == r[k] for k in keys), "Release assertion differs")
    producer = kg / "data/transformed/bacdive"
    finalized = json.loads(checked(producer / "source_finalization.json", b["producer_finalization_sha256"]))
    [source] = tsv_rows(producer, finalized, "edges.tsv", {b["producer_ordinal"]: b["producer_row_sha256"]})
    require(all(edge[k] == v for k, v in source.items()), "Producer and release assertions differ")
    obj, subject = tsv_rows(directory, manifest, "merged-kg_nodes.tsv",
                            {a[f"{k}_node_ordinal"]: a[f"{k}_node_sha256"] for k in ("subject", "object")})
    require((subject["id"], subject["category"], subject["name"], subject["description"]) ==
            (r["subject"], "biolink:OrganismTaxon", "bacdive_13 strain of NCBITaxon:1307910", "")
            and (obj["id"], obj["name"], obj["category"]) ==
                (r["object"], b["raw_value"], "biolink:OntologyClass|biolink:PhenotypicQuality"), "Endpoint differs")


def verify(args):
    packet = yaml.safe_load(checked(PACKET, PACKET_SHA))
    axes = {k: v["category"] for k, v in packet["assessments"].items()}
    require(axes.keys() == CATEGORIES.keys() and all(v in CATEGORIES[k] for k, v in axes.items()), "Invalid axes")
    paper = packet["paper"]
    check_paper(checked(args.pdf, paper["pdf_sha256"]), paper)
    check_receipts(packet, json.loads(checked(args.overlay, packet["bacdive"]["overlay_sha256"])),
                   json.loads(checked(args.model, packet["authorities"]["model_cohort_sha256"])))
    check_release(args.kg, packet)
    return {"ordinal": packet["release"]["ordinal"], "occurrence_id": packet["release"]["occurrence_id"],
            "packet_sha256": PACKET_SHA, "verified_pdf_sha256": paper["pdf_sha256"],
            "verified_printed_pages": [1552, 1555, 1557, 1558], "assessments": axes,
            "generating_raw_version_certified": packet["bacdive"]["generating_raw_version_certified"],
            **{k: packet[k] for k in ("native_review_saved", "scientific_review_credit", "calibration_credit",
                                      "production_credit")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "pdf", "overlay", "model", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    save_once(args.output, encoded(verify(args)))
