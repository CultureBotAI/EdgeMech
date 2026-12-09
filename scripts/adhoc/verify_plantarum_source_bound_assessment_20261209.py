"""Reopen the source-bound plantarum assessment for EdgeMech #333, 2026-12-09.

Inputs are the frozen build proof, prior case readback, rank/identity readback, raw
MetaTraits species file and publication XML. Output is one private JSON readback.
"""

import argparse
import hashlib
import json
import os
import stat
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from trace_plantarum_cell_shape_20261209 import (
    MANIFEST_SHA,
    ORDINAL,
    PAPER,
    QUOTE,
    RAW_SHA,
    TAXON,
    check,
    paper,
    pinned,
)

REVIEWS = Path(__file__).resolve().parents[2] / "docs/reviews"
PRIOR = REVIEWS / "metatraits-plantarum-cell-shape-20261209.yaml"
SUCCESSOR = REVIEWS / "metatraits-plantarum-cell-shape-source-bound-20261209.yaml"
PRIOR_SHA = "9e78ac1c914b5da22f74fd445b1b35b110733a63a77130b06dfc87257a3b1495"
CASE_SHA = "f9d8cdff6aaa9a15bbdd45a732b171e8c93056e080c3abacd0d0cd0e35893cbd"
LOCATOR_SHA = "45adbba2fa871d330e712ae34da7d2dfef9c81a0d4be76ed41813863d18345f0"
BUILD_SHA = "4e94d6225b688833acd908df301bbd97dbc999f4abe6a6ade307d0534308c789"

JUDGMENTS = {
    "claim": "CONTRADICTED_AS_STATED",
    "literature": "PARTIAL",
    "relation": "INCORRECT",
    "subject_node": "CORRECT",
    "object_node": "INCORRECT",
    "source_fidelity": "CONTRADICTED",
}


def shape_at(path, locator):
    """Hash the entire native file and read the original line without reserializing it."""
    digest = hashlib.sha256()
    selected = None
    with path.open("rb") as stream:
        for line_number, line in enumerate(stream, 1):
            digest.update(line)
            if line_number == locator["line"]:
                check(hashlib.sha256(line).hexdigest() == locator["sha256"], "Source line changed")
                selected = json.loads(line)
    check(digest.hexdigest() == RAW_SHA and selected is not None, "Wrong species input")
    check(selected["tax_name"] == TAXON, "Wrong source species")
    summary = selected["summaries"][locator["shape_index"]]
    check(summary["name"] == "cell shape", "Wrong source field")
    return summary


def verify_article_metadata(article, evidence, previous, passage):
    """Check the actual citing paragraph, its figure target and the article-level license."""
    section = passage["body_section_in_document_order"]
    offset = passage["direct_paragraph"]
    paragraph = article.findall(".//body//sec")[section - 1].findall("p")[offset - 1]
    links = [
        ref for ref in paragraph.findall(".//xref[@ref-type='fig']") if ref.text == "Figure 2A"
    ]
    check(len(links) == 1 and QUOTE in "".join(paragraph.itertext()), "Wrong figure paragraph")
    figure = links[0].get("rid")
    check(len(article.findall(f".//fig[@id='{figure}']")) == 1, "Missing article figure")
    expected = {
        "body_section_in_document_order": section,
        "direct_paragraph": offset,
        "figure_id": figure,
        "panel": links[0].text,
    }
    check(evidence["locator"] == expected, "Published figure or paragraph locator differs")
    license_node = article.find(".//article-meta/permissions/license")
    check(license_node is not None, "Missing article license")
    url = license_node.get("{http://www.w3.org/1999/xlink}href")
    check(
        url == "http://creativecommons.org/licenses/by/4.0/" and previous["license"] == "CC BY 4.0",
        "Article license differs from predecessor",
    )
    provenance = {
        "route": "independently_retrieved_primary_article",
        "publisher_xml": previous["source"],
        "license": previous["license"],
        "license_url": url,
    }
    check(evidence["paper_provenance"] == provenance, "Publication attribution or license differs")


def save_readback(path, payload):
    """Read back the same private regular file, including on an identical retry."""
    save_once(path, payload)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        original = os.fstat(stream.fileno())
        check(
            stat.S_ISREG(original.st_mode) and stat.S_IMODE(original.st_mode) == 0o600,
            "Private readback must be a regular file with mode 0600",
        )
        check(stream.read() == payload, "Saved readback differs")
        current = path.lstat()
        check(
            os.path.samestat(original, current) and original.st_mode == current.st_mode,
            "Readback file changed during verification",
        )


