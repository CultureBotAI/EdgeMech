"""Project bibliographic roles from an enrolled LPSN publication edge, 2026-12-11.

Read the pinned release, source-owner projection and reader receipts. Keep DOI
objects and cross-record BacDive references separate from primary field bindings.
"""

import json
import re

from append_task104_citation_indexes_20261211 import read_tsv, require
from deposit_field_citation_evidence_20261211 import same_normalized_measurement
from join_task103_citation_reports_727_20261211 import digest, doi_literals, encoded, triple

SCHEMA = "lpsn-publication-census-append/v1"
STATUS = "SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_AND_PROCESS_LIMITS"
INPUTS = (
    "ENDPOINTS.json", "LPSN-BIBLIOGRAPHY.json", "OCCURRENCE.json",
    "PRODUCER-HEADER.tsv", "PRODUCER-ROW.tsv", "PUBLISHER-INDEX-COMPARISON.json",
    "PUBLISHER-SOURCE.json", "RELEASE-HEADER.tsv", "RELEASE-ROW.tsv", "SOURCE-LOCATORS.md",
)


def publication_roles(release, native, report):
    record_id = native["id"]
    doi = native["publication_doi"]
    require(
        type(record_id) is int and record_id > 0
        and release["subject"] == f"lpsn:{record_id}"
        and isinstance(doi, str) and list(doi_literals(doi)) == [(doi, 0, len(doi), doi.lower())]
        and release["object"] == "doi:" + doi
        and release["primary_knowledge_source"] == "infores:lpsn"
        and release["predicate"] == "biolink:close_match" and release["relation"] == "skos:closeMatch"
        and release["publications"] == ""
        and native["lpsn_address"] == f"https://doi.org/10.83108/rn.{record_id}"
        and native["publication_pmid"] is None and native["has_publication_pmid"] is False
        and native["ijsem_list_doi"] is None and native["has_ijsem_list_doi"] is False
        and report["record_resolution"] == "no_explicit_locator"
        and report["release_locators"] == report["strains"] == report["unresolved_release_inputs"] == [],
        "LPSN source, publication DOI endpoint or ordinary BacDive locator differs",
    )
    return dict(
        primary_source=release["primary_knowledge_source"], release_doi_endpoint=release["object"],
        release_publications=release["publications"], native_record_id=record_id,
        native_publication_field="publication_doi", native_publication_doi=doi,
        native_entry_address=native["lpsn_address"], native_publication_pmid=None,
        native_notification_list_doi=None, ordinary_bacdive_resolution=report["record_resolution"],
        direct_article_dois=[],
    )


def separate_references(rows, doi):
    for item in rows:
        pointer = item["reference_pointer"]
        record = item["raw_record_index"]
        require(type(record) is int and record >= 0
                and re.fullmatch(rf"/{record}/Reference/[0-9]+", pointer)
                and item["doi_pointer"] == pointer + "/doi~1url"
                and item["source_role"] == "reference_doi" and item["doi"] == doi
                and type(item["bacdive_id"]) is int and item["bacdive_id"] > 0
                and isinstance(item["reference_id"], str) and item["reference_id"].isdecimal(),
                "Separate BacDive reference locator differs")
    return [{k: row[k] for k in ("bacdive_id", "reference_id", "reference_pointer", "doi_pointer", "doi")}
            for row in rows]


def endpoint_fields(row, identifier):
    fields = row["fields"]
    text = row["row_text"]
    data = text.encode()
    # The released node table begins with id, category and name, in that order.
    cells = text.removesuffix("\n").split("\t")
    require(text.endswith("\n") and data.count(b"\n") == 1
            and type(row["byte_length"]) is int and row["byte_length"] == len(data)
            and digest(data) == row["row_sha256"] and len(cells) == len(fields) == 13
            and cells[:3] == [identifier, fields["category"], fields["name"]]
            and fields["id"] == identifier, "Retained release node or projected fields differ")
    return fields


def evidence(final, report, ident, read):
    case = final["case"]
    runtime = json.loads(read("public_runtime"))
    require(all(encoded(runtime[k]) == encoded(v) for k, v in case.items())
            and encoded(runtime["root_acceptance_receipt"]) == encoded(final["root_acceptance_receipt"])
            and triple(runtime["physical_identity"]) == ident, "Runtime and public source differ")
    inputs = {key: read(key) for key in INPUTS}
    require(case["input_sha256"] == {key: digest(v) for key, v in inputs.items()},
            "Public source input names or hashes differ")
    (release,) = read_tsv(inputs["RELEASE-HEADER.tsv"] + inputs["RELEASE-ROW.tsv"])
    (producer,) = read_tsv(inputs["PRODUCER-HEADER.tsv"] + inputs["PRODUCER-ROW.tsv"])
    occurrence = json.loads(inputs["OCCURRENCE.json"])
    require(inputs["RELEASE-ROW.tsv"] == read("release_line") and triple(occurrence) == ident
            and occurrence == {k: report[k] for k in occurrence}
            and len(release) == 30 and len(producer) == 8
            and all(release[k] == v for k, v in producer.items()), "Release/producer identity differs")

    roles = publication_roles(release, json.loads(inputs["LPSN-BIBLIOGRAPHY.json"]), report)
    doi = roles["native_publication_doi"]
    nodes = json.loads(inputs["ENDPOINTS.json"])["matches_by_id"]
    require(set(nodes) == {release["subject"], release["object"]}, "Endpoint identities differ")
    endpoints = {}
    for key, rows in nodes.items():
        (row,) = rows
        endpoints[key] = endpoint_fields(row, key)
    article = endpoints[release["object"]]
    require(article["category"] == "biolink:Publication" and article["name"] == "",
            "Publication endpoint type or empty source label differs")
    roles["publication_endpoint_label"] = article["name"]
    roles["separate_bacdive_numbered_references"] = separate_references(
        json.loads(read("separate_bacdive")), doi)

    source = json.loads(inputs["PUBLISHER-SOURCE.json"])
    compare = json.loads(inputs["PUBLISHER-INDEX-COMPARISON.json"])
    transcription = compare["publisher"]["transcription"]
    require(source["doi"] == compare["doi"] == doi
            and source["access_owner"] == "M1 publisher reader"
            and source["capture_kind"] == compare["publisher"]["capture_kind"] == "complete_rendered_publisher_abstract"
            and source["publisher_url"] == compare["publisher"]["publisher_url"]
            and source["source_transcription_sha256"] == transcription["sha256"]
            and encoded(source["source_transcription_bytes"]) == encoded(transcription["utf8_bytes"])
            and same_normalized_measurement(transcription, transcription)
            and compare["concordant"] is True and compare["status"] == "match"
            and same_normalized_measurement(compare["normalized_index"], compare["normalized_publisher"]),
            "Attributed publisher and index measurements differ")
    reading = case["actual_reader_extent"]
    prep, assessor = reading["preparation"], reading["assessor"]
    require(encoded([prep["whole_supplied_files"], assessor["whole_files_compared"],
                     prep["article_pages"], prep["abstract_characters"], prep["images"]])
            == encoded([len(inputs), len(inputs), 0, 0, 0])
            and assessor["original_group_bytes_match_frozen_files"] is True
            and assessor["original_truncation_observed"] is False
            and reading["M1"] and reading["assessor_limits"], "Public reading extent differs")
    receipt = {"attributed_publisher_transcription": transcription,
               "attributed_normalized_measurement": compare["normalized_publisher"],
               "source_independent": case["source_independent"], "runtime_independent": case["runtime_independent"]}
    return roles, receipt, reading
