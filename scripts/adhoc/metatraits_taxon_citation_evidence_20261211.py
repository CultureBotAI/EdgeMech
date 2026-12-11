"""Check taxon-label mapping citation roles for the December 11 census append.

Inputs are six source files, their public delivery extent, a physical release
receipt and an ordinary citation lookup. Return source roles and access extent.
"""

import json
import re
from datetime import datetime, timezone

from append_task104_citation_indexes_20261211 import require
from join_task103_citation_reports_727_20261211 import digest, encoded, triple

SCHEMA = "metatraits-taxon-catalogue-census-append/v1"
NEUTRAL = ("RELEASE.tsv", "PRODUCER.tsv", "CANONICAL-GTDB.tsv",
           "TAXONOMY.tsv", "SOURCE-IDENTITY.json", "SOURCE-LOCATORS.md")


def delivery(access, files):
    when = datetime.fromisoformat(access["source_result_utc"])
    require(when.tzinfo is not None, "Source delivery needs a dated UTC instant")
    clock = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ\n").encode()
    groups = [clock + files[name] + clock for name in NEUTRAL]
    require(
        encoded([access["text_originals_delivered_whole"], access["source_groups"]]) == encoded([6, 6])
        and encoded(access["input_bytes"]) == encoded([len(files[name]) for name in NEUTRAL])
        and encoded(access["group_bytes"]) == encoded([len(g) for g in groups])
        and access["group_sha256"] == [digest(g) for g in groups]
        and access["exact_group_bytes_compared"] is True
        and all(access[k] is False for k in ("original_truncation_observed", "publication_body_read",
                                             "abstract_text_read", "rendered_page_read", "trait_or_genome_analysis")),
        "Whole source bytes or documented scope differs",
    )


def record(data, width):
    lines = data.decode().splitlines()
    require(len(lines) == 1, "Expected one native row")
    values = lines[0].split("\t")
    require(len(values) == width, "Native row width differs")
    return values


def evidence(public, report, ident, read):
    case = public["case"]
    runtime = json.loads(read("public_runtime"))
    require(type(runtime["physical_identity"]["ordinal"]) is int and triple(runtime["physical_identity"]) == ident
            and type(case["physical_release_line"]) is int and case["physical_release_line"] == ident[0] + 1
            and all(encoded(runtime[key]) == encoded(case[key]) for key in (
                "original", "status", "outer_exit_code", "native_completion_utc", "assessment_scope",
                "source_artifact_readback", "independent_runtime_readback", "artifact_pins", "source_roles",
                "actual_source_delivery", "source_extent_by_reader", "source_limits")),
            "Projected public source evidence differs")
    files = {name: read(name) for name in NEUTRAL}
    delivery(case["actual_source_delivery"], files)
    release = record(files["RELEASE.tsv"], 30)
    producer = record(files["PRODUCER.tsv"], 11)
    canonical = record(files["CANONICAL-GTDB.tsv"], 10)
    accession, taxonomy = record(files["TAXONOMY.tsv"], 2)
    identity = json.loads(files["SOURCE-IDENTITY.json"])
    ownership = case["source_roles"]
    metadata = identity["native_metadata"]["fields"]
    require(
        files["RELEASE.tsv"] == read("release_line") and digest(files["RELEASE.tsv"]) == ident[2]
        and type(identity["identity"]["ordinal"]) is int and triple(identity["identity"]) == ident
        and identity["producer"]["row_sha256"] == digest(files["PRODUCER.tsv"])
        and identity["canonical_gtdb"]["row_sha256"] == digest(files["CANONICAL-GTDB.tsv"])
        and identity["native_taxonomy"]["row_sha256"] == digest(files["TAXONOMY.tsv"])
        and release[:7] == producer[:7] and release[1:7] == [
            "biolink:close_match", ownership["target"], "skos:closeMatch",
            "infores:gtdb-metatraits", "prediction", "automated_agent"]
        and canonical[1:7] == [*release[1:4], "infores:gtdb", *release[5:7]]
        and all(not any(row[7:]) for row in (release, producer, canonical))
        and ownership["literal_release_and_producer_publications"] == identity["edge_publications"]
        == identity["producer_publications"] == ""
        and release[0] == ownership["selected_subject"] == "GTDB:s__" + identity["meta_species_name"].replace(" ", "_")
        and canonical[0] == ownership["canonical_subject"] == "GTDB:" + taxonomy.rsplit(";", 1)[-1].replace(" ", "_")
        and release[0] != canonical[0] and metadata["gtdb_taxonomy"] == taxonomy
        and accession == ownership["assembly"] == metadata["accession"]
        and re.fullmatch(r"(?:RS_GCF|GB_GCA)_\d{9}\.\d+", accession)
        and release[2] == "NCBITaxon:" + metadata["ncbi_taxid"]
        and identity["meta_configured_taxonomy"] == "GTDB " + ownership["meta_configured_taxonomy"]
        and ownership["separately_hashed_native_numeric_release"] == "UNVERIFIED",
        "Case, producer, distinct GTDB authority or native identifiers differ",
    )
    require(report["record_resolution"] == "no_explicit_locator"
            and report["release_locators"] == report["unresolved_release_inputs"] == report["strains"] == [],
            "Unexpected explicit source locator")
    roles = {**ownership, "primary_source": release[4], "canonical_source": canonical[4],
             "release_publications": "", "producer_publications": "", "canonical_publications": "",
             "ordinary_bacdive_lookup": report["record_resolution"], "direct_article_dois": []}
    receipt = {k: case[k] for k in ("source_artifact_readback", "independent_runtime_readback")}
    reading = {"by_reader": case["source_extent_by_reader"], "delivery": case["actual_source_delivery"],
               "limits": case["source_limits"]}
    return roles, receipt, reading
