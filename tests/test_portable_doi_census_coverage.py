"""Verify review populations, citation routes and the direct-work alias independently."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import join_portable_doi_census_20261211 as coverage  # noqa: E402
from join_portable_doi_census_20261211 import case_links, case_records, encode_table  # noqa: E402


def test_direct_binding_counts_follow_the_pinned_case_index():
    rows = b"1\tfirst\twork\n2\talias\twork\n"
    counts = {"direct_originals": "2", "field_bindings": "2", "literal_doi_keys": "2", "acquisition_works": "1"}
    assert coverage.read_bindings(rows, counts, {1, 2}) == [(1, "first", "work"), (2, "alias", "work")]
    for field in counts:
        with pytest.raises(ValueError, match="binding table"):
            coverage.read_bindings(rows, {**counts, field: "9"}, {1, 2})
    with pytest.raises(ValueError, match="binding table"):
        coverage.read_bindings(rows, counts, {1})
    with pytest.raises(ValueError, match="binding table"):
        coverage.read_bindings(rows + b"2\talias\twork\n", {**counts, "field_bindings": "3"}, {1, 2})


def case(ordinal, cohort, numbered=(), bibliography=(), released=()):
    return {"ordinal": ordinal, "census_role": cohort,
            "distinct_normalized_keys_by_role": {"reference_doi": numbered, "bibliography_doi": bibliography,
                                                 "record_doi": ["version"]},
            "release_literal_identifiers": released}


def test_one_original_can_supply_multiple_distinct_routes():
    entries = [
        case(1, "authored_and_historical", ["work"], ["work"]),
        case(2, "historical_only", ["work", "work"]),
        case(3, "reported_only", released=[{"kind": "doi", "field": "publications", "key": "work"},
                                           {"kind": "pmid", "field": "publications", "key": "123"}]),
        case(4, "authored", ["context"], released=[{"kind": "doi", "field": "source_citation", "key": "context"}]),
    ]
    counts = case_links(entries, [(1, "literal", "work")])
    assert set(counts) == {"context", "literal", "work"}
    assert counts["work"] == {"authored_any_saved_link": 1, "authored_numbered": 1, "authored_bibliography": 1,
                              "historical_only_any_saved_link": 1, "historical_only_numbered": 1,
                              "reported_only_any_saved_link": 1, "reported_only_release_publications": 1,
                              "direct_field_work": 1}
    assert counts["literal"] == {"authored_any_saved_link": 1, "direct_field_literal": 1}
    assert counts["context"] == {"authored_any_saved_link": 1, "authored_numbered": 1}
    assert case_links(entries, [(1, "literal", "work")], "work") == {"work": counts["work"]}
    row = encode_table(["unlinked"], counts).decode().splitlines()[1].split("\t")
    assert row[0] == "unlinked" and set(row[1:]) == {"0"}


@pytest.mark.parametrize("ordinal", [2, 5])
def test_direct_binding_requires_an_enrolled_authored_case(ordinal):
    with pytest.raises(ValueError, match="authored census"):
        case_links([case(2, "historical_only")], [(ordinal, "key", "key")])


def test_external_context_is_counted_once_with_its_own_route():
    extra = {1: {("context", "record_numbered_title"), ("context", "record_pmid_only_bibliography")},
             2: {("context", "release_publications_attributed_pmid")}}
    result = case_links([case(1, "authored", ["context"]), case(2, "historical_only")], [], extra_routes=extra)
    assert result["context"] == {"authored_any_saved_link": 1, "authored_numbered": 1,
                                 "authored_record_numbered_title": 1, "authored_record_pmid_only_bibliography": 1,
                                 "historical_only_release_publications_attributed_pmid": 1,
                                 "historical_only_any_saved_link": 1}


def test_only_bound_record_locators_enter_external_join():
    assert case_records({"strains": [{"records": [{"record_pointer": "/11"}]}]}) == {"/11"}
    compact = {"field_bindings": [], "raw_mentions": [{"pointer": "/12/Reference/0"}, {"pointer": "/record/34"}]}
    assert case_records(compact) == {"/12"}
    with pytest.raises(ValueError, match="Unrecognized"):
        case_records({"identifiers": [12]})


def test_pilot_and_damaged_control_only_open_one_case(monkeypatch, tmp_path):
    control = case(3274299, "historical_only")
    other = case(6606297, "authored", [coverage.CONTROL], [coverage.CONTROL])
    inputs = ([coverage.CONTROL, coverage.EXTERNAL_CONTROL], [other, control], [], {}, {})
    monkeypatch.setattr(coverage, "data_inputs", lambda root, snapshot: inputs)
    opened = []

    def track(root, entries, external, pmids):
        opened.extend(entry["ordinal"] for entry in entries)
        return {3274299: {(coverage.EXTERNAL_CONTROL, "record_pmid_only_bibliography")}}

    monkeypatch.setattr(coverage, "reported_external_routes", track)
    coverage.run(tmp_path, tmp_path, "pilot")
    assert opened == [3274299] and (tmp_path / "pilot.tsv").stat().st_size > 0
    (tmp_path / "pilot.tsv").write_text("invalid\n")
    opened.clear()
    with pytest.raises(ValueError, match="Persisted DOI pilot differs"):
        coverage.run(tmp_path, tmp_path, "full")
    assert opened == [3274299]


def test_registry_object_doi_alone_cannot_supply_an_article():
    row = {"v5_confirmed_doi": "", "v6_confirmed_doi": "work", "registration_doi_as_reported": "work",
           "registry_agency": "jalc", "registered_object_role": "indexed_article_version_of_record",
           "indexed_work_identity": "same_indexed_article", "primary_edition_status": "verified"}
    assert coverage.confirmed_work(row, "v6_confirmed_doi") == "work"
    for changed in ({"registered_object_role": "distinct_degree_thesis_with_matching_title"},
                    {"registry_agency": "datacite"}, {"registration_doi_as_reported": "other"},
                    {"v5_confirmed_doi": "prior"}):
        with pytest.raises(ValueError, match="Unsupported change"):
            coverage.confirmed_work({**row, **changed}, "v6_confirmed_doi")


def test_journal_assignment_preserves_prior_edition_and_named_pmid():
    row = {"v5_confirmed_doi": "", "v6_confirmed_doi": "", "v7_confirmed_doi": "new",
           "openalex_candidate_doi": "new", "openalex_status": "same_work_doi", "native_role": "bibliography",
           "journal_identifier_role": "publisher_article_identifier_verified", "pmid": "42",
           "journal_pubmed_pointer": "/result/42"}
    assert coverage.confirmed_work(row, "v7_confirmed_doi") == "new"
    for altered in ({"journal_pubmed_pointer": "/result/24"}, {"journal_identifier_role": "repository"},
                    {"native_role": "reference"}, {"openalex_candidate_doi": "other"},
                    {"v5_confirmed_doi": "prior", "v6_confirmed_doi": "prior"}):
        with pytest.raises(ValueError):
            coverage.confirmed_work(row | altered, "v7_confirmed_doi")
    legacy = {"v5_confirmed_doi": "prior", "v6_confirmed_doi": "prior", "v7_confirmed_doi": "prior"}
    assert coverage.confirmed_work(legacy, "v7_confirmed_doi") == "prior"


def test_pinned_input_and_case_report_must_resolve_inside_root(tmp_path):
    root = tmp_path / "evidence"
    root.mkdir()
    payload = b"{}"
    sha = hashlib.sha256(payload).hexdigest()
    external = tmp_path / "other.json"
    external.write_bytes(payload)
    link = root / "data.json"
    link.symlink_to(external)
    with pytest.raises(ValueError, match="outside evidence root"):
        coverage.checked_source(root, (link.name, sha))
    with pytest.raises(ValueError, match="outside evidence root"):
        coverage.reported_external_routes(root, [{"report_path": link.name, "report_sha256": sha}], {}, {})
    resident = root / "copy.json"
    resident.write_bytes(payload)
    assert coverage.checked_source(root, (resident.name, sha)) == payload


def test_separate_serial_decision_binds_each_item_and_the_new_work():
    role = "externally_attributed_journal_article_doi"
    decision = {"source_role": role, "native_source_role": "bibliography", "native_field": "Pubmed-ID",
                "pmid": "8", "confirmed_doi": "registered", "native_items": [{"pointer": "/a"}, {"pointer": "/b"}],
                "evidence": [{"source": "NCBI PubMed ESummary", "nlm_journal_id": "001"},
                             {"source": "Europe PMC CORE, same-journal control", "nlm_journal_id": "001"},
                             {"source": "Crossref", "doi": "Registered", "type": "journal-article"},
                             {"source": "OpenAlex", "pmid": "8", "doi": "registered"}]}
    blob = json.dumps(decision).encode()
    sha = hashlib.sha256(blob).hexdigest()
    item = dict(v7_confirmed_doi="", v8_confirmed_doi="registered", pmid="8", native_role="bibliography",
                openalex_status="same_work_doi", openalex_candidate_doi="registered", registered_doi_spelling="Registered",
                serial_corroborated_role=role, journal_nlm_id="001", serial_source_receipt_sha256=sha)
    lookup = [dict(doi="registered", serial_corroborated_pmid="8", serial_corroborated_bibliography_items="2")]
    later = {"/a": dict(item), "/b": dict(item), "/c": dict(v7_confirmed_doi="old", v8_confirmed_doi="old")}
    assert coverage.serial_assignments(blob, later, lookup, sha) == {"/a": "registered", "/b": "registered"}
    for delta in ({"v7_confirmed_doi": "old"}, {"pmid": "9"}, {"native_role": "reference"},
                  {"serial_source_receipt_sha256": "0" * 64}, {"journal_nlm_id": "other"},
                  {"registered_doi_spelling": "other"}):
        with pytest.raises(ValueError):
            coverage.serial_assignments(blob, later | {"/a": item | delta}, lookup, sha)
    with pytest.raises(ValueError, match="population"):
        coverage.serial_assignments(blob, later | {"/c": item}, lookup, sha)
    with pytest.raises(ValueError, match="portable serial work"):
        coverage.serial_assignments(blob, later, [lookup[0] | {"serial_corroborated_bibliography_items": "1"}], sha)
    for replacement in ({"type": "posted-content"}, {}):
        decision["evidence"][2] = {"source": "Crossref", "doi": "Registered", **replacement}
        altered = json.dumps(decision).encode()
        altered_sha = hashlib.sha256(altered).hexdigest()
        same_source = {p: r | {"serial_source_receipt_sha256": altered_sha} for p, r in later.items()}
        with pytest.raises(ValueError, match="journal article"):
            coverage.serial_assignments(altered, same_source, lookup, altered_sha)


def test_new_version_binds_each_article_to_its_saved_bibliography_position():
    uid, key = "70001", "10.1000/one"
    ptr, record = "/123/External links/literature/1", "/123"
    role = "externally_attributed_journal_article_doi"
    d = dict(pmid=uid, doi=key, registered_doi=key, schema="annales-work-identity/v1", source_role=role,
             native_pointer=ptr, record_pointer=record, pubmed_sha256="a" * 64, crossref_sha256="b" * 64,
             publisher_evidence_sha256="c" * 64)
    item = dict(pmid=uid, native_role="bibliography", record_pointer=record, v8_confirmed_doi="",
                v9_confirmed_doi=key, annales_registered_doi=key, annales_role=role, annales_decision_sha256="d" * 64,
                annales_publisher_evidence_sha256="c" * 64, annales_crossref_sha256="b" * 64, evidence_sha256="b" * 64,
                pubmed_response_sha256="a" * 64)
    work = dict(annales_pmid=uid, doi=key, annales_decision_sha256="d" * 64, annales_bibliography_items="1")
    decisions = {uid: ("d" * 64, json.dumps(d).encode())}
    assert coverage.annales_assignments(decisions, {ptr: item}, [work]) == {ptr: key}
    for delta in [{"pmid": "8"}, {"annales_publisher_evidence_sha256": "x"}, {"record_pointer": "/12"}]:
        with pytest.raises(ValueError):
            coverage.annales_assignments(decisions, {ptr: item | delta}, [work])
    with pytest.raises(ValueError):
        coverage.annales_assignments(decisions, {ptr: item, "/12/External links/literature": item}, [work])

    for key, field in [("pubmed_sha256", "pubmed_response_sha256"),
                       ("publisher_evidence_sha256", "annales_publisher_evidence_sha256"),
                       ("crossref_sha256", "annales_crossref_sha256")]:
        altered = item | {field: ""}
        if key == "crossref_sha256":
            altered["evidence_sha256"] = ""
        with pytest.raises(ValueError, match="evidence digest"):
            coverage.annales_assignments({uid: ("d" * 64, json.dumps(d | {key: ""}).encode())}, {ptr: altered}, [work])
