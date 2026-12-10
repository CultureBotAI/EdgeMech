"""Catalogue URL provenance, literal ownership, multiplicity and occurrence-level counting."""

import importlib
import json
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("verify_signed_field_catalogue_links_20261210")


def test_source_url_and_label(audit):
    url = f"https://{audit.SOURCE_HOST}/fiche_catalogue.xhtml?crbip=CIP%201.23"
    label = "Collection of Institut Pasteur (CIP 1.23)"
    assert audit.citation(url, label) == ("accession_in_url_and_label", "CIP 1.23")
    assert audit.citation(url, label.replace("1.23", "123"))[0] == "citation_url_label_disagree"
    assert audit.citation(url.replace(audit.SOURCE_HOST, "unrelated.example"), label)[0] == "other_source_url"
    assert audit.citation(url + "&crbip=CIP%204", label)[0] == "unsupported_catalogue_url"
    assert audit.citation(url, None)[0] == "missing_or_unrecognized_catalogue_label"
    assert audit.citation(audit.GENERIC, None) == ("generic_kctc_url", None)
    assert audit.citation(None, None) == ("no_source_url", None)


@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as con:
        con.executescript("CREATE TABLE records(record_index INTEGER, projection TEXT);"
                          "CREATE TABLE tokens(encoded TEXT, record_index INTEGER);")
        for i, field in enumerate(["OTHER 2,, CIP 12", "CIP 12", "CIP:12"]):
            payload = {"General": {"BacDive-ID": i+1}, "External links": {"culture collection no.": field}}
            con.execute("INSERT INTO records VALUES (?, ?)", (i, json.dumps(payload)))
            con.execute("INSERT INTO tokens VALUES (?, ?)", ("CIP-12", i))
        yield con


def test_ambiguous_index_key_needs_raw_literal(audit, db):
    result = audit.compare_deposit(db, 0, 1, "CIP 12")
    assert result["status"] == "same_record_shared_accession"
    assert result["matching_deposit_fields"] == [["/0/External links/culture collection no.", 2]]
    assert result["other_literal_records"] == 1
    assert audit.compare_deposit(db, 2, 3, "CIP 12")["status"] == "accession_only_on_other_record"
    assert audit.compare_deposit(db, 0, 1, "CIP 0012")["status"] == "accession_not_found"


def test_guard_record_owner_and_candidate_index(audit, db):
    with pytest.raises(ValueError, match="different BacDive identity"):
        audit.compare_deposit(db, 0, 9, "CIP 12")
    db.execute("DELETE FROM tokens WHERE record_index=0")
    with pytest.raises(ValueError, match="omitted"):
        audit.compare_deposit(db, 0, 1, "CIP 12")


def test_occurrence_counts_deduplicate_mixed_source_links(audit):
    rows = [
        {"sign": "positive", "links": [{"status": "same_record_unique_accession"},
                                       {"status": "same_record_unique_accession"}, {"status": "generic_kctc_url"}]},
        {"sign": "negative", "links": [{"status": "accession_only_on_other_record"}]},
    ]
    result = audit.summarize(rows)
    assert result["distinct_occurrences"] == {"with_literal_same_record_link": 1, "without_literal_same_record_link": 1}
    assert result["reference_bindings"]["same_record_unique_accession"] == 2
    assert result["by_sign"]["negative"] == {"without_literal_same_record_link": 1}
