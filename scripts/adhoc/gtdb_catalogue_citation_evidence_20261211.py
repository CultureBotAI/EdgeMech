"""Check citation roles of a frozen GTDB taxon mapping in a case-index append, 2026-12-11.

Inputs are the public ordinary return, enrolled release row, prior catalogue lookup
and native metadata excerpts. Emit bibliographic roles and documented reading extent.
"""

import json

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import PMID, digest, doi_literals, encoded, triple

SCHEMA = "gtdb-catalogue-census-append/v1"


def public_identity(final, task, *, status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_LIMITS"):
    case = final["case"]
    ordinal = case["ordinal"]
    runtime = case["runtime_checks"]
    require(final["visibility"] == "PUBLIC" and type(task) is type(final["task"]) is int
            and final["task"] == task and type(ordinal) is int
            and encoded(case["physical_release_line"]) == encoded(ordinal + 1)
            and set(case["identity"]) == {"occurrence_id", "row_sha256"}
            and case["status"] == status
            and encoded([runtime["native_task_complete_count"], runtime["turn_completed_count"],
                         runtime["turn_failed_count"], case["outer"]["exit_code"],
                         runtime["root_outer_exit_code"]]) == encoded([1, 1, 0, 0, 0])
            and runtime["native_final_equals_runner_file"] is True,
            "Public ordinary identity or terminal differs")
    return triple({**case["identity"], "ordinal": ordinal})


def verify_reading(case):
    extent = case["actual_reader_extent"]
    prep, assessor = extent["preparation"], extent["assessor"]
    counts = [assessor[k] for k in ("abstract_characters_read", "article_pages_read", "tables_read",
                                     "image_payloads", "source_acquisitions")]
    preserved = case["source_input_preservation"]
    require(encoded(counts) == encoded([0] * len(counts))
            and assessor["independent_genome_analysis"] is False
            and assessor["pool_recomputed"] is False
            and prep["metadata_only"] is True and prep["publication_or_genome_analysis"] is False
            and type(preserved["positive_files"]) is int and preserved["positive_files"] > 0
            and encoded(assessor["staged_files_delivered_whole"]) == encoded(preserved["positive_files"])
            and preserved["all_current_pins_match"] is True
            and preserved["input_or_control_mutation"] is False,
            "Public source consumption or preservation differs")
    return extent


def evidence(final, report, ident, read):
    case = final["case"]
    runtime = json.loads(read("public_runtime"))
    require(all(encoded(runtime[k]) == encoded(v) for k, v in case.items())
            and encoded(runtime["root_acceptance_receipt"]) == encoded(final["root_acceptance_receipt"])
            and triple(runtime["physical_identity"]) == ident,
            "Physical enrollment and public source extent disagree")
    release_table, producer_table = read("release_table"), read("producer_table")
    header, release_raw = release_table.splitlines(keepends=True)
    require(release_raw == read("release_line") and digest(release_raw) == ident[2],
            "GTDB table and enrolled original differ")
    (release,) = read_tsv(header + release_raw)
    (producer,) = read_tsv(producer_table)
    shape = case["source_contract"]
    endpoints = read_tsv(read("endpoints"))
    require(len(release) == 30 and len(producer) == 10
            and len(endpoints) == 2 and all(len(node) == 13 for node in endpoints)
            and encoded([shape["release_fields"], shape["producer_fields"], shape["endpoint_field_counts"]])
            == encoded([len(release), len(producer), [len(node) for node in endpoints]])
            and all(release[k] == v for k, v in producer.items())
            and release["primary_knowledge_source"] == "infores:gtdb"
            and release["subject"].startswith("GTDB:") and release["object"].startswith("NCBITaxon:")
            and {node["id"] for node in endpoints} == {release["subject"], release["object"]}
            and release["publications"] == producer["publications"] == ""
            and not any(list(doi_literals(v)) or PMID.search(v) for node in endpoints for v in node.values())
            and report["record_resolution"] == "no_explicit_locator"
            and report["release_locators"] == report["unresolved_release_inputs"] == report["strains"] == [],
            "GTDB release, producer, endpoints or unlinked BacDive lookup differs")
    (item,) = read_tsv(read("metadata_excerpt"))
    accession, taxonomy = read("taxonomy_row").decode().strip().split("\t")
    terminal = taxonomy.rsplit(";", 1)[-1].replace(" ", "_")
    require(item["accession"] == accession and item["gtdb_taxonomy"] == taxonomy
            and "GTDB:" + terminal == release["subject"]
            and "NCBITaxon:" + item["ncbi_taxid"] == release["object"]
            and item["ncbi_bioproject"] and item["ncbi_biosample"],
            "Versioned catalogue metadata or endpoints differ")
    roles = {"primary_source": release["primary_knowledge_source"],
             "release_publications": "", "producer_publications": "",
             "endpoint_publication_identifiers": [], "direct_article_dois": [],
             "native_identifier_fields": ["accession", "ncbi_bioproject", "ncbi_biosample"],
             "ordinary_bacdive_lookup": report["record_resolution"]}
    receipt = {k: case[k] for k in ("source_independent", "runtime_independent")}
    return roles, receipt, verify_reading(case)
