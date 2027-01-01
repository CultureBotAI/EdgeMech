"""Regression tests for reusing Figshare article identities on additional originals."""

import hashlib
import runpy
from pathlib import Path

import duckdb
import pytest

MODULE = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/compiled_article_citations_20261214.py"
)
helper = runpy.run_path(str(MODULE))
article = helper["article"]
citation_roles = helper["citation_roles"]
ORIGINAL = {"ordinal": "91", "occurrence_id": "occ", "row_sha256": "hash", "dataset_row": ""}
KEY = (91, "occ", "hash")


def test_reader_uses_the_bytes_it_verified(tmp_path):
    source = tmp_path / "source.tsv"
    source.write_bytes(b"verified\n")
    pins = {source.name: hashlib.sha256(source.read_bytes()).hexdigest()}
    with helper["verified_sources"](tmp_path, pins) as snapshot:
        replacement = tmp_path / "new.tsv"
        replacement.write_bytes(b"changed\n")
        replacement.replace(source)
        assert (snapshot / source.name).read_bytes() == b"verified\n"
    assert not snapshot.exists()
    with pytest.raises(ValueError, match="checksum mismatch"):
        with helper["verified_sources"](tmp_path, pins):
            pytest.fail("Reader received an unverified source")


def test_by_work_preserves_each_role(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    header = (
        "ordinal dataset_row dataset_citation_work independently_identified_article_work "
        "candidate_only citation_native_lines citation_prior_compiler_routes citation_field_qualified "
        "identified_native_lines identified_prior_compiler_routes identified_field_qualified"
    )
    data = [
        header.split(),
        ["1", "10", "b", "a", "", "", "compiler", "0", "21", "", "0"],
        ["2", "11", "a", "a", "", "22", "", "0", "22", "", "0"],
        ["3", "12", "", "", "a", "", "", "", "", "", ""],
    ]
    (tmp_path / "originals.tsv").write_text("".join("\t".join(r) + "\n" for r in data))
    sql = MODULE.with_name("summarize_compiled_article_citations_20261214.sql").read_text()
    with duckdb.connect() as db:
        assert db.execute(sql).fetchall() == [
            ("a", 2, 2, 1, 1, 0, 0, 2, 2, 0, 0, 1),
            ("b", 1, 1, 1, 0, 1, 0, 0, 0, 0, 0, 0),
        ]


def test_published_miscitation_routes_to_its_own_work():
    known = {"work-b": "work-b", "work-a": "work-a"}
    assert citation_roles("Work-B", "different_article_printed", "work-a", known, known.get) == (
        "work-b",
        "work-b",
    )
    assert citation_roles(
        "DOI", "article_identified_by_page_strain_and_sister_row", "work-a", known, known.get
    ) == ("", "work-a")
    assert citation_roles(
        "NA", "type_paper_and_sibling_lead_page_conflicts", "", known, known.get
    ) == ("", "")
    with pytest.raises(ValueError, match="distinct registered articles"):
        citation_roles("work-b", "different_article_printed", "work-b", known, known.get)


def test_additional_original_uses_deposited_row_and_keeps_wrong_literal():
    followup = {KEY: {"dataset_row": "5", "secondary_article_cell": "work-B"}}
    archive = {
        "5": {
            "original_article_cell": "work-B",
            "result": "different_article_printed",
            "validated_publication_doi": "work-A",
        }
    }
    assert article(ORIGINAL, followup, archive, {}, {}) == (
        "additional_on_previous_row",
        "5",
        "work-B",
        "different_article_printed",
        "work-A",
        "",
    )
    followup[KEY]["secondary_article_cell"] = "work-C"
    with pytest.raises(ValueError, match="cell mismatch"):
        article(ORIGINAL, followup, archive, {}, {})


def test_conflicting_placeholder_is_only_a_candidate():
    followup = {KEY: {"dataset_row": "64", "secondary_article_cell": "NA"}}
    added = {
        KEY: {"dataset_row": "64", "source_cell": "NA", "type_work": "work-A", "cited_work": ""}
    }
    held = {
        "64": {
            "originals": "91,92",
            "article_doi": "work-A",
            "deposited_article_cell": "NA",
            "interpretation": "type_paper_and_sibling_lead_page_conflicts",
        }
    }
    assert article(ORIGINAL, followup, {}, added, held)[-2:] == ("", "work-A")
    held["64"]["interpretation"] = "pending"
    with pytest.raises(ValueError, match="Unsupported"):
        article(ORIGINAL, followup, {}, added, held)
    held["64"]["originals"] = "910"
    with pytest.raises(ValueError, match="Different correction scope"):
        article(ORIGINAL, followup, {}, added, held)


@pytest.mark.parametrize(
    "changed_column", ["citation_field_qualified", "linkage", "field_pointers"]
)
def test_accession_verifier_rejects_an_extra_change_in_an_accepted_row(monkeypatch, changed_column):
    monkeypatch.syspath_prepend(str(MODULE.parent))
    verifier = runpy.run_path(
        str(MODULE.with_name("verify_compiled_accession_worksheet_20261214.py"))
    )
    evidence = {
        "dataset_row": "4",
        "dataset_16s_accession": "AX12",
        "corroborated_deposits": "D4|K7",
        "additional_field_comparison": "agrees",
        "deposited_article_cell": "work-a",
        "dataset_citation_work": "work-a",
        "independently_identified_article_work": "work-a",
        "citation_native_lines": "100",
        "citation_prior_compiler_routes": "prior",
        "citation_field_qualified": "0",
    }
    old = {**ORIGINAL, "linkage": "row_unresolved", "field_pointers": "/source"}
    for col in verifier["expected_row"](old, evidence):
        old.setdefault(col, "")
    current = verifier["expected_row"](old, evidence)
    verifier["verify_rows"]([old], [current], {KEY: evidence})
    current[changed_column] = "1" if changed_column == "citation_field_qualified" else "unconfirmed"
    with pytest.raises(ValueError, match="Unexpected original or changed column"):
        verifier["verify_rows"]([old], [current], {KEY: evidence})


def test_accession_verifier_rejects_changed_reference_database(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(MODULE.parent))
    verifier = runpy.run_path(
        str(MODULE.with_name("verify_compiled_accession_worksheet_20261214.py"))
    )
    physical = tmp_path / verifier["PHYSICAL"]
    physical.parent.mkdir(parents=True)
    physical.write_bytes(b"earlier physical database")
    monkeypatch.setitem(
        verifier["coverage"].__globals__,
        "SOURCE_PINS",
        {
            verifier["PHYSICAL"]: hashlib.sha256(b"issued physical database").hexdigest(),
        },
    )
    with pytest.raises(ValueError, match="Source checksum mismatch"):
        verifier["coverage"](tmp_path / "issued" / "originals.tsv")
