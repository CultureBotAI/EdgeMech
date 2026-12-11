import hashlib
import importlib
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("prepare_bacdive_ec_input_evidence_20261211")


def test_physical_row_and_header_have_separate_pins(helper, tmp_path):
    table = tmp_path / "rows.tsv"
    header = b"subject\tpublications\n"
    row = b"EC:example\t\n"
    body = b"other\t\n" + row
    table.write_bytes(header + body)
    pins = [hashlib.sha256(value).hexdigest() for value in (row, header)]
    result = helper.selected_row(table, 2, *pins)
    assert result["physical_line"] == 3
    assert result["fields"]["publications"] == ""
    table.write_bytes(header.replace(b"publications", b"source_record") + body)
    with pytest.raises(ValueError, match="pin"):
        helper.selected_row(table, 2, *pins)


def test_owl_restrictions_are_read_from_the_verified_snapshot(helper, tmp_path, monkeypatch):
    original = tmp_path / "source.db"
    with sqlite3.connect(original) as db:
        db.executescript("""
            CREATE TABLE statements(subject,predicate,value);
            INSERT INTO statements VALUES ('target','rdfs:label','release term'),
                                          ('filler','rdfs:label','reaction term');
            CREATE TABLE owl_subclass_of_some_values_from(subject,predicate,object,stanza);
            INSERT INTO owl_subclass_of_some_values_from VALUES ('target','property','filler','s1');
            """)
    monkeypatch.setattr(helper, "CHEBI", hashlib.sha256(original.read_bytes()).hexdigest())
    connect = sqlite3.connect

    def replace_source_and_connect(*args, **kwargs):
        original.unlink()
        original.write_bytes(b"replacement")
        return connect(*args, **kwargs)

    monkeypatch.setattr(helper.sqlite3, "connect", replace_source_and_connect)
    result = helper.chebi_context(original, "target", {"filler"})
    assert result["owl_some_values_from_restrictions"] == [
        {"subclass": "target", "property": "property", "filler": "filler", "stanza": "s1"}
    ]
    with pytest.raises(ValueError, match="source pin"):
        helper.chebi_context(original, "target", {"filler"})
