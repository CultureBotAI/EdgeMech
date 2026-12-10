"""Check literal DOI roles, publisher aliases, and cross-paper PMID handling."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_occurrence_doi_identities_20261210 as audit  # noqa: E402
from bacdive_private_report_20261210 import publish  # noqa: E402


@pytest.mark.parametrize("route", ["release", "bactotraits_native"])
def test_annotate_only_typed_raw_fields(route):
    mentions = [
        {"role": role, "normalized_doi": "10.1234/item", "pointer": f"/0/{index}"}
        for index, role in enumerate(("reference_doi", "bibliography_doi", "record_doi", "text_candidate"))
    ]
    record = {"doi_occurrences": mentions, "malformed_source_doi_leads": [{"raw_value": "10.1234/"}]}
    report = {"scope_disposition": "eligible", "strains": [{"bacdive_id": 1, "records": [record]}]}
    if route == "bactotraits_native":
        report[route] = {"strains": report["strains"]}
        report["strains"] = []
    audit.attach_identities(report, {"10.1234/item": {"identification": "straininfo_scheme_only"}}, {})
    assert [mention.get("identity") for mention in mentions] == [
        {"basis": "straininfo_scheme_only", "dataset_doi": "10.1234/item"},
        {"basis": "straininfo_scheme_only", "dataset_doi": "10.1234/item"},
        None, None,
    ]
    assert record["malformed_source_doi_leads"] == [{"raw_value": "10.1234/"}]
    with pytest.raises(ValueError, match="eligible"):
        audit.attach_identities({"scope_disposition": "excluded_ontology_tuple"}, {}, {})


def test_acquisition_alias_belongs_to_one_source_item():
    mention = {"normalized_doi": "10.1234/short", "pointer": "/0/Reference/1/DOI",
               "role": "reference_doi", "reference_id": "45"}
    identifiers = {"10.1234/short": {
        "identification": "external_citation_identity_only",
        "external_citation_identity": {"raw_items": [{"bacdive_id": 1, "doi_pointer": mention["pointer"]}],
                                       "raw_reference_id": 45, "indexed_doi": "10.1234/full", "indexed_pmid": "100"},
    }}
    assert audit.citation_identity(1, mention, identifiers, {})["acquisition_doi"] == "10.1234/full"
    for sid, item in [(2, mention), (1, dict(mention, pointer="/0/Reference/2/DOI")),
                      (1, dict(mention, role="bibliography_doi")), (1, dict(mention, reference_id="46"))]:
        with pytest.raises(ValueError, match="raw citation item"):
            audit.citation_identity(sid, item, identifiers, {})


@pytest.mark.parametrize("status,deleted,interchangeable",
                         [("DOI_DIFFERS", False, None), ("PMID_NOT_RETURNED", True, None),
                          ("PMID_NOT_RETURNED", False, "42")])
def test_exception_retains_verified_doi(status, deleted, interchangeable):
    doi = "10.1234/paper"
    identifiers = {doi: {"identification": "med_no_exact_doi_confirmation",
                         "pairs": [{"raw_pmid": "42", "status": status}]}}
    findings = {doi: {"raw_doi": doi, "raw_pmid": "42", "europe_pmc_med_status": status, "in_deleted_pmid_list": deleted,
                      "acquisition_identifiers": {"doi": doi, "interchangeable_pmid": interchangeable}}}
    identity = audit.citation_identity(1, {"normalized_doi": doi}, identifiers, findings)
    assert identity["acquisition_doi"] == doi
    check = identity["doi_level_pmid_check"]
    assert (check["listed_deleted"], check["interchangeable_pmid"]) == (deleted, interchangeable)
    findings[doi]["acquisition_identifiers"]["doi"] = "10.1234/different"
    with pytest.raises(ValueError, match="Exception differs"):
        audit.citation_identity(1, {"normalized_doi": doi}, identifiers, findings)


def test_failed_join_preserves_report_for_retry():
    mentions = [{"role": "reference_doi", "normalized_doi": doi} for doi in ("10.1/known", "10.1/missing")]
    report = {"scope_disposition": "eligible", "strains": [{"bacdive_id": 1, "records": [{"doi_occurrences": mentions}]}]}
    with pytest.raises(KeyError):
        audit.attach_identities(report, {"10.1/known": {"identification": "med_exact"}}, {})
    assert all("identity" not in mention for mention in mentions)
    assert "doi_identity_sources" not in report


def test_altered_identity_report_refused(tmp_path):
    wrong = tmp_path / "changed.json"
    wrong.write_bytes(b"{}")
    with pytest.raises(ValueError, match="source"):
        audit.load_identities(wrong, wrong)


def test_private_lookup_replay(tmp_path):
    target = tmp_path / "lookup.json"
    publish(target, b"abc", allow_identical=True)
    original = target.stat()
    publish(target, b"abc", allow_identical=True)
    assert target.stat().st_ino == original.st_ino
    with pytest.raises(ValueError, match="differs"):
        publish(target, b"different", allow_identical=True)
    target.chmod(0o644)
    with pytest.raises(ValueError, match="mode-0600"):
        publish(target, b"abc", allow_identical=True)
    assert target.read_bytes() == b"abc" and target.stat().st_mode & 0o777 == 0o644
