"""Check location field/record boundaries, candidate multiplicity and strict pilot handling."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_location_field_citations_20261211 as reader  # noqa: E402


def test_direct_and_descriptive_identifiers_keep_their_owners():
    raw = {"Reference": [{"@id": 5, "pubmed": 123}, {"@id": 8, "pubmed": 234}],
           "External links": {"literature": [{"Pubmed-ID": "00345"}]},
           reader.SECTION: {reader.GROUP: [{"Cat1": "withheld", "@ref": 5}],
                            "isolation": [{"@ref": 8}]}}
    with sqlite3.connect(":memory:") as db:
        db.executescript("CREATE TABLE doi_occurrences(record_index, pointer, role, raw_token, "
                         "normalized_doi, reference_pointer); "
                         "INSERT INTO doi_occurrences VALUES(11,'/11/Reference/0/doi~1url','reference_doi',"
                         "'10.1/ABC','10.1/abc','/11/Reference/0');")
        found, context = reader.record_projection(raw, 11, {"match"}, lambda label: "match", db)
    result = reader.qualify(found["match"], [11], [[99, "sha"]], {11: context})
    assert result["qualified_field_dois"] == ["10.1/abc"]
    assert result["qualified_field_pmids"] == ["123"]
    assert context["citation_items"]["/11/Reference/0"]["dois"][0]["raw"] == "10.1/ABC"
    assert context["citation_items"]["/11/External links/literature/0"]["pmids"][0]["raw"] == "00345"
    assert context["sibling_isolation_references"][0]["reference_bindings"][0]["candidate_items"] == ["/11/Reference/1"]
    assert "withheld" not in json.dumps([found, context, result])


def test_duplicate_and_unresolved_candidates_are_explicit():
    groups = {"5": ["/r1", "/r0"], "6": ["/r3"]}
    bindings = reader.reference_bindings({"@ref": [5, 9, 6]}, groups)
    assert [b["candidate_items"] for b in bindings] == [["/r0", "/r1"], [], ["/r3"]]
    fields = [dict(parent_pointer="p", reference_bindings=bindings)]
    context = {1: {"citation_items": {"/r0": {"pmids": [{"normalized": "44"}]},
                                      "/r3": {"pmids": [{"normalized": "55"}]}}}}
    result = reader.qualify(fields, [1], [10], context)
    assert result["has_unresolved_reference"] and result["qualified_field_pmids"] == ["55"]
    for extra, indices, producer in (([dict(parent_pointer="q", reference_bindings=[])], [1], [10]),
                                     ([], [1, 2], [10]), ([], [1], [10, 11])):
        assert not reader.qualify(fields + extra, indices, producer, context)["qualified_field_pmids"]


def test_cells_on_same_parent_and_missing_parent_distinguished():
    fields = [dict(parent_pointer="same", reference_bindings=[]) for _ in range(3)]
    result = reader.qualify(fields, [1], [10], {1: {"citation_items": {}}})
    assert (result["candidate_cell_count"], result["parent_count"]) == (3, 1)
    assert reader.qualify([], [], [], {})["parent_count"] == 0


def test_unverified_pilot_refused_before_source_access(tmp_path, monkeypatch):
    bad = tmp_path / "pilot.json.gz"
    bad.write_bytes(b"changed")
    bad.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["check", "--root", "missing", "--kg", "missing", "--out", str(tmp_path), "--full"])
    with pytest.raises(ValueError, match="before population"):
        reader.main()


def test_finalizer_requires_same_complete_row_and_embedded_authority():
    old = dict(subject="old", object="record", primary_knowledge_source="source", original_subject="")
    fields = dict(original_id="old", canonical_id="new", authority="authority", authority_sha256="pin")
    entry = dict(fields, disposition="exact_replacement", source_file="edges.tsv", record_kind="edge",
                 replacement_chain=json.dumps(["old", "new"]))
    witness = dict(fields, column="subject", replacement_chain=["old", "new"])
    released = dict(old, subject="new", original_subject="old", go_reference_context=json.dumps([witness]))
    assert reader.matched_audit(entry, old, released)
    for altered in (dict(released, object="other"), dict(released, original_subject=""),
                    dict(released, go_reference_context=json.dumps([dict(witness, authority_sha256="wrong")])),
                    dict(released, go_reference_context=json.dumps([dict(witness, replacement_chain=["new"])]))):
        assert not reader.matched_audit(entry, old, altered)


def test_related_source_counts_do_not_credit_ambiguous_sibling():
    one = {"role": "reference_doi", "dois": [{"normalized": "10.1/a"}], "pmids": []}
    other = {"role": "bibliography_doi", "dois": [], "pmids": [{"normalized": "123"}]}
    contexts = {0: {"citation_items": {"p": one, "q": other}, "sibling_isolation_references": [
        {"reference_bindings": [{"candidate_items": ["p", "q"]}, {"candidate_items": ["p"]}]}]}}
    groups = reader.count_related_identifiers([{"record_indices": [0]}, {"record_indices": [0]}], contexts)
    assert groups["resolved_descriptive_sibling/dois"] == {"records": 1, "originals": 2}
    assert groups["bibliography_doi/pmids"] == {"records": 1, "originals": 2}
    assert "resolved_descriptive_sibling/pmids" not in groups
