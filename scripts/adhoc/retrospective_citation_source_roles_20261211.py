"""Reopen historical numbered, catalogue and native publication source roles.

2026-12-11, EdgeMech #321. Inputs are private pinned JSON projections and an
ordinary release lookup. Return citation metadata without native scientific values.
"""

import hashlib
import json
import re

from append_task104_citation_indexes_20261211 import require
from join_task103_citation_reports_727_20261211 import triple
from retrospective_compiler_citation_evidence_20261211 import evidence as compiler_evidence
from retrospective_compiler_citation_evidence_20261211 import numbered_item
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records


def same_original(row, ident):
    require(
        type(row["ordinal"]) is int and triple(row) == ident,
        "Source row identifies a different original",
    )


def single_record(report):
    (strain,) = report["strains"]
    (record,) = strain["records"]
    return record


def field_reference(record, field, owner, item, known_doi):
    require(numbered_item(item, record["record_pointer"]), "Numbered item outside this record")
    links = [
        r for r in record["record_internal_field_reference_links"] if r["owner_pointer"] == owner
    ]
    (binding,) = links
    (occurrence,) = [r for r in record["doi_occurrences"] if r["pointer"] == item + "/doi~1url"]
    ref = binding["reference_id"]
    require(
        binding["ref_pointer"] == owner + "/@ref"
        and occurrence["role"] == "reference_doi"
        and occurrence["reference_id"] == ref
        and occurrence["reference_pointer"] == item
        and occurrence["normalized_doi"] == known_doi,
        "Field reference and DOI item differ",
    )
    return dict(
        field_pointer=field,
        immediate_reference_id=ref,
        immediate_reference_item=item,
        immediate_doi_pointer=occurrence["pointer"],
        direct_article_dois=[known_doi],
    )


def verify_catalogue_position(rows, record_index, item, ref, parent):
    verified = False
    for index, row in rows:
        if index == record_index:
            selected = row["Reference"][int(item.rsplit("/", 1)[-1])]
            require(
                type(row["External links"]["@ref"]) is int
                and row["External links"]["@ref"] == ref
                and type(selected["@id"]) is int
                and selected["@id"] == ref
                and selected["doi/url"] == parent["doi/url"],
                "Native collection reference position differs",
            )
            verified = True
    require(verified, "Native record is missing")


def deposit(report, mapping, raw, ident, raw_path):
    same_original(mapping, ident)
    record = single_record(report)
    ((field, item, doi),) = mapping["field_to_reference_item_and_doi"]
    require(
        mapping["field_status"] == "unique_reference_items"
        and mapping["field_pointers"] == [field]
        and mapping["direct_dois"] == ([doi] if doi else [])
        and field == record["record_pointer"] + "/External links/culture collection no."
        and numbered_item(item, record["record_pointer"]),
        "Collection field or numbered item differs",
    )
    if doi:
        require(
            raw["own_reference_dois"] == [doi]
            and type(raw["ordinal"]) is int
            and raw["ordinal"] == ident[0],
            "Independent collection reference differs",
        )
        return field_reference(record, field, field.rsplit("/", 1)[0], item, doi)
    ref, parent = raw["ref_at_collection_owner"], raw["collection_parent"]
    require(
        type(ref) is int
        and type(parent["@id"]) is int
        and parent["@id"] == ref
        and not re.search(r"10\.[0-9]{4,9}/", parent["doi/url"], re.I)
        and record["record_pointer"] == "/" + str(raw["raw_index"])
        and all(r["reference_id"] != ref for r in raw["typed_reference_entries"]),
        "Catalogue item has a DOI or wrong owner",
    )
    sibling = raw["same_item_bibliography"]
    require(
        raw_path and report["raw_bacdive_sha256"] == RAW_SHA,
        "Frozen native reference authority is required",
    )
    verify_catalogue_position(iter_records(raw_path), raw["raw_index"], item, ref, parent)
    (mention,) = [
        r
        for r in record["doi_occurrences"]
        if r["role"] == "bibliography_doi" and r["normalized_doi"] == sibling["DOI"].lower()
    ]
    return dict(
        field_pointer=field,
        immediate_reference_id=str(ref),
        immediate_reference_item=item,
        direct_article_dois=[],
        sibling_bibliography_doi=mention["normalized_doi"],
        sibling_bibliography_pointer=mention["pointer"],
    )


