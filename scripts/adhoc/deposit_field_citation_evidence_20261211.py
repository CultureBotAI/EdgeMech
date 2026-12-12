"""Check bounded collection field, numbered source and publisher metadata for a private census append.

2026-12-11. Read the nine public-input-pinned case components, the retained
BacDive citation lookup and the sealed physical enrollment. Emit role-specific
bibliographic identifiers and the separately attributed source-reading extent.
"""

import json
import re
from collections import Counter

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import (
    digest,
    doi_literals,
    encoded,
    raw_mentions,
    triple,
)

SCHEMA = "deposit-field-census-append/v1"
ORDINARY_SCHEMA = "ordinary-deposit-field-census-append/v1"
INPUTS = (
    "RELEASE.tsv",
    "PRODUCER.tsv",
    "ENDPOINTS.tsv",
    "FIELD-SOURCE.json",
    "IDENTITY.json",
    "NATIVE-LOCATORS.json",
    "RECORD-DOI-ROLES.tsv",
    "PUBLISHER-CONCORDANCE.json",
    "SOURCE-LOCATORS.md",
)


def deposit_roles(mapping, selected, strain, record, release, ident):
    source = int(record["record_pointer"][1:])
    nodes = {tuple(path): value for path, value in selected}
    require(
        len(nodes) == len(selected)
        and all(type(path[0]) is int and path[0] == source for path, _ in selected),
        "Native scalar projection has a duplicate or different record",
    )
    owner = nodes[source, "External links", "@ref"]
    (owner_pos,) = [
        path[2]
        for path, value in nodes.items()
        if len(path) == 4
        and path[1] == "Reference"
        and path[3] == "@id"
        and encoded(value) == encoded(owner)
    ]
    ref_root = f"/{source}/Reference/{owner_pos}"
    field = f"/{source}/External links/culture collection no."
    record_id = nodes[source, "General", "BacDive-ID"]
    deposit = nodes[source, "External links", "culture collection no."]
    catalogue_url = nodes[source, "Reference", owner_pos, "doi/url"]
    require(
        type(owner_pos) is type(owner) is type(record_id) is int
        and encoded([mapping["bacdive_id"], strain["bacdive_id"]])
        == encoded([record_id, record_id])
        and type(mapping["ordinal"]) is int
        and triple(mapping) == ident
        and mapping["record_identity"] == "unique_record"
        and mapping["field_status"] == "unique_reference_items"
        and mapping["transform"] == "deposit"
        and mapping["predicate"] == release["predicate"] == "biolink:close_match"
        and release["relation"] == "skos:closeMatch"
        and mapping["field_pointers"] == [field]
        and mapping["field_to_reference_item_and_doi"] == [[field, ref_root, None]]
        and mapping["direct_dois"] == []
        and not list(doi_literals(catalogue_url))
        and catalogue_url.startswith("https://www.dsmz.de/collection/catalogue/details/culture/")
        and release["subject"] == f"kgmicrobe.strain:bacdive_{record_id}"
        and release["publications"] == f"https://bacdive.dsmz.de/strain/{record_id}"
        and release["object"]
        in {"kgmicrobe.strain:" + value.strip().replace(" ", "-") for value in deposit.split(",")},
        "Immediate catalogue field, retained deposit or released endpoints differ",
    )
    return dict(
        field_pointer=field,
        immediate_reference_item=ref_root,
        immediate_reference_id=owner,
        immediate_catalogue_url=catalogue_url,
        release_publications=release["publications"],
        direct_article_dois=[],
    ), nodes


def same_normalized_measurement(index, publisher):
    for value in (index, publisher):
        if not (
            isinstance(value, dict)
            and set(value) == {"characters", "utf8_bytes", "sha256"}
            and type(value["characters"]) is type(value["utf8_bytes"]) is int
            and 0 < value["characters"] <= value["utf8_bytes"]
            and isinstance(value["sha256"], str)
            and re.fullmatch(r"[a-f0-9]{64}", value["sha256"])
        ):
            return False
    return encoded(index) == encoded(publisher)


