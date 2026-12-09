"""Reopen one released MetaTraits morphology assertion and its sources (#333, 2026-12-09).

Inputs are the native KG-Microbe root and verified primary article XML. Stdout contains
only the target, morphology, bibliographic and model fields for the single occurrence.
"""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml
from kg_microbe_curation.identity import occurrence_id

from edgemech.occurrence_review import CATEGORIES

ORDINAL = 649340
PREFIX = b"NCBITaxon:1590\tbiolink:has_phenotype\tMETPO:1000666\tRO:0002200\tinfores:metatraits\t"
TAXON = "Lactiplantibacillus plantarum"
PAPER = "10.3389/fmicb.2019.00713"
QUOTE = "rod-shaped and well-separated cells observed for wild type (WT) cells"
MANIFEST_SHA = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
RAW_SHA = "1881360fb0ae1f28bdbd7d307ed0f7815044b0aa8ad0d769e0ee68f64d431ce7"
MODEL_SHA = "2d1649c4b3ee554abaab3a24fd74d23b0a34637ec3e3d4de58afc6c530c59f3f"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def pinned(path, sha):
    data = path.read_bytes()
    check(hashlib.sha256(data).hexdigest() == sha, f"Changed input {path.name}")
    return data


def scan(path, sha, selects):
    digest = hashlib.sha256()
    found = []
    with path.open("rb") as source:
        for ix, row in enumerate(source):
            digest.update(row)
            if selects(ix, row):
                found.append((ix, row))
    check(digest.hexdigest() == sha, f"Changed scanned file {path.name}")
    return found


def graph(kg, release):
    directory = kg / "data/merged/20260929"
    members = release["members"]
    edge = "merged-kg_edges.tsv"
    sha = members[edge]["sha256"]
    selected = scan(directory / edge, sha, lambda i, r: i == 0 or r.startswith(PREFIX))
    check(len(selected) == 2 and selected[1][0] == ORDINAL, "Target release occurrence changed")
    (_, header), (_, row) = selected
    row_sha = hashlib.sha256(row).hexdigest()
    cols = dict(zip(header.decode().rstrip("\r\n").split("\t"),
                    row.decode().rstrip("\r\n").split("\t"), strict=True))
    oid = occurrence_id(manifest_sha256=MANIFEST_SHA, member=edge, member_sha256=sha,
                        row_number=ORDINAL, row_sha256=row_sha)
    ids = (b"NCBITaxon:1590\t", b"METPO:1000666\t", b"METPO:1000681\t")
    node = "merged-kg_nodes.tsv"
    selected_nodes = scan(directory / node, members[node]["sha256"], lambda _, r: r.startswith(ids))
    nodes = {r.split(b"\t", 1)[0].decode(): r.decode().split("\t")[1:4] for _, r in selected_nodes}
    check(len(selected_nodes) == len(nodes) == len(ids), "Expected three unique nomenclature/model nodes")
    [subject] = [r for _, r in selected_nodes if r.startswith(ids[0])]
    check(b"Lactobacillus plantarum" in subject.split(b"\t")[6].split(b"|"),
          "Released taxon synonym does not match the organism in the paper")
    return {"ordinal": ORDINAL, "occurrence_id": oid, "row_sha256": row_sha,
            "edge_member_sha256": sha, "node_member_sha256": members[node]["sha256"],
            "fields": {k: cols[k] for k in ("subject", "predicate", "object", "relation",
                       "primary_knowledge_source", "has_percentage", "publications", "value", "unit")},
            "nodes_category_name_description": nodes}


def metatraits(kg, release):
    folder = kg / "data/transformed/metatraits"
    final = json.loads(pinned(folder / "source_finalization.json",
                              "ab8c2fd8a1e032410b9c741c1b9ba4a63569cabf6d250935cc1de567306809a0"))
    fp = json.loads(pinned(folder / "source_fingerprint.json",
                           "4dac062965e49efd870953f2073c6ca3c3c7e8a60e7eff944a822dba51a0eb19"))
    marker = release["provenance"]["configured_source_markers"]["metatraits"]
    for component in marker.split():
        name, short_hash = component.split("=")
        full_hash = fp["schema"]["digest"] if name == "schema" else fp[name]
        check(full_hash.startswith(short_hash), f"Source marker mismatch for {name}")
    sha = final["members"]["edges.tsv"]["sha256"]
    [(_, header), (index, row)] = scan(folder / "edges.tsv", sha,
                                       lambda i, line: i == 0 or line.startswith(PREFIX))
    cols = header.decode().rstrip("\r\n").split("\t")
    name = "ncbi_species_summary.jsonl.gz"
    key = ('"tax_name": "' + TAXON + '"').encode()
    [(raw_index, record)] = scan(kg / "data/raw" / name, RAW_SHA, lambda _, line: key in line)
    record = json.loads(record)
    check(record["tax_name"] == TAXON, "Wrong raw taxon")
    [shape] = [s for s in record["summaries"] if s["name"] == "cell shape"]
    return {"release_source_marker": marker, "producer_edge_member_sha256": sha,
            "producer_data_row": index, "producer_percentage": row.decode().split("\t")[cols.index("has_percentage")],
            "raw_sha256": RAW_SHA, "raw_jsonl_line_one_based": raw_index + 1,
            "raw_cell_shape": {field: shape[field] for field in (
                "name", "num_observations", "unique_databases", "majority_label", "percentages")},
            "raw_name_recorded_in_finalizer": name in json.dumps(final)}


