"""Attach one retained compilation citation and its distinct external bibliography route.

EdgeMech #321, 2026-12-11. Consume the archived field and citation projections, an
ordinary physical lookup and the existing public reading extent. No source-body reads.
"""

import json
import re

from append_task104_citation_indexes_20261211 import require
from join_task103_citation_reports_727_20261211 import triple

SCHEMA = "prior-compiler-census-append/v1"


def numbered_item(pointer, base):
    return re.fullmatch(re.escape(base) + r"/Reference/(?:0|[1-9][0-9]*)", pointer) is not None


def compiler_roles(report, ident, retained, references, bibliography, external, locator):
    (strict,) = [r for r in retained if triple(r) == ident and type(r["ordinal"]) is int]
    (row,) = [r for r in references if triple(r) == ident and type(r["ordinal"]) is int]
    require(
        type(locator["ordinal"]) is int and locator["ordinal"] == ident[0],
        "Source locator belongs to another original",
    )
    (strain,) = report["strains"]
    (source,) = strain["records"]
    base = source["record_pointer"]
    (field,) = strict["field_pointers"]
    owner = field.rsplit("/", 1)[0]
    require(
        field.startswith(base + "/")
        and type(strict["raw_record_index"]) is int
        and base == "/" + str(strict["raw_record_index"])
        and row["field_pointers"] == [field]
        and strict["source_route"] == "shape_literal"
        and strict["tier"] == "strict",
        "Archived source-original and ordinary record differ",
    )
    (binding,) = [
        link
        for link in source["record_internal_field_reference_links"]
        if link["owner_pointer"] == owner
    ]
    ref = binding["reference_id"]
    require(
        binding["ref_pointer"] == owner + "/@ref" and isinstance(ref, str) and ref.isdecimal(),
        "Immediate field reference owner differs",
    )
    (entry,) = [r for r in source["doi_related_reference_entries"] if r["reference_id"] == ref]
    (mention,) = [
        r
        for r in source["doi_occurrences"]
        if r["reference_id"] == ref and r["role"] == "reference_doi"
    ]
    require(
        entry["contains_literal_doi"] is True
        and numbered_item(entry["pointer"], base)
        and entry["pointer"] == mention["reference_pointer"]
        and mention["pointer"] == entry["pointer"] + "/doi~1url",
        "Immediate numbered DOI owner differs",
    )
    doi = strict["article_doi"]
    (biblio_pointer,) = strict["bibliography_pointers"]
    (paper,) = [
        r
        for r in source["doi_occurrences"]
        if r["role"] == "bibliography_doi" and r["pointer"] == biblio_pointer
    ]
    (cross_id,) = row["target_ids"]
    numbered = locator["source_roles"]
    expected = dict(
        field_reference=int(ref),
        compiler_reference=int(cross_id),
        figshare_v3_data_row=strict["dataset_row"],
        record_bibliography_pointer=biblio_pointer,
    )
    require(
        json.dumps(numbered, sort_keys=True) == json.dumps(expected, sort_keys=True)
        and doi == locator["publication"]["doi"]
        and row["ambiguous_local_binding"] is False
        and row["unsupported_id"] is False
        and row["ambiguous_same_record_dois"] == [],
        "Cross-reference attribution differs",
    )
    require(
        doi == strict["dataset_article_cell"] == row["article_doi"] == paper["normalized_doi"]
        and mention["normalized_doi"] != doi
        and row["same_record_dois"] == []
        and row["other_record_only_dois"] == [doi]
        and row["other_record_only_with_own_bibliography"] == {doi: [biblio_pointer]}
        and biblio_pointer.startswith(base + "/External links/literature/")
        and strict["bibliography_verified"] == "present",
        "Primary and compilation paths differ",
    )
    (dataset,) = [
        r
        for r in bibliography.decode().splitlines()
        if r.split("\t", 1)[0] == str(strict["dataset_row"])
    ]
    require(
        type(strict["dataset_row"]) is int
        and dataset.split("\t")[-1] == doi
        and external
        and all(
            type(r["raw_id"]) is int
            and str(r["raw_id"]) == cross_id
            and r["doi_keys"] == [doi]
            and type(r["record_index"]) is int
            and r["record_index"] != strict["raw_record_index"]
            and numbered_item(r["item"], f"/{r['record_index']}")
            for r in external
        ),
        "Dataset or retained external numbered source differs",
    )
    return dict(
        binding_scope="field_observation",
        field_pointer=field,
        immediate_reference_item=entry["pointer"],
        immediate_reference_id=ref,
        immediate_doi_pointer=mention["pointer"],
        direct_article_dois=[mention["normalized_doi"]],
        compiler_cross_reference_id=cross_id,
        same_record_compiler_target_dois=row["same_record_dois"],
        outside_record_numbered_items=[r["item"] for r in external],
        external_bibliography_item=biblio_pointer,
        external_bibliography_doi=doi,
        compiler_dataset_row=strict["dataset_row"],
        compiler_dataset_article_doi=doi,
    )


def evidence(report, ident, read):
    locators = json.loads(read("source_locators"))
    role = compiler_roles(
        report,
        ident,
        json.loads(read("case_field_inventory")),
        json.loads(read("compiler_reference_roles")),
        read("compiler_dataset_rows"),
        json.loads(read("external_numbered_items")),
        locators,
    )
    section = json.loads(read("public_addendum"))[f"existing_case_{ident[0]}"]
    return role, later_reading(locators["publication"], section)


def later_reading(publication, section):
    pointer = section["exact_pointer"]
    limits = section["actual_reading_limits"]
    require(
        pointer["doi"] == publication["doi"]
        and type(pointer["size_bytes"]) is int
        and type(publication["m1_source_bytes"]) is int
        and pointer["size_bytes"] == publication["m1_source_bytes"] > 0
        and pointer["canonical_record_sha256"] == publication["m1_record_sha256"]
        and pointer["pdf_object_sha256"] == publication["m1_object_sha256"]
        and all(
            re.fullmatch(r"[0-9a-f]{64}", pointer[k])
            for k in ("canonical_record_sha256", "pdf_object_sha256")
        )
        and pointer["M1_reported_state"] == "shared"
        and section["existing_assessment_unchanged"] is True,
        "Published object identity or registration differs",
    )
    require(
        limits["current_intake_metadata_only"] is True
        and pointer["body_bytes_verified_by_this_receiver"] is False
        and all(
            limits[k] is False
            for k in (
                "article_or_abstract_body_opened",
                "canonical_record_or_hub_object_opened",
                "new_GET_or_library_lookup",
                "historical_build_or_field_support_inferred",
            )
        ),
        "Later metadata registration has a different access scope",
    )
    match = re.search(
        r"including printed pages ([0-9]+) and ([0-9]+)–([0-9]+)\.",
        publication["m1_readback_scope"],
    )
    require(match is not None, "M1's reported printed-page scope is missing")
    first, start, end = (int(token) for token in match.groups())
    require(0 < first < start <= end, "Invalid printed-page range")
    return dict(
        paper_doi=pointer["doi"],
        paper_pmid=publication["pmid"],
        m1_selected_printed_pages=[[first, first], [start, end]],
        m1_publisher_record_sha256=pointer["canonical_record_sha256"],
        m1_pdf_sha256=pointer["pdf_object_sha256"],
        m1_reported_shared_utc=pointer["M1_reported_shared_utc"],
        later_m5_metadata_only=True,
        later_m5_article_or_abstract_read=False,
        prior_m5_scope_as_reported=limits["prior_M5_scope"],
    )
