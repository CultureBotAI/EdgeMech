"""Check that a DOI from a different release relation keeps its original attribution."""

import hashlib
import importlib
from pathlib import Path

import pytest


def test_altered_control_rejected_before_opening_inputs(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("compare_bacdive_relation_citation_siblings_20261211")
    pilot = tmp_path / "pilot.json"
    pilot.write_text('{"originals_with_other_relation_only_doi":false}')
    with pytest.raises(ValueError, match="Unexpected saved control"):
        reader.run(tmp_path / "unopened-release", tmp_path / "unopened-lookup", pilot)


def test_cross_relation_uses_record_subject_and_target(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("compare_bacdive_relation_citation_siblings_20261211")
    entry, panel = "RO:0000057", "RO:0002434"
    common = "10.1234/common"
    other = "10.1234/other"
    records = [
        (1, "A", "T", entry, {common, other}),
        (1, "A", "T", panel, {common}),
        (1, "A", "U", entry, {other}),
        (1, "B", "T", entry, {other}),
        (2, "A", "T", entry, {other}),
    ]
    rows = [b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications\n"]
    entries = {}
    for ordinal, (record, subject, target, relation, dois) in enumerate(records, 1):
        line = f"{subject}\tMETPO:2000037\t{target}\t{relation}\tinfores:bacdive\t\n".encode()
        rows.append(line)
        entries[ordinal] = record, relation, hashlib.sha256(line).hexdigest(), dois
    release = tmp_path / "release.tsv"
    release.write_bytes(b"".join(rows))
    monkeypatch.setattr(reader, "MEMBER_SHA", hashlib.sha256(release.read_bytes()).hexdigest())
    result = reader.compare(entries, reader.released_groups(release, entries))
    assert [row["ordinal"] for row in result] == [1, 2]
    assert result[0]["other_relation_ordinals"] == [2]
    assert result[0]["other_relation_only_dois"] == []
    assert result[1]["other_relation_ordinals"] == [1]
    assert result[1]["own_candidate_dois"] == [common]
    assert result[1]["other_relation_only_dois"] == [other]