def validate_packet(packet, prior, case, location, shape, passage):
    original = case["release"]
    evidence = packet["evidence"]
    check(packet["supersedes_packet_sha256"] == PRIOR_SHA, "Wrong predecessor")
    check(
        packet["release_ordinal"] == original["ordinal"] == location["release_ordinal"] == ORDINAL
        and packet["occurrence_id"]
        == original["occurrence_id"]
        == prior["occurrence"]["occurrence_id"]
        and packet["original_row_sha256"]
        == original["row_sha256"]
        == location["release_row_sha256"],
        "Wrong original occurrence",
    )
    source = location["species_summary"]
    check(
        evidence["source_file"] == "ncbi_species_summary.jsonl.gz"
        and evidence["source_file_sha256"] == case["metatraits"]["raw_sha256"] == RAW_SHA
        and evidence["source_line_one_based"] == source["line"]
        and evidence["source_line_sha256"] == source["sha256"]
        and evidence["source_summary_pointer_within_record"]
        == f"/summaries/{source['shape_index']}"
        and evidence["producer_row_one_based"]
        == case["metatraits"]["producer_data_row"]
        == location["producer_edge"]["row"]
        and evidence["producer_row_sha256"] == location["producer_edge"]["sha256"]
        and location["identity_route"] == "species_producer_disambiguated",
        "Source locator differs",
    )
    previous_shape = case["metatraits"]["raw_cell_shape"]
    check(
        {key: shape[key] for key in previous_shape} == previous_shape
        and shape["percentages"] == {"rod-shaped": 98.57, "oval-shaped": 1.43}
        and (shape["num_observations"], shape["unique_databases"]) == (70, 4)
        and case["metatraits"]["producer_percentage"]
        == original["fields"]["has_percentage"]
        == "0.0",
        "Source distribution or released qualifier differs",
    )
    check(
        passage == case["paper"]
        and evidence["paper_doi"] == passage["doi"] == PAPER
        and evidence["snippet"] == passage["snippet"] == QUOTE
        and not original["fields"]["publications"],
        "Paper or citation attribution differs",
    )
    axes = {axis: assessment["category"] for axis, assessment in packet["assessments"].items()}
    check(axes == JUDGMENTS, "Unexpected categorical judgments")
    check(all(a["scope"].strip() for a in packet["assessments"].values()), "Missing judgment scope")
    check(
        all(
            type(packet[k]) is int and packet[k] == 0
            for k in ("scientific_review_credit", "calibration_credit", "production_credit")
        ),
        "Unexpected admission credit",
    )


def run(args):
    build = json.loads(pinned(args.build_proof, BUILD_SHA))
    case = json.loads(pinned(args.prior_case, CASE_SHA))
    association = json.loads(pinned(args.association, LOCATOR_SHA))
    prior = yaml.safe_load(pinned(PRIOR, PRIOR_SHA))
    packet_bytes = SUCCESSOR.read_bytes()
    packet = yaml.safe_load(packet_bytes)
    owner = build["producers"]["metatraits"]
    species = owner["rank_files"]["species"]
    check(
        build["release_manifest_sha256"] == case["release_manifest_sha256"] == MANIFEST_SHA
        and species["sha256"] == RAW_SHA
        and species["extent"] == "logged_species_input"
        and species["name"] == packet["evidence"]["source_file"]
        and packet["evidence"]["build_proof_sha256"] == BUILD_SHA,
        "Historical producer or input differs",
    )
    location = association["single_occurrence_locator"]
    check(
        association["input_sha256"]["retained_rank_files"]["species"] == species["sha256"]
        and association["input_sha256"]["producer_edges"]
        == owner["members"]["edges.tsv"]["sha256"]
        == case["metatraits"]["producer_edge_member_sha256"]
        and build["release_members"]["merged-kg_edges.tsv"]["sha256"]
        == case["release"]["edge_member_sha256"]
        and build["release_members"]["merged-kg_nodes.tsv"]["sha256"]
        == case["release"]["node_member_sha256"],
        "Source proof and occurrence evidence differ",
    )
    shape = shape_at(args.raw, location["species_summary"])
    passage = paper(args.article_xml)
    article = ET.fromstring(pinned(args.article_xml, passage["xml_sha256"]))
    verify_article_metadata(
        article, packet["evidence"], prior["evidence"]["primary_paper"], passage
    )
    validate_packet(packet, prior, case, location, shape, passage)
    result = {
        "format": "edgemech-plantarum-source-bound-readback/v1",
        "assessment_sha256": digest(packet_bytes),
        "build_proof_sha256": BUILD_SHA,
        "prior_case_sha256": CASE_SHA,
        "association_sha256": LOCATOR_SHA,
        "source_shape": shape,
        "paper": passage,
        "assessment": packet,
    }
    payload = encoded(result)
    save_readback(args.out, payload)
    return digest(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("build-proof", "prior-case", "association", "raw", "article-xml", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    print(run(parser.parse_args()))
