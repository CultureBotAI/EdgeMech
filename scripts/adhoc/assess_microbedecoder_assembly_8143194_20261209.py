"""Reopen a December 9, 2026 nonblind taxon/assembly model assessment.

EdgeMech #224, successor to the distinct September source-retention receipt.
Reads one frozen row, its nodes and one primary paper's accession metadata.
Writes one private assessment, giving no current formal review credit.
"""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml
from trace_bacdive_corrected_enzyme_substrates_20261209 import (
    MANIFEST,
    Pinned,
    digest,
    one,
    require,
    save,
)

HISTORY_RECEIPTS = {
    "5aa2b18e65eb4c16a36a5ce58db1bb9e68d168620346db458f1c0226d7f19abb",
    "94e34c58c5f66864a9673cac9fb6b784baf78d139503f5035b90c0b46adf250b",
}
PAPER = "9fd5b3c34f040101e6323dcf557eb0c838141687ccb8924b279560e931cb9151"
REPORT = "a77310952344de9681932b657cce878205ba3941d599d8382057393f82c64b3e"
DATASETS = "f479cd2d08e73ea5aba5f93efb8ac7644dd2e12dd6af2c3e8e33a34e875fae42"
BIB = "82e0464256d9820f897bace7a0702c72bdac15a7065b300a26ed496bbc6b20cf"
MODEL = "b6a1320772a92d69e84b8c700cd6386dffe45ed635c8197d61e22b6a6fa3b35e"
OCT_ROW = "6f2ba73eae2b999aab6f49633e3eba19c51ca1f05322a46b7c706e64cd2f196a"
OCT_ARCHIVE = "3d529dd0024843f9278ecfbfc8703413061ef9c4c7474805ecec03aa8cfdfd4c"
OCT_EDGES = "89bc884207cae330185179a071707680887f67782128442fb38bbf3e1d902147"
OID = (
    "urn:kg-microbe:occurrence:v1:5b1af239449d22c4063d66eb2adf4f62231ce2e15c7f46bbfaf76d49c9b7e805"
)
TAXON = "lpsn:12054"
ASSEMBLY = "ncbi.assembly:GCF_027571405.1"
COMPONENTS = ["CP092968", "CP092969", "CP092970"]


def text(node):
    return "".join(node.itertext()).strip()


def primary_evidence(data):
    root = ET.fromstring(data)
    meta = one(root.iterfind(".//{*}article-meta"))
    ids = {a.get("pub-id-type"): text(a) for a in meta.findall("{*}article-id")}
    require(
        (ids["doi"], ids["pmid"], ids["pmcid"])
        == ("10.1128/mra.00076-23", "36951565", "PMC10112054"),
        "primary article identity",
    )
    title = text(meta.find("{*}title-group/{*}article-title"))
    require("Methylocystis parvus OBBP" in title, "paper strain")
    require(
        "A complete genome is presented for Methylocystis parvus OBBP"
        in text(meta.find("{*}abstract")),
        "abstract attribution",
    )
    section = one(
        s
        for s in root.iterfind(".//{*}sec")
        if s.find("{*}title") is not None
        and text(s.find("{*}title")).lower().rstrip(".") == "data availability"
    )
    excerpt = "GenBank as CP092968 (chromosome), CP092969 (pMpar-1), and CP092970 (pMpar-2)."
    require(
        excerpt in text(section)
        and re.findall(r"\bCP\d+(?:\.\d+)?\b", text(section)) == COMPONENTS
        and "first version" in text(section),
        "three unversioned accessions and scope",
    )
    require(
        any(
            text(x) == "https://creativecommons.org/licenses/by/4.0/"
            for x in meta.iterfind(".//{*}license_ref")
        ),
        "article license",
    )
    return {
        "doi": ids["doi"],
        "pmcid": ids["pmcid"],
        "pmid": ids["pmid"],
        "title": title,
        "source": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10112054/",
        "locator": "Abstract and Data availability, first two sentences",
        "quotation": excerpt,
        "extent": "Complete genome of OBBP, including the chromosome and two plasmids. The article lists unversioned GenBank accessions and explicitly identifies the first version.",
        "license": "CC BY 4.0",
    }


