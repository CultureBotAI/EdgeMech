"""Reopen one nonblind six-axis morphology preparation using retained source files, 2026-12-09.

Reads one frozen occurrence and model result, referenced release and raw records, and
local article/accession sources. Writes a private, zero-credit receipt with short locators.
"""

import argparse
import json
from pathlib import Path

import yaml
from check_bacdive_shape_keywords_20261209 import edge_rows, require
from link_bacdive_cell_shape_citations_20261209 import (
    FINALIZER,
    RAW_SHA,
    RELEASE,
    SCOPE,
    checked,
    digest,
    encoded,
    is_eligible,
    iter_records,
    masks,
    save_once,
)
from lxml import html
from verify_bacdive_citation_sidecars_20261208 import raw_accessions

from edgemech.occurrence_review import CATEGORIES

PACKET = (
    Path(__file__).resolve().parents[2] / "docs/reviews/acidobacterium-161-cell-shape-3341761.yaml"
)
PACKET_SHA = "e2324e5eaccad634db85834ded08dff812ba689abfc20b60d4275059752b4d5c"
FIELD = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
MODEL = "67dc410eb11f4d1d3455230e2573cc211195930681b7a1f40c51f3bcd352f74c"
MODEL_READBACK = "470c6570da2ea93ccf829a6b1afa26cf9b9f0421e30d5070f425c163c37da1f3"
LOCATORS = "d2b0f259aed36551c65172ab4d694a9b36657b8faeb404c21471862769e12e25"
SOURCES = {
    "kishimoto-publisher.html": "51839dd8ea602070c6eb72dc01859ba25630c89bce5af8efe6b990a3eaf85f6f",
    "eichorst-pmc-article.html": "5bf74522275ea093cd867030e6cf70169577712ce8d63264565ddfada78f65b7",
    "europepmc-21460138.json": "bb8f3e2a0b4d160f215f0d8c27522b8fb58b47961ef9f5274f5c5ffcb3094987",
    "jcm-7670.html": "9492abb2cdf9f2a1564f9ef0e08b5566c54c670e96a8446b675684ad39ae0041",
    "dsmz-11244.html": "0a9fc2f0d28a4f8f3563ab497b4ec90cb496cf21be2f44bc737c953c7a3f72f9",
}


def text_at(element):
    return " ".join(element.text_content().split())


def sources(root, packet):
    data = {name: checked(root / name, pin) for name, pin in SOURCES.items()}
    loc = json.loads(checked(root / "source-locators.json", LOCATORS))
    sources = packet["evidence"]
    for role, key in [
        ("primary", "independent_primary_source"),
        ("secondary", "secondary_tabulation"),
        ("field_cited", "field_reference"),
    ]:
        require(loc[key]["doi"] == sources[role]["doi"], "Paper role or DOI differs")
    page = html.fromstring(data["kishimoto-publisher.html"])
    body = text_at(page.get_element_by_id("Abs1-content"))
    require(
        "10.1007/bf02106205" in data["kishimoto-publisher.html"].lower().decode()
        and "eight strains" in body
        and "The members of this species" in body
        and sources["primary"]["text"] in body
        and "the type strain (strain 161)" in body
        and "JCM 7670" in body,
        "Primary abstract scope differs",
    )
    article = html.fromstring(data["eichorst-pmc-article.html"])
    table = article.get_element_by_id("t1")
    headers = table.xpath(".//th[.//a[@href='#t1fn1']]")
    require(
        len(headers) == 1
        and "A. capsulatum" in text_at(headers[0])
        and not headers[0].xpath("following-sibling::th"),
        "Wrong comparison column",
    )
    (label,) = table.xpath(".//td[starts-with(normalize-space(.), 'Cell shape')]")
    cell = label.getparent().xpath("./td")[-1]
    require(
        text_at(cell) == sources["secondary"]["text"]
        and table.xpath(".//*[@id='t1fn1']//a[@href='#r33']")
        and "Kishimoto" in text_at(article.get_element_by_id("r33"))
        and "1991" in text_at(article.get_element_by_id("r33"))
        and "10.1128/aem.02140-06" in data["eichorst-pmc-article.html"].decode().lower(),
        "Secondary source or lineage differs",
    )
    (cited,) = json.loads(data["europepmc-21460138.json"])["resultList"]["result"]
    abstract = cited["abstractText"]
    require(
        (cited["pmid"], cited["doi"]) == ("21460138", sources["field_cited"]["doi"])
        and "designated strain TPB6017(T). " + sources["field_cited"]["text"] in abstract,
        "Wrong isolate in field-cited abstract",
    )
    jcm = text_at(html.fromstring(data["jcm-7670.html"]))
    dsm = text_at(html.fromstring(data["dsmz-11244.html"]))
    require(
        all(k in jcm for k in ("JCM 7670", "Kishimoto 161"))
        and all(k in dsm for k in ("DSM 11244", "JCM 7670", "Kishimoto")),
        "Deposit history differs",
    )


