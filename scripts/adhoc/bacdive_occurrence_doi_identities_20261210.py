"""Attach the frozen DOI census (#688) and PMID dispositions (#702) to a #324 edge lookup.

Inputs are the verified native occurrence report and the two private source reports.
The result adds acquisition metadata to typed citations at their original field pointers.
"""

import gzip
import json

from prepare_bacdive_citation_20261208 import digest

DOI_CENSUS = "eaa85dc0e3b38793ea7da768d90a0089c6b571d3051cbf688b7f612eb2faf085"
PMID_DISPOSITIONS = "d4cb0dd3582517362d29d3f3f07c10fc9b32133e240446c4c15b969d02d67300"
SOURCE_INDEX = "f255e8b2f05a49797a3facbd02cf64e489446c1cad2ef346f300b0f09e9794d8"
TYPED_ROLES = {"reference_doi", "bibliography_doi"}


def load_identities(census_path, dispositions_path):
    """Check and decode both source files once per reviewer session."""
    census_bytes = census_path.read_bytes()
    disposition_bytes = dispositions_path.read_bytes()
    if digest(census_bytes) != DOI_CENSUS or digest(disposition_bytes) != PMID_DISPOSITIONS:
        raise ValueError("DOI census or PMID dispositions differ from the reviewed source")
    census = json.loads(gzip.decompress(census_bytes))
    findings = json.loads(disposition_bytes)["findings"]
    return census["literal_dois"], {row["raw_doi"]: row for row in findings}


def load_source_index(path):
    """Read the verified #816 final index once for a lookup session."""
    data = path.read_bytes()
    if digest(data) != SOURCE_INDEX:
        raise ValueError("Citation source index differs from the verified final export")
    return json.loads(gzip.decompress(data))


def citation_identity(strain_id, mention, identifiers, exceptions):
    """Resolve a typed mention; an external substitution requires an exact source item."""
    doi = mention["normalized_doi"]
    entry = identifiers[doi]
    basis = entry["identification"]
    if basis == "external_citation_identity_only":
        alias = entry["external_citation_identity"]
        item = {"bacdive_id": strain_id, "doi_pointer": mention["pointer"]}
        if (item not in alias["raw_items"] or mention["role"] != "reference_doi"
                or str(mention["reference_id"]) != str(alias["raw_reference_id"])):
            raise ValueError("External acquisition DOI does not match the raw citation item")
        return {"basis": basis, "acquisition_doi": alias["indexed_doi"], "indexed_pmid": alias["indexed_pmid"]}
    if basis == "straininfo_scheme_only":
        return {"basis": basis, "dataset_doi": doi}
    if basis == "registry_exact":
        return {"basis": basis, "acquisition_doi": doi, "registry_type": entry["registry_type"]}
    if basis == "med_exact":
        return {"basis": basis, "acquisition_doi": doi}
    if basis != "med_no_exact_doi_confirmation":
        raise ValueError(f"Unexpected DOI identification: {basis}")
    # The pinned full census has one exceptional pair per affected DOI. The PMID
    # comparison describes the literal key, independent of the local field owner.
    finding = exceptions[doi]
    (pair,) = entry["pairs"]
    expected = (doi, doi, pair["raw_pmid"], pair["status"])
    observed = (finding["raw_doi"], finding["acquisition_identifiers"]["doi"],
                finding["raw_pmid"], finding["europe_pmc_med_status"])
    if observed != expected:
        raise ValueError("Exception differs from its DOI/PMID comparison")
    return {
        "basis": "registry_exact_after_med_exception",
        "acquisition_doi": finding["acquisition_identifiers"]["doi"],
        "doi_level_pmid_check": {
            "compared_pmid": finding["raw_pmid"],
            "interchangeable_pmid": finding["acquisition_identifiers"]["interchangeable_pmid"],
            "med_status": pair["status"],
            "listed_deleted": finding["in_deleted_pmid_list"],
        },
    }


def source_availability(doi, identity, row):
    """Project only citation-level availability metadata for a validated source item."""
    if row["work_doi"] != (identity.get("acquisition_doi") or identity.get("dataset_doi")):
        raise ValueError("Source index work differs from the verified raw-item identity")
    view = {
        "group": row["group"],
        "work_doi": row["work_doi"],
        "text_evidence": row["text_evidence"],
        "library": [{field: held[field] for field in (
            "host", "kind", "state", "matched_dois", "size_bytes", "record_sha256", "object_sha256"
        )} for held in row["library"]],
    }
    if row["group"] == "straininfo_dataset":
        view["registration"] = {field: row["registration"][field] for field in (
            "resource_type_general", "registered_url", "landing_id_matches"
        )}
    elif row["group"] == "historical_med_match":
        view["doi_level_med_pairs"] = [{field: pair[field] for field in (
            "pmid", "status", "abstract_sha256", "core_response_sha256"
        )} for pair in row["pairs"]]
    else:
        exception = row["exception"]
        if exception["literal"] != doi:
            raise ValueError("Source index exception belongs to another literal")
        view["access_status"] = exception["access_status"]
        if row["group"] == "historical_med_exception":
            view["doi_level_historical_med"] = {
                "pmid": exception["historical_pmid"], "status": exception["historical_status"]
            }
    return view


def attach_identities(report, identifiers, exceptions, *, source_index=None):
    """Annotate only typed citations. Keep all raw fields, links and provenance."""
    if report["scope_disposition"] != "eligible":
        raise ValueError("DOI preparation requires an eligible release occurrence")
    updates = []
    sources = {}
    strains = [*report["strains"], *report.get("bactotraits_native", {}).get("strains", [])]
    for strain in strains:
        for record in strain["records"]:
            for mention in record["doi_occurrences"]:
                if mention["role"] in TYPED_ROLES:
                    identity = citation_identity(strain["bacdive_id"], mention, identifiers, exceptions)
                    updates.append((mention, identity))
                    doi = mention["normalized_doi"]
                    if source_index is not None and doi not in sources:
                        sources[doi] = source_availability(doi, identity, source_index["rows"][doi])
    if source_index is not None:
        report["doi_source_availability"] = {
            "source_index_sha256": SOURCE_INDEX,
            "host_finished_utc": source_index["host_finished_utc"],
            "by_literal_doi": sources,
        }
    for mention, identity in updates:
        mention["identity"] = identity
    report["doi_identity_sources"] = {
        "literal_key_census_sha256": DOI_CENSUS,
        "pmid_dispositions_sha256": PMID_DISPOSITIONS,
    }