def assembly_evidence(report, dataset):
    lines = report.splitlines()
    accession = {
        "GenBank assembly accession": "GCA_027571405.1",
        "RefSeq assembly accession": "GCF_027571405.1",
        "Assembly name": "ASM2757140v1",
        "Infraspecific name": "strain=OBBP",
    }
    for key, value in accession.items():
        require(
            [x.split(":", 1)[-1].strip() for x in lines if x.startswith("# " + key + ":")]
            == [value],
            key,
        )
    pairs = [
        (r[4], r[6])
        for r in [s.split("\t") for s in lines if s and not s.startswith("#")]
        if r[5] == "="
    ]
    require(
        len([x for x in lines if x and not x.startswith("#")]) == len(COMPONENTS)
        and pairs == [(c + ".1", "NZ_" + c + ".1") for c in COMPONENTS],
        "all three versioned RefSeq/GenBank component pairs",
    )
    r = one(dataset["reports"])
    require(
        r["accession"] == accession["RefSeq assembly accession"]
        and r["assembly_info"]["paired_assembly"]["accession"]
        == accession["GenBank assembly accession"]
        and r["organism"]["infraspecific_names"]["strain"] == "OBBP"
        and r["organism"]["tax_id"] == 1134912
        and r["assembly_info"]["assembly_level"] == "Complete Genome",
        "assembly dataset identity",
    )
    return {
        "assembly": r["accession"],
        "paired_genbank": r["assembly_info"]["paired_assembly"]["accession"],
        "strain": "OBBP",
        "taxon_id": 1134912,
        "assembly_level": "Complete Genome",
        "components": [{"genbank": a, "refseq": b} for a, b in pairs],
        "report_locator": "NCBI assembly report header and lines 32–34",
    }