def ordinary_identity(final, task):
    case = final["case"]
    ident = case["identity"]
    require(
        type(task) is int and type(case["ordinal"]) is int
        and encoded([final["task"], final["new_scientific_originals_completed"],
                     case["ordinary_assessments_completed_this_intake"], case["six_axis_count"],
                     case["required_detail_count"], case["outer"]["exit_code"]]) == encoded([task, 1, 1, 6, 19, 0])
        and case["status"] == "ORDINARY_SIX_AXIS_COMPLETED_WITH_INDEPENDENT_SOURCE_AND_RUNTIME_READBACKS",
        "Public ordinary completion differs",
    )
    return case["ordinal"], ident["occurrence_id"], ident["release_row_sha256"]


def ordinary_reading(case, roles, sizes):
    extent = case["actual_reader_extent"]
    prep, assessor = extent["preparation"], extent["assessor"]
    contract = case["source_contract"]
    witness = case["ordinary_evidence"]
    completion = case["native_completion_utc"]
    require(
        type(case["ordinal"]) is type(witness["ordinal"]) is int
        and case["ordinal"] == witness["ordinal"]
        and isinstance(completion, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z", completion)
        and witness["native_completion_utc"] == completion
        and encoded(extent) == encoded(witness["source_extent"])
        and isinstance(extent.get("M1"), str)
        and extent["M1"].startswith("Earlier complete publisher abstract reading remains M1-attributed.")
        and "No M5 abstract/body opened," in extent["M1"]
        and any(line.startswith("M1 publisher-abstract reading/concordance remains attributed metadata only.")
                and "No actual abstract/body bytes were read here;" in line for line in prep["limits"])
        and encoded([contract["allowed_positive_files"], contract["bytes"], contract["collection_reference"],
                     contract["separate_numbered_paper_reference"], contract["separate_paper_DOI"]])
        == encoded([len(sizes), sum(sizes), roles["immediate_reference_id"], roles["sibling_reference_id"], roles["sibling_doi"]])
        and contract["collection_reference_role"] == "Immediate DSMZ catalogue source, no direct paper DOI"
        and encoded([prep["whole_files"], prep["source_bytes"], assessor["files_read_in_full"],
                     assessor["total_original_bytes"]]) == encoded([len(sizes), sum(sizes)] * 2)
        and prep["all_exact"] is True and prep["original_source_truncation"] is False
        and assessor["all_whole_deliveries_equal_frozen_bytes"] is True
        and assessor["observed_source_truncation"] is False
        and assessor["external_article_abstract_or_full_upstream_reads"] is False
        and assessor["source_GET"] is False,
        "Ordinary source roles, file delivery or reading extent differ",
    )
    return extent


def evidence(final, report, ident, read, *, ordinary=False):
    case = final["case"]
    runtime = json.loads(read("public_runtime"))
    require(
        all(encoded(runtime[k]) == encoded(v) for k, v in case.items())
        and (ordinary or encoded(runtime["root_acceptance_receipt"]) == encoded(final["root_acceptance_receipt"]))
        and triple(runtime["physical_identity"]) == ident,
        "Runtime and public source differ",
    )
    files = {name: read(name) for name in INPUTS}
    require(
        case["input_sha256"] == {key: digest(data) for key, data in files.items()},
        "Case input names or pins differ",
    )
    (release,) = read_tsv(files["RELEASE.tsv"])
    (producer,) = read_tsv(files["PRODUCER.tsv"])
    endpoints = read_tsv(files["ENDPOINTS.tsv"])
    require(
        files["RELEASE.tsv"].splitlines(keepends=True)[1] == read("release_line")
        and all(release[k] == v for k, v in producer.items())
        and release["primary_knowledge_source"] == "infores:bacdive"
        and {n["id"] for n in endpoints} == {release["subject"], release["object"]},
        "Supplied release, producer or endpoint differs",
    )
    selected_identity = json.loads(files["IDENTITY.json"])
    require(
        encoded(selected_identity["ordinal"]) == encoded(ident[0])
        and selected_identity["occurrence_id"] == ident[1]
        and selected_identity["release_row_sha256"] == ident[2]
        and encoded(selected_identity["release_locators"]) == encoded(report["release_locators"]),
        "Supplied occurrence identity differs",
    )
    (strain,) = report["strains"]
    (record,) = strain["records"]
    roles, nodes = deposit_roles(
        json.loads(files["FIELD-SOURCE.json"]),
        json.loads(files["NATIVE-LOCATORS.json"]),
        strain,
        record,
        release,
        ident,
    )
    mentions = list(raw_mentions(report))
    expected = [
        (r["role"], r["normalized_doi"], r["pointer"], str(r["reference_id"] or ""))
        for r in mentions
    ]
    observed = [
        (r["role"], r["normalized_doi"], r["pointer"], r["reference_id"])
        for r in read_tsv(files["RECORD-DOI-ROLES.tsv"])
    ]
    require(
        Counter(expected) == Counter(observed), "Numbered, bibliography or record DOI roles differ"
    )
    owner = roles["immediate_reference_item"]
    require(
        not any(
            r["reference_pointer"] == owner
            or str(r["reference_id"]) == str(roles["immediate_reference_id"])
            for r in mentions
        ),
        "An immediate DOI needs separate field-binding accounting",
    )
    concordance = json.loads(files["PUBLISHER-CONCORDANCE.json"])
    doi = concordance["doi"]
    (sibling,) = [
        r for r in mentions if r["role"] == "reference_doi" and r["normalized_doi"] == doi
    ]
    record_index, ref_pos = map(
        int, re.fullmatch(r"/(\d+)/Reference/(\d+)", sibling["reference_pointer"]).groups()
    )
    sibling_id = nodes[record_index, "Reference", ref_pos, "@id"]
    require(
        type(sibling_id) is int
        and str(sibling_id) == str(sibling["reference_id"])
        and nodes[record_index, "Reference", ref_pos, "doi/url"] == doi
        and sibling["reference_pointer"] != owner
        and not any(
            r["role"] == "bibliography_doi" and r["normalized_doi"] == doi for r in mentions
        )
        and concordance["concordant"] is True
        and concordance["status"] == "match"
        and same_normalized_measurement(
            concordance["normalized_index"], concordance["normalized_publisher"]
        ),
        "Sibling paper, bibliography membership or attributed concordance differs",
    )
    (version,) = [r for r in mentions if r["role"] == "record_doi"]
    roles.update(
        primary_source=release["primary_knowledge_source"],
        producer_publications=producer["publications"],
        sibling_reference_item=sibling["reference_pointer"],
        sibling_reference_id=sibling_id,
        sibling_doi=doi,
        sibling_field_positions=len(
            {
                r["owner_pointer"]
                for r in record["record_internal_field_reference_links"]
                if str(r["reference_id"]) == str(sibling_id)
            }
        ),
        sibling_in_separate_bibliography=False,
        record_version_doi=version["normalized_doi"],
        doi_mentions_by_role=dict(Counter(r["role"] for r in mentions)),
    )
    extent = case["actual_reader_extent"]
    public = {k: case[k] for k in ("source_independent", "runtime_independent")}
    if ordinary:
        return roles, public, ordinary_reading(case, roles, [len(data) for data in files.values()])
    prep, assessor = extent["preparation"], extent["assessor"]
    require(
        encoded(
            [
                prep[k]
                for k in (
                    "whole_supplied_files",
                    "source_groups",
                    "abstract_characters",
                    "article_pages",
                    "images",
                )
            ]
        )
        == encoded([len(files), 2, 0, 0, 0])
        and encoded([assessor["whole_files_compared"], assessor["source_groups"]])
        == encoded([len(files), 3])
        and assessor["original_group_bytes_match_frozen_files"] is True
        and assessor["original_truncation_observed"] is False
        and "No publisher page, abstract transcription, index, paper body, image or linked catalogue was inspected by the assessor."
        in extent["assessor_limits"]
        and "Complete publisher-rendered abstract reading is M1-attributed." in extent["M1"],
        "Public source reading scope differs",
    )
    return roles, public, extent