def model(kg, release, nodes):
    model_hash = hashlib.sha256()
    for file in ("biolink-model.yaml", "attributes.yaml", "predicate_mapping.yaml"):
        rel = f"data/raw/{file}"
        data = (kg / rel).read_bytes()
        model_hash.update(rel.encode() + b"\0" + hashlib.sha256(data).digest() + b"\0")
        if file == "biolink-model.yaml":
            biolink = yaml.safe_load(data)
    check(model_hash.hexdigest() == MODEL_SHA == release["provenance"]["repository_schema"]["digest"],
          "Biolink model fingerprint mismatch")
    metpo_sha = "fbef7ad9b436b28c59d142876eac3d98ffcf1777edab33a67e35fabd841d391a"
    [metpo] = json.loads(pinned(kg / "data/raw/metpo.json", metpo_sha))["graphs"]
    for term in ["1000666", "1000681"]:
        [m] = [n for n in metpo["nodes"] if n["id"] == f"https://w3id.org/metpo/{term}"]
        check(nodes["METPO:" + term][1:] == [m["lbl"], m["meta"]["definition"]["val"]],
              "Released node label/definition differs from METPO")
    pred = biolink["slots"]["has phenotype"]
    return {"biolink_version": biolink["version"], "schema_sha256": MODEL_SHA,
            "predicate_domain": pred["domain"], "predicate_range": pred["range"],
            "category_parents": {n: biolink["classes"][n].get("is_a") for n in
                                 ("organism taxon", "phenotypic quality", "ontology class", "phenotypic feature")},
            "metpo_version": metpo["meta"]["version"], "metpo_sha256": metpo_sha}


def paper(path):
    sha = "f2962d85c2df78047c527416402568c14c31a37b71a43e55119340899cad5e22"
    article = ET.fromstring(pinned(path, sha))
    check(article.findtext(".//article-meta/article-id[@pub-id-type='doi']") == PAPER, "Wrong primary article")
    matches = []
    for sec_index, sec in enumerate(article.findall(".//body//sec"), 1):
        for offset, para in enumerate(sec.findall("p"), 1):
            if QUOTE in "".join(para.itertext()):
                matches.append({"body_section_in_document_order": sec_index,
                                "direct_paragraph": offset, "snippet": QUOTE})
    check(len(matches) == 1, "Expected unique wild-type morphology observation")
    return {"doi": PAPER, "xml_sha256": sha, **matches[0]}


def check_assessment_scope(packet, evidence):
    """Guard this percentage-qualified occurrence against scope inflation (#338)."""
    axes = packet["preparation_assessments"]
    scopes = packet["verified_scope"]
    source = evidence["metatraits"]
    check(source["producer_percentage"] == evidence["release"]["fields"]["has_percentage"] == "0.0"
          and scopes["producer_to_release"] == "identical_target_identifiers_and_percentage_literal",
          "Finalized producer to release comparison differs")
    check(not source["raw_name_recorded_in_finalizer"] and scopes["exact_generating_raw_summary"] == "unbound",
          "Inspect any newly available generating input before changing the assessment")
    check(axes["source_fidelity"]["category"] == "NOT_ASSESSABLE",
          "Unbound generating input cannot resolve release-scoped source fidelity")
    check(evidence["paper"]["snippet"] == QUOTE and scopes["paper_measures_released_percentage"] is False
          and axes["literature"]["category"] == "PARTIAL",
          "The observed morphology provides partial paper evidence for the qualified claim")
    check(axes["claim"]["category"] == "INSUFFICIENT_EVIDENCE",
          "Partial paper and unbound generating input cannot resolve the released percentage")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kg_root", type=Path)
    parser.add_argument("article_xml", type=Path)
    args = parser.parse_args()
    manifest = json.loads(pinned(args.kg_root / "data/merged/20260929/manifest.json", MANIFEST_SHA))
    edge = graph(args.kg_root, manifest)
    evidence = {"release": edge, "release_manifest_sha256": MANIFEST_SHA,
                "metatraits": metatraits(args.kg_root, manifest),
                "model": model(args.kg_root, manifest, edge["nodes_category_name_description"]),
                "paper": paper(args.article_xml), "scientific_review_credit": 0}
    encoded = json.dumps(evidence, sort_keys=True, indent=2) + "\n"
    packet_path = Path(__file__).resolve().parents[2] / "docs/reviews/metatraits-plantarum-cell-shape-20261209.yaml"
    packet = yaml.safe_load(packet_path.read_bytes())
    check(hashlib.sha256(encoded.encode()).hexdigest() == packet["replay"]["evidence_json_sha256"],
          "Reopened evidence differs from the preparation packet")
    check(packet["occurrence"]["occurrence_id"] == edge["occurrence_id"] and
          packet["occurrence"]["row_sha256_including_lf"] == edge["row_sha256"],
          "Packet release occurrence differs")
    axes = packet["preparation_assessments"]
    check(axes.keys() == CATEGORIES.keys() and
          all(axes[axis]["category"] in categories and axes[axis]["scope"]
              for axis, categories in CATEGORIES.items()), "Unexpected preparation axes")
    check(all(packet[key] == 0 for key in ("scientific_review_credit", "calibration_credit",
                                           "production_credit")), "Unexpected scientific credit")
    check_assessment_scope(packet, evidence)
    print(encoded, end="")
