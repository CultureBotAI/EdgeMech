"""Attach the frozen DOI census (#688) and PMID dispositions (#702) to a #324 edge lookup.

Inputs are the verified native occurrence report and the two private source reports.
The result adds acquisition metadata to typed citations at their original field pointers.
"""

import gzip
import json

from prepare_bacdive_citation_20261208 import digest

DOI_CENSUS = "eaa85dc0e3b38793ea7da768d90a0089c6b571d3051cbf688b7f612eb2faf085"
PMID_DISPOSITIONS = "d4cb0dd3582517362d29d3f3f07c10fc9b32133e240446c4c15b969d02d67300"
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


def attach_identities(report, identifiers, exceptions):
    """Annotate only typed citations. Keep all raw fields, links and provenance."""
    if report["scope_disposition"] != "eligible":
        raise ValueError("DOI preparation requires an eligible release occurrence")
    updates = []
    strains = [*report["strains"], *report.get("bactotraits_native", {}).get("strains", [])]
    for strain in strains:
        for record in strain["records"]:
            for mention in record["doi_occurrences"]:
                if mention["role"] in TYPED_ROLES:
                    identity = citation_identity(strain["bacdive_id"], mention, identifiers, exceptions)
                    updates.append((mention, identity))
    for mention, identity in updates:
        mention["identity"] = identity
    report["doi_identity_sources"] = {
        "literal_key_census_sha256": DOI_CENSUS,
        "pmid_dispositions_sha256": PMID_DISPOSITIONS,
    }