def packet(graph, model_path, sources, bibliography, october, history_path=None):
    pins = {}

    def asset(role, path, sha):
        pins[role] = sha
        return Pinned(path, sha)

    history_bytes = (history_path or sources / "history.json").read_bytes()
    pins["historical_receipt"] = digest(history_bytes)
    require(pins["historical_receipt"] in HISTORY_RECEIPTS, "unrecognized historical receipt")
    h = json.loads(history_bytes)
    require(
        h["original"]["occurrence_id"] == OID
        and h["original"]["assertion"] == [TAXON, "biolink:close_match", ASSEMBLY]
        and h["original"]["eligible"],
        "September occurrence",
    )
    m = json.loads(asset("release_manifest", graph / "manifest.json", MANIFEST).read_bytes())
    edge = asset(
        "release_edge_member",
        graph / "merged-kg_edges.tsv",
        m["members"]["merged-kg_edges.tsv"]["sha256"],
    )
    [(row, row_sha)] = edge.rows_at(h["original"]["ordinal"])
    require(
        row_sha == h["original"]["sha256"]
        and row["source_record"] == h["original"]["source_record"]
        and not row["publications"]
        and row["relation"] == "skos:closeMatch",
        "full release row",
    )
    nodes = asset(
        "release_node_member",
        graph / "merged-kg_nodes.tsv",
        m["members"]["merged-kg_nodes.tsv"]["sha256"],
    )
    (subject, subsha), (obj, objsha) = nodes.rows_at(293903, 2562655)
    require(
        (subject["id"], subject["category"], subject["name"])
        == (TAXON, "biolink:OrganismTaxon", "Methylocystis parva")
        and subject["description"]
        and (obj["id"], obj["category"], obj["description"], obj["same_as"])
        == (
            ASSEMBLY,
            "biolink:Genome",
            "RefSeq assembly GCF_027571405.1",
            "ncbi.assembly:GCA_027571405.1",
        ),
        "released node identities and categories",
    )
    model = yaml.safe_load(asset("biolink_v4_4_2", model_path, MODEL).read_bytes())
    slots = model["slots"]
    close = slots["close match"]
    require(
        close["is_a"] == "related to at concept level"
        and close["symmetric"] is True
        and "skos:closeMatch" in close["exact_mappings"]
        and "semantically similar" in close["description"],
        "Biolink close match",
    )
    c = model["classes"]
    require(
        "classification of a set of organisms" in c["organism taxon"]["description"]
        and c["genome"]["is_a"] == "biological entity"
        and "dcid:GenomeAssemblyUnit" in c["genome"]["close_mappings"]
        and "thing with taxon" in c["biological entity"]["mixins"]
        and slots["in taxon"]["domain"] == "thing with taxon"
        and slots["in taxon"]["range"] == "organism taxon"
        and "RO:0002162" in slots["in taxon"]["exact_mappings"],
        "Biolink endpoints and later predicate",
    )
    primary = primary_evidence(
        asset("primary_article_pmc_xml", sources / "primary-pmc-oai.xml", PAPER).read_bytes()
    )
    assembly = assembly_evidence(
        asset("ncbi_assembly_report", sources / "ncbi-assembly-report.txt", REPORT).read_text(),
        json.loads(
            asset(
                "ncbi_dataset_report", sources / "ncbi-dataset-report.json", DATASETS
            ).read_bytes()
        ),
    )
    b = json.loads(asset("bacdive_record_citation_route", bibliography, BIB).read_bytes())
    require(
        b["release"]["occurrence_id"] == OID
        and b["identity"]["assembly_strain"] == "OBBP"
        and b["identity"]["exact_assembly_in_raw_sequence_information"] == []
        and len(b["identity"]["exact_shared_deposits"]) == 5,
        "BacDive boundaries",
    )
    refs = [
        {k: r[k] for k in ("role", "normalized_doi", "pointer", "reference_title")}
        for r in b["doi_mentions"]
    ]
    require(
        [(r["role"], r["normalized_doi"]) for r in refs]
        == [
            ("record_doi", "10.13145/bacdive168903.20240510.9"),
            ("reference_doi", "10.1099/ijsem.0.004332"),
        ],
        "typed record citations",
    )
    line = asset("october_endpoint_scan_extract", october, OCT_ROW).read_text().rstrip("\r\n")
    physical, cells = line.split(":", 1)
    fields = cells.split("\t")
    scan = json.loads(
        asset(
            "october_scan_receipt",
            sources / "m5-oct18-scan.json",
            "4ec47b2618024a567b27dd3ee7f266c96869eab473ab535c849d94515ee4b6d4",
        ).read_bytes()
    )
    require(
        int(physical) == scan["october_physical_line"] == 16765868
        and scan["october_data_ordinal"] == int(physical) - 1
        and fields[:5]
        == scan["october_assertion"]
        == [ASSEMBLY, "biolink:in_taxon", TAXON, "RO:0002162", "infores:microbedecoder"]
        and fields.count(row["source_record"]) == 1
        and scan["frozen_september_ordinal"] == 8143194
        and scan["annotated_line_sha256"] == OCT_ROW
        and scan["archive_sha256"] == OCT_ARCHIVE
        and scan["member_sha256"] == OCT_EDGES
        and scan["october_rows_matching_pair"] == 1
        and scan["october_rows_matching_old_direction"] == 0
        and scan["release_publication_verified"] is False
        and scan["admitted_production_credit"] == 0,
        "October endpoint correction",
    )
    return {
        "format": "edgemech-nonblind-assembly-case/v1",
        "ordinal": 8143194,
        "occurrence_id": OID,
        "eligible": True,
        "frame": "Later re-review of a known individually retained historical case. Separate from unreviewed-first dispatch.",
        "historical_status": "Previously verified historical increment of one; current review adds zero historical members.",
        "released_assertion": h["original"]["assertion"],
        "claim_reading": "The two identified concepts qualify for a symmetric semantic near-match in the September graph.",
        "nodes": {
            "subject": {
                "ordinal": 293903,
                "row_sha256": subsha,
                "label": subject["name"],
                "category": subject["category"],
                "description": subject["description"],
            },
            "object": {
                "ordinal": 2562655,
                "row_sha256": objsha,
                "label": obj["name"],
                "category": obj["category"],
                "description": obj["description"],
                "same_as": obj["same_as"],
            },
        },
        "identity": {
            "species_authority": "https://lpsn.dsmz.de/species/methylocystis-parva",
            "lpsn_species": subject["name"],
            "type_strain": "OBBP",
            "primary_article": primary,
            "versioned_assembly": assembly,
            "contextual_bacdive_sources": refs,
            "raw_gt_db_species_literal": h["identity"]["raw_microbedecoder"]["GTDB_Species"],
            "frozen_gtdb_taxonomy": h["identity"]["gtdb_metadata"]["gtdb_taxonomy"],
        },
        "model": {
            "version": model["version"],
            "source": "https://raw.githubusercontent.com/biolink/biolink-model/v4.4.2/biolink-model.yaml",
            "definition_owner": "slots.close match",
            "predicate": "biolink:close_match",
            "symmetric": True,
            "ontology_mapping": "skos:closeMatch",
        },
        "assessments": {
            "claim": {
                "category": "CONTRADICTED_AS_STATED",
                "scope": "The species concept and a complete genome assembly from its type strain have distinct referents. On the stated Biolink semantic-mapping reading, the asserted near-equivalence is false. The strain origin of the assembly is supported.",
            },
            "literature": {
                "category": "PARTIAL",
                "scope": "The primary genome announcement identifies OBBP and the three accessions making up its assembly. LPSN independently identifies the type strain, and NCBI links the submitted components to this RefSeq accession. The paper establishes the biological association only.",
            },
            "relation": {
                "category": "INCORRECT",
                "scope": "The pinned close-match relation is a symmetric vocabulary mapping. The source relationship is directional from the genome assembly to the species of its source strain. The broadly compatible NamedThing endpoints do not justify this semantic mapping.",
            },
            "subject_node": {
                "category": "CORRECT",
                "scope": "LPSN record 12054 is the species Methylocystis parva. The name, species rank, OrganismTaxon category and authority-bearing release description are consistent. The type strain is OBBP.",
            },
            "object_node": {
                "category": "CORRECT",
                "scope": "The release names the exact RefSeq assembly, describes it as an assembly, and supplies its paired GenBank accession. Genome represents the complete genome under the project convention; the frozen class has a close mapping to GenomeAssemblyUnit. The accession denotes the assembled representation, distinct from a species or a culture.",
            },
            "source_fidelity": {
                "category": "SUPPORTED",
                "scope": "The exact LPSN and GTDB accession fields in MicrobeDecoder record 10902 are preserved in the admitted producer row and release. The transform supplies close_match. One adjacent raw species field says monacha; the independently verified versioned assembly and type-strain identity qualify the accession and leave the original field visible.",
            },
        },
        "october_retained_graph": {
            "date": "2026-10-18",
            "archive_sha256": OCT_ARCHIVE,
            "edge_member_sha256": OCT_EDGES,
            "ordinal": int(physical) - 1,
            "assertion": fields[:3],
            "relation": fields[3],
            "source": fields[4],
            "literal_source_record_token": row["source_record"],
            "member_bytes": scan["member_bytes"],
            "member_data_rows": scan["data_rows"],
            "two_directions_matches": 1,
            "old_direction_matches": 0,
            "producer_fix": "bcfa6bf5bfaa5fca23063fd1483d9fcbcb58a977",
            "extent": "The M5 owner's complete two-direction endpoint scan retained one corrected edge. M1 independently reopens the pinned line. The October saved canonical build had a dirty working tree; public-release verification is separate.",
            "tracking": "https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1433",
        },
        "calibration_credit": 0,
        "scientific_credit": 0,
        "production_credit": 0,
        "formal_queue_assigned": False,
        "source_sha256": pins,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("graph", "model", "sources", "bibliography", "october", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument(
        "--history", type=Path, help="Historical receipt if different from SOURCES/history.json"
    )
    a = p.parse_args()
    save(a.output, packet(a.graph, a.model, a.sources, a.bibliography, a.october, a.history))
