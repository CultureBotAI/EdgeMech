"""Synthetic source-item and same-record-only controls for the bibliographic locator."""

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verify_retained_item_citation_20261211 as verifier
from verify_retained_item_citation_20261211 import catalogue_match, item_match


@pytest.fixture
def evidence():
    identity = {"record_id": 4, "record_position": 2, "source_path": ["source", 0]}
    preimage = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    target = "kgmicrobe.compound:bacdive_conflict_" + hashlib.sha256(preimage).hexdigest()
    row = dict(subject="example", predicate="relation", object=target, primary_knowledge_source="infores:bacdive",
               publications="doi:10.1234/example|https://bacdive.dsmz.de/strain/4")
    item = dict(identity, local_id=target, emitted=True, organism_id=row["subject"], predicate=row["predicate"],
                primary_knowledge_source=row["primary_knowledge_source"], item_publications="doi:10.1234/example",
                source_record={"@ref": 6})
    return row, item


def test_source_position_preimage_is_required(evidence):
    row, item = evidence
    raw = (json.dumps(item) + "\n").encode()
    assert item_match(row, "10.1234/example", raw) == (1, hashlib.sha256(raw).hexdigest(), item)
    item["source_path"][1] = 1
    with pytest.raises(ValueError, match="diagnostic"):
        item_match(row, "10.1234/example", json.dumps(item).encode())


@pytest.fixture
def catalogue():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE records(record_index, bacdive_id);
            CREATE TABLE field_reference_links(record_index, owner_pointer, ref_pointer, reference_id);
            CREATE TABLE reference_entries(record_index, pointer, reference_id);
            CREATE TABLE doi_occurrences(record_index, reference_pointer, pointer, role, normalized_doi);
            INSERT INTO records VALUES(1,4);
            INSERT INTO field_reference_links VALUES(1,'/1/source/0','/1/source/0/@ref','6');
            INSERT INTO reference_entries VALUES(1,'/1/Reference/0','6');
            INSERT INTO doi_occurrences VALUES(1,'/1/Reference/0','/1/Reference/0/doi','reference_doi','10.1234/example');
        """)
        yield db


def test_reference_at_another_position_cannot_qualify(evidence, catalogue):
    _, item = evidence
    assert catalogue_match(catalogue, item, "10.1234/example")["numbered_reference_id"] == 6
    item["source_path"][1] = 1
    with pytest.raises(ValueError, match="Native item"):
        catalogue_match(catalogue, item, "10.1234/example")
    item["source_path"][1] = 0
    catalogue.execute("INSERT INTO reference_entries VALUES(1,'/1/Reference/1','6')")
    with pytest.raises(ValueError, match="Native item"):
        catalogue_match(catalogue, item, "10.1234/example")


def test_query_uses_verified_bytes_after_catalogue_path_replacement(evidence, catalogue, tmp_path, monkeypatch):
    _, item = evidence
    path = tmp_path / "catalogue.sqlite"
    data = catalogue.serialize()
    path.write_bytes(data)
    original_check = verifier.checked_file

    def replace_after_verification(path, pin):
        verified = original_check(path, pin)
        path.write_bytes(b"replacement")
        return verified

    monkeypatch.setattr(verifier, "checked_file", replace_after_verification)
    result = verifier.checked_catalogue_match(path, hashlib.sha256(data).hexdigest(), item, "10.1234/example")
    assert path.read_bytes() == b"replacement"
    assert result["numbered_reference_id"] == 6