def numbered_panel(report, trace, release_citations, ident):
    (row,) = trace["cases"]
    require(
        type(row["ordinal"]) is int and (row["ordinal"], row["row_sha256"]) == (ident[0], ident[2]),
        "Retained case identity differs",
    )
    native = row["strain_source"]
    (observed,) = native["same_compound_contexts"]
    ref = native["field_reference_id"]
    require(
        type(ref) is int
        and type(observed["@ref"]) is int
        and observed["@ref"] == ref
        and type(observed["index"]) is int
        and observed["index"] >= 0,
        "Numbered field position differs",
    )
    (entry,) = [r for r in native["reference_dois"] if type(r["id"]) is int and r["id"] == ref]
    record = single_record(report)
    base = record["record_pointer"]
    require(
        type(native["raw_record_index"]) is int
        and base == "/" + str(native["raw_record_index"])
        and type(entry["index"]) is int
        and entry["index"] >= 0,
        "Numbered record or item differs",
    )
    owner = f"{base}/Physiology and metabolism/metabolite utilization/{observed['index']}"
    item = f"{base}/Reference/{entry['index']}"
    paper = native["field_article"]
    require(
        entry["doi"] == paper["doi"] == paper["indexed_abstract"]["doi"]
        and paper["pmid"] == paper["indexed_abstract"]["pmid"]
        and any(
            r["field"] == "publications" and r["kind"] == "doi" and r["key"] == entry["doi"]
            for r in release_citations
        ),
        "Released or numbered article differs",
    )
    result = field_reference(record, owner, owner, item, entry["doi"])
    require(
        result["immediate_reference_id"] == str(ref),
        "Retained and ordinary numbered identities differ",
    )
    return {**result, "binding_scope": "panel", "field_pmid": paper["pmid"]}


def category(report, index, ident):
    (row,) = index["rows"]
    same_original(row, ident)
    (cell,) = row["matching_raw_cells"]
    record = single_record(report)
    (metadata,) = index["records"].values()
    require(
        cell["field_pointer"].startswith(record["record_pointer"] + "/")
        and cell["reference_bindings"]
        == row["qualified_field_pmids"]
        == row["qualified_field_dois"]
        == []
        and type(metadata["record_index"]) is int
        and "/" + str(metadata["record_index"]) == record["record_pointer"],
        "Category location or immediate reference result differs",
    )
    refs = [
        v["reference_id"]
        for r in metadata["sibling_isolation_references"]
        for v in r["reference_bindings"]
    ]
    return dict(
        field_pointer=cell["field_pointer"],
        immediate_reference_ids=[],
        direct_article_dois=[],
        sibling_reference_ids=refs,
    )


def prego(report, lineage, med, ident):
    row = lineage.get("release", lineage)
    same_original(row, ident)
    (pmid,) = row["source_pmids"]
    if "article" in med:
        paper = med["article"]
    else:
        (paper,) = [r for r in med["observations"].values() if r["pmid"] == pmid]
    require(
        pmid == paper["pmid"]
        and re.fullmatch(r"[1-9][0-9]*", pmid)
        and paper["doi"]
        and row["standard_publications_cell"] == ""
        and report["record_resolution"] == "no_explicit_locator",
        "Native publication pointer or retained MED citation differs",
    )
    return dict(
        native_pmid=pmid,
        same_pmid_external_med_doi=paper["doi"],
        same_pmid_pmcid=paper["pmcid"],
        retained_bacdive_med_dois=row["registered_bacdive_med_pairs"][pmid],
        release_publications="",
        direct_article_dois=[],
    )


def endpoint_pmids(mapping, nodes):
    producer = mapping["producer_fields"]
    target = "NCBITaxon:" + mapping["normalized_ncbi_taxid"]
    require(
        target == producer["object"]
        and nodes["matches_by_id"].keys() == {producer["subject"], target},
        "Endpoint identifiers differ from the producer",
    )
    (node,) = nodes["matches_by_id"][target]
    raw = node["row_text"].encode()
    cells = raw.decode().rstrip("\r\n").split("\t")
    require(
        type(node["byte_length"]) is int
        and node["byte_length"] == len(raw)
        and hashlib.sha256(raw).hexdigest() == node["row_sha256"]
        and len(cells) == 13
        and cells[0] == target == node["fields"]["id"]
        and cells[4] == node["fields"]["xref"],
        "Endpoint's original node fields or bytes differ",
    )
    return sorted(
        v.split(":", 1)[1] for v in cells[4].split("|") if re.fullmatch(r"PMID:[1-9][0-9]*", v)
    )


def gtdb(report, mapping, mentions, nodes, ident):
    same_original(mapping["release"], ident)
    require(
        report["record_resolution"] == "no_explicit_locator"
        and mapping["producer_fields"]["publications"] == "",
        "Taxonomy production source has a different citation",
    )
    mentions = [
        {k: r[k] for k in ("pointer", "reference_id", "role", "normalized_doi")} for r in mentions
    ]
    pmids = endpoint_pmids(mapping, nodes)
    require(
        len(pmids) == 1 and any(r["role"] == "bibliography_doi" for r in mentions),
        "Expected endpoint PMID and separate context record",
    )
    return dict(
        endpoint_pmids=pmids,
        contextual_bacdive_dois=mentions,
        producer_publications="",
        direct_article_dois=[],
    )


def citation_roles(route, report, ident, release_citations, read, raw_path):
    def obj(name):
        return json.loads(read(name))

    if route == "compiler":
        return compiler_evidence(report, ident, read)
    if route == "deposit":
        role = deposit(report, obj("field_map"), obj("raw"), ident, raw_path)
    elif route == "panel":
        role = numbered_panel(report, obj("trace"), release_citations, ident)
    elif route == "category":
        role = category(report, obj("category"), ident)
    elif route == "prego":
        role = prego(report, obj("lineage"), obj("med"), ident)
    elif route == "gtdb":
        role = gtdb(report, obj("mapping"), obj("mentions"), obj("nodes"), ident)
    else:
        raise ValueError("Unsupported citation route")
    return role, {}
