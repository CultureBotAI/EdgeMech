"""Exercise the distinction between possible and attached citations in an enrolled cohort."""

import hashlib
import importlib
import json
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def audit(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    module = importlib.import_module("compare_enrolled_field_candidates_20261213")
    paths = {name: tmp_path / name for name in ("map", "supplement", "attachments", "census")}
    urn = "urn:kg-microbe:occurrence:v1:" + "a" * 64
    digest = "b" * 64
    paths["census"].write_text(f"1\t{urn}\t{digest}\tauthored\n")
    with sqlite3.connect(paths["map"]) as db:
        db.execute("CREATE TABLE lookup(ordinal INTEGER,occurrence_id,row_sha256,doi,"
                   "family,qualification,sole_or_all INTEGER)")
        db.execute("INSERT INTO lookup VALUES(1,?,?,?,'reference','some',0)",
                   (urn, digest, "10.0000/literal"))
    paths["supplement"].write_text(
        "ordinal\toccurrence_id\trow_sha256\tdoi\tattribution\n"
        f"1\t{urn}\t{digest}\t10.0000/second\tunique_source_field\n"
    )
    paths["attachments"].write_text(
        f"1\t10.0000/literal\t10.0000/indexed\t{urn}\t{digest}\treference\tsome\t0\n"
    )
    return module, paths


def test_registered_alias_and_missing_attachment(audit):
    module, paths = audit
    rows = module.comparison(paths)
    assert rows == module.comparison(paths, 1)
    assert [(r[4], *r[7:]) for r in rows] == [
        ("10.0000/literal", 0, 1, "10.0000/indexed"), ("10.0000/second", 1, 0, "")
    ]
    with pytest.raises(ValueError, match="Pilot ordinal absent"):
        module.comparison(paths, 2)


@pytest.mark.parametrize(("old", "new", "message"), [
    ("10.0000/literal", "10.0000/absent", "absent from source maps"),
    ("\tsome\t", "\tunrelated\t", "Conflicting field qualification"),
    ("b" * 64, "c" * 64, "differs from census"),
])
def test_incompatible_attachment(audit, old, new, message):
    module, paths = audit
    path = paths["attachments"]
    path.write_text(path.read_text().replace(old, new))
    with pytest.raises(ValueError, match=message):
        module.comparison(paths)


def test_reject_duplicate_map_pair(audit):
    module, paths = audit
    path = paths["supplement"]
    path.write_text(path.read_text().replace("10.0000/second", "10.0000/literal"))
    with pytest.raises(ValueError, match="repeated pair"):
        module.comparison(paths)


def test_input_and_manifest_pins(audit, tmp_path):
    module, paths = audit
    manifest = tmp_path / "inputs.json"
    manifest.write_text(json.dumps({
        name: {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for name, path in paths.items()
    }))
    pin = hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert module.checked_inputs(tmp_path, manifest, pin) == paths
    with pytest.raises(ValueError, match="manifest checksum"):
        module.checked_inputs(tmp_path, manifest, "0" * 64)
    paths["attachments"].write_text("")
    with pytest.raises(ValueError, match="Checksum mismatch for attachments"):
        module.checked_inputs(tmp_path, manifest, pin)