def verify(kg, private):
    packet = yaml.safe_load(checked(PACKET, PACKET_SHA))
    axes = {key: a["category"] for key, a in packet["assessments"].items()}
    require(
        axes.keys() == CATEGORIES.keys() and all(cat in CATEGORIES[k] for k, cat in axes.items()),
        "Category outside profile",
    )
    require(
        packet["status"] == "provisional_evidence_preparation"
        and all(
            type(packet[k]) is int and packet[k] == 0
            for k in ("scientific_review_credit", "production_credit", "calibration_credit")
        )
        and packet["blinded_review"] is packet["native_review_saved"] is False,
        "Adjudication status differs",
    )
    ordinal = packet["ordinal"]
    selected = checked(
        private / "bacdive-shape-field-full-v2/occurrences.jsonl", FIELD
    ).splitlines()
    (field,) = [obj for line in selected if (obj := json.loads(line))["row_number"] == ordinal]
    models = private / "shape-model-cohort/final"
    model_source = json.loads(checked(models / "full.json", MODEL))
    model_proof = json.loads(checked(models / "full-readback.json", MODEL_READBACK))
    (model,) = [x for x in model_source["rows"] if x["ordinal"] == ordinal]
    require(
        model_proof["audited_file_sha256"] == MODEL
        and model_proof["eligibility_inventory_sha256"] == FIELD
        and field["occurrence_id"] == model["occurrence_id"] == packet["occurrence_id"]
        and field["row_sha256"] == model["row_sha256"],
        "Cohort identities differ",
    )
    manifest = json.loads(checked(kg / "data/merged/20260929/manifest.json", RELEASE))
    final = json.loads(checked(kg / "data/transformed/bacdive/source_finalization.json", FINALIZER))
    edge_sha = manifest["members"]["merged-kg_edges.tsv"]["sha256"]
    require(
        is_eligible(masks(private / "selected-review-scope-v1", edge_sha), ordinal),
        "Excluded occurrence",
    )
    _, rel = edge_rows(kg / "data/merged/20260929/merged-kg_edges.tsv", edge_sha, {ordinal})
    original_hash, edge = rel[ordinal]
    require(
        original_hash == field["row_sha256"]
        and [
            edge[k].decode()
            for k in (
                b"subject",
                b"predicate",
                b"object",
                b"relation",
                b"primary_knowledge_source",
                b"publications",
            )
        ]
        == [
            packet["subject"],
            "biolink:has_phenotype",
            packet["object"],
            "RO:0002200",
            "infores:bacdive",
            "https://bacdive.dsmz.de/strain/131",
        ],
        "Wrong release assertion",
    )
    schema, producer = edge_rows(
        kg / "data/transformed/bacdive/edges.tsv", final["members"]["edges.tsv"]["sha256"], {652794}
    )
    psha, p = producer[652794]
    require(
        len(schema) == 13
        and p == {k: edge[k] for k in schema}
        and field["producer_rows"] == [dict(row_number=652794, sha256=psha)],
        "Producer identity differs",
    )
    _, nodes = edge_rows(
        kg / "data/merged/20260929/merged-kg_nodes.tsv",
        manifest["members"]["merged-kg_nodes.tsv"]["sha256"],
        {1296, 207791},
    )
    for role, n in [("subject", 207791), ("object", 1296)]:
        sha, node = nodes[n]
        detail = model[role]
        require(
            detail["members"] == [[n, sha]]
            and detail["binding"] == "unique"
            and node[b"id"].decode() == packet[role]
            and node[b"category"].decode().split("|") == detail["categories"]
            and detail["all_categories_defined"]
            and detail["all_categories_described"],
            "Released node or category differs",
        )
    require(
        nodes[207791][1][b"name"] == b"bacdive_131 as 161 of NCBITaxon:240015"
        and not nodes[207791][1][b"description"]
        and nodes[1296][1][b"name"] == b"rod shaped"
        and model["object"]["ontology_definition_matches_node"]
        and model["object"]["ontology_shape_descendant"]
        and model["object"]["ontology_label_matches_node"]
        and model["strict_domain"] == model["strict_range"] == "fails"
        and model["relation_exact_mapping"]
        and model["project_outcome"] == "accepted_under_house_rule"
        and model_source["model_version"] == "4.4.2",
        "Node definition or relation policy differs",
    )
    (raw,) = [
        source for i, source in iter_records(kg / "data/raw/bacdive_strains.json") if i == 178
    ]
    cell = raw["Morphology"]["cell morphology"]
    entry = raw["Reference"][3]
    (obs,) = field["matching_field_observations"]
    (link,) = obs["reference_links"]
    (ref,) = link["entries"]
    (token,) = ref["doi_occurrences"]
    deposits = {s.strip() for _, v, _ in raw_accessions(raw, 178) for s in v.split(",")}
    numeric = raw["General"]["NCBI tax id"]
    require(
        raw["General"]["BacDive-ID"] == 131
        and raw["Name and taxonomic classification"]["species"] == "Acidobacterium capsulatum"
        and any(v["NCBI tax id"] == 240015 and v["Matching level"] == "strain" for v in numeric)
        and {"JCM 7670", "DSM 11244"} <= deposits
        and field["raw_record_indices"] == [178]
        and obs["field_pointer"] == "/178/Morphology/cell morphology/cell shape"
        and cell["cell shape"] == obs["raw_shape"] == "rod-shaped"
        and link["resolution"] == "unique"
        and cell["@ref"] == entry["@id"] == link["raw_reference_id"] == 22887
        and token["role"] == "reference_doi"
        and token["pointer"] == "/178/Reference/3/doi~1url"
        and token["raw_token"] == entry["doi/url"] == packet["evidence"]["field_cited"]["doi"],
        "Raw field, identity, or own reference mismatch",
    )
    sources(private / "acidobacterium-3341761-primary", packet)
    return dict(
        packet=packet,
        authored_packet_sha256=PACKET_SHA,
        release_manifest_sha256=RELEASE,
        scope_sha256=SCOPE,
        edge_member_sha256=edge_sha,
        release_row_sha256=original_hash,
        producer_finalization_sha256=FINALIZER,
        producer_row=652794,
        producer_row_sha256=psha,
        raw_sha256=RAW_SHA,
        field_observation=obs,
        model_check=model,
        independent_field_inventory_sha256=FIELD,
        model_audit_sha256=MODEL,
        model_readback_sha256=MODEL_READBACK,
        literature_locator_sha256=LOCATORS,
        paper_and_deposit_hashes=SOURCES,
        historical_generating_raw_certified=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("kg", "private", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    data = encoded(verify(args.kg, args.private))
    save_once(args.output, data)
    checked(args.output, digest(data))
    print(digest(data))
