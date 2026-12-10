"""Require each retired ChEBI replacement and its original directed source row."""

import csv
import hashlib
import io
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import resolve_rhea_input_replacements_20261210 as audit  # noqa: E402


def test_competing_successor_or_missing_deprecation_refuses():
    with sqlite3.connect(":memory:") as db:
        db.execute("create table statements(subject,predicate,object,value)")
        db.execute("insert into statements values('old','IAO:0100001','new',null)")
        with pytest.raises(ValueError):
            audit.direct_authority(db, "old", "new")
        db.execute("insert into statements values('old','owl:deprecated',null,'true')")
        audit.direct_authority(db, "old", "new")
        db.execute("insert into statements values('old','IAO:0100001','elsewhere',null)")
        with pytest.raises(ValueError):
            audit.direct_authority(db, "old", "new")


def test_directional_audit_must_match_source_object():
    fields = ["original_id", "canonical_id", "disposition", "authority", "authority_sha256", "original_edge_json"]
    edge = {"subject": "RHEA:7", "object": "CHEBI:9", "predicate": "biolink:has_input", "relation": "RO:0002233",
            "primary_knowledge_source": "infores:rhea"}
    record = ["CHEBI:9", "CHEBI:10", "retired_id_replaced", "chebi.db", audit.CHEBI, json.dumps(edge)]
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t")
    writer.writerows((fields, record))
    assert audit.replacement_evidence(output.getvalue().encode()) == {("RHEA:7", "CHEBI:10"): ("CHEBI:9", 2)}
    record[0] = "CHEBI:11"
    writer.writerow(record)
    with pytest.raises(ValueError):
        audit.replacement_evidence(output.getvalue().encode())


def test_output_retirement_requires_the_original_output_relation():
    fields = ["original_id", "canonical_id", "disposition", "authority", "authority_sha256", "original_edge_json"]
    side = audit.audit.OUTPUT
    edge = {"subject": "RHEA:7", "object": "CHEBI:9", "predicate": side.predicate,
            "primary_knowledge_source": "infores:rhea"}

    def table(relation):
        record = ["CHEBI:9", "CHEBI:10", "retired_id_replaced", "chebi.db", audit.CHEBI,
                  json.dumps(edge | {"relation": relation})]
        output = io.StringIO()
        csv.writer(output, delimiter="\t").writerows((fields, record))
        return output.getvalue().encode()

    assert audit.replacement_evidence(table("RO:0002234"), side) == {("RHEA:7", "CHEBI:10"): ("CHEBI:9", 2)}
    assert audit.replacement_evidence(table("RO:0002234")) == {}
    with pytest.raises(ValueError, match="Replacement evidence disagrees"):
        audit.replacement_evidence(table("RO:0002233"), side)


def test_snapshot_is_the_database_queried_after_source_path_replacement(tmp_path, monkeypatch):
    source = tmp_path / "source"
    other = tmp_path / "new"
    for file, value in ((source, "verified"), (other, "replacement")):
        with sqlite3.connect(file) as db:
            db.execute("create table identity(value)")
            db.execute("insert into identity values(?)", (value,))
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    connect = sqlite3.connect

    def change_before_open(*args, **kwargs):
        other.replace(source)
        return connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", change_before_open)
    with audit.checked_database(source, tmp_path, expected) as db:
        assert db.execute("select value from identity").fetchone() == ("verified",)
    assert not list(tmp_path.glob(".rhea-check-*"))
    with pytest.raises(ValueError, match="snapshot changed"):
        with audit.checked_database(source, tmp_path, expected):
            pytest.fail("Changed database was opened")
