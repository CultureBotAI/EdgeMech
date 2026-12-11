"""Field substitution and altered census inputs must fail before output (#1179)."""

import hashlib
import importlib
import json
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("substitution", ["field", "current", "previous"])
def test_changed_inputs_cannot_reuse_valid_row_identity(tmp_path, monkeypatch, capsys, substitution):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("check_primary_bacdive_source_additions_20261211")
    previous = tmp_path / "previous.tsv"
    current = tmp_path / "current.tsv"
    attachment = tmp_path / "source.json"
    row = dict(ordinal="1", occurrence_id="urn:test:1", row_sha256="a" * 64,
               primary_knowledge_source="infores:bacdive", census_role="authored",
               report_sha256="b" * 64)
    header = "\t".join(row) + "\n"
    previous.write_text(header)
    current.write_text(header + "\t".join(row.values()) + "\n")
    item = {"entry": row, "citation_roles": {"field_pointer": "/1/native", "direct_article_dois": []}}
    attachment.write_text(json.dumps(item))
    monkeypatch.setattr(reader, "PREVIOUS_INDEX", hashlib.sha256(previous.read_bytes()).hexdigest())
    monkeypatch.setattr(reader, "CURRENT_INDEX", hashlib.sha256(current.read_bytes()).hexdigest())
    monkeypatch.setattr(reader, "SOURCE_HASHES", {hashlib.sha256(attachment.read_bytes()).hexdigest()})
    monkeypatch.setattr(sys, "argv", ["check", str(previous), str(current), str(attachment)])
    reader.main()
    assert json.loads(capsys.readouterr().out)["source_rows"][0]["field_pointer"] == "/1/native"

    if substitution == "field":
        item["citation_roles"]["field_pointer"] = "/2/foreign"
        attachment.write_text(json.dumps(item))
    elif substitution == "current":
        current.write_text(header)
    else:
        previous.write_bytes(current.read_bytes())
    with pytest.raises(ValueError, match="Unexpected digest"):
        reader.main()
    assert capsys.readouterr().out == ""
