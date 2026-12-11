"""Check the Task135 deposit and article roles against its archived source excerpts.

Inputs: the public final, frozen lookup, field map and eight delivered case files.
Output: source roles and per-reader access for the December 11 citation successor.
"""

import gzip
import io
import json

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import (
    digest,
    doi_literals,
    encoded,
    raw_mentions,
    triple,
)

SCHEMA = "collection-excerpt-census-append/v1"
NEUTRAL = (
    "SOURCE-LOCATORS.md", "article-record.json", "collection-field.txt", "collection-reference.txt",
    "endpoints.tsv", "paper-reference.txt", "producer.tsv", "release.tsv",
)


def public_identity(public, task):
    case = public["case"]
    require(
        type(public["task"]) is int and public["task"] == task
        and type(case["original"]) is int and case["original"] > 0
        and case["status"] == "ACCEPTED_ORDINARY_COMPLETION_WITH_SOURCE_LIMITS"
        and case["scientific_terminal"] == "COMPLETE"
        and encoded([case["outer_exit_code"], case["ordinary_completion_delta"],
                     case["assessment_scope"]["axes"], case["assessment_scope"]["required_details"]])
        == encoded([0, 1, 6, 19])
        and case["independent_scientific_result"] == "SOURCE_ARTIFACT_AND_RUNTIME_CHECKS_PASS_WITH_RECORDED_SOURCE_LIMITS",
        "Public final does not establish the bounded ordinary completion",
    )
    return case["original"], case["occurrence"], case["release_row_sha256"]


def evidence(public, report, ident, read):
    case = public["case"]
    runtime = json.loads(read("public_runtime"))
    physical = runtime["physical_identity"]
    require(type(physical["ordinal"]) is int and triple(physical) == ident, "Runtime and physical identity differ")
    for key in ("source_artifact_readback", "independent_runtime_readback", "actual_source_delivery",
                "source_extent_by_reader", "artifact_pins", "native_completion_utc"):
        require(encoded(case[key]) == encoded(runtime[key]), f"Runtime differs for {key}")
    files = {name: read(name) for name in NEUTRAL}
    access = case["actual_source_delivery"]
    require(
        access["exact_group_bytes_compared"] is True
        and access["group_sha256"] == [digest(data) for data in files.values()]
        and encoded(access["group_bytes"]) == encoded([len(data) for data in files.values()]),
        "Case files differ from the public assessor delivery",
    )
    (release,) = read_tsv(files["release.tsv"])
    (producer,) = read_tsv(files["producer.tsv"])
    require(
        digest(files["release.tsv"].split(b"\n", 1)[1]) == ident[2]
        and {"subject", "predicate", "object", "relation", "primary_knowledge_source"} <= producer.keys()
        and all(release[key] == value for key, value in producer.items())
        and {r["id"] for r in read_tsv(files["endpoints.tsv"])} == {release["subject"], release["object"]}
        and release["predicate"] == "biolink:close_match" and release["relation"] == "skos:closeMatch"
        and release["primary_knowledge_source"] == "infores:bacdive",
        "Release, producer or endpoints differ",
    )
    with gzip.GzipFile(fileobj=io.BytesIO(read("field_map"))) as rows:
        (mapping,) = (m for line in rows if (m := json.loads(line))["ordinal"] == ident[0])
    roles = source_roles(files, mapping, report, ident, release)
    require(encoded(case["new_direct_field_paper_binding"]) == encoded(0), "Unexpected direct field binding")
    access_summary = {k: case[k] for k in ("immediate_field_source", "source_limits", "actual_source_delivery")}
    return roles, access_summary, case["source_extent_by_reader"]


def source_roles(files, mapping, report, ident, release):
    (strain,) = report["strains"]
    (record,) = strain["records"]
    record_base = record["record_pointer"]
    field_pointer = record_base + "/External links/culture collection no."
    field = json.loads(b"{" + files["collection-field.txt"].rstrip().removesuffix(b",") + b"}}")["External links"]
    catalogue = json.loads(files["collection-reference.txt"].rstrip().removesuffix(b","))
    paper = json.loads(files["paper-reference.txt"].rstrip().removesuffix(b","))
    deposit = release["object"].removeprefix("kgmicrobe.strain:").replace("-", " ")
    require(
        type(mapping["ordinal"]) is int and triple(mapping) == ident
        and type(strain["bacdive_id"]) is int and strain["bacdive_id"] > 0
        and encoded(mapping["bacdive_id"]) == encoded(strain["bacdive_id"])
        and release["subject"] == f"kgmicrobe.strain:bacdive_{strain['bacdive_id']}"
        and mapping["predicate"] == release["predicate"] and mapping["field_pointers"] == [field_pointer]
        and mapping["transform"] == "deposit" and mapping["record_identity"] == "unique_record"
        and mapping["field_status"] == "unique_reference_items"
        and mapping["field_to_reference_item_and_doi"] == [[field_pointer, record_base + "/Reference/0", None]]
        and mapping["direct_dois"] == []
        and deposit in [x.strip() for x in field["culture collection no."].split(",")]
        and type(field["@ref"]) is int and encoded(field["@ref"]) == encoded(catalogue["@id"])
        and catalogue["doi/url"] == "https://www.dsmz.de/collection/catalogue/details/culture/" + deposit.replace(" ", "-")
        and not list(doi_literals(catalogue["doi/url"])) and type(paper["@id"]) is int
        and paper["@id"] != catalogue["@id"] and type(paper["pubmed"]) is int and paper["pubmed"] > 0,
        "Source field, deposit or immediate catalogue owner differs",
    )
    mentions = list(raw_mentions(report))
    numbered = [r for r in mentions if r["role"] == "reference_doi"
                and str(r["reference_id"]) == str(paper["@id"])]
    (article,) = numbered
    doi = article["normalized_doi"]
    bibliographies = [r["pointer"] for r in mentions if r["role"] == "bibliography_doi" and r["normalized_doi"] == doi]
    require(
        doi == paper["doi/url"] and article["reference_pointer"] == record_base + "/Reference/2"
        and set(bibliographies) == {record_base + "/External links/literature/0/DOI"}
        and {f"doi:{doi}", f"pmid:{paper['pubmed']}"}.issubset(json.loads(files["article-record.json"])["identifiers"]),
        "Separate numbered paper or bibliography differs",
    )
    return {
        "field_pointer": field_pointer, "immediate_reference_id": catalogue["@id"],
        "immediate_reference_item": record_base + "/Reference/0", "immediate_literal": catalogue["doi/url"],
        "direct_article_dois": [], "sibling_reference_id": paper["@id"],
        "sibling_reference_item": article["reference_pointer"], "sibling_doi": doi,
        "sibling_pmid": paper["pubmed"], "bibliography_pointers": bibliographies,
    }
