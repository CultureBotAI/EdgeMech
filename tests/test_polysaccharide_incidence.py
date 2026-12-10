import importlib
import json
import zlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("count_polysaccharide_node_incidence_20261210")


def test_exact_roles_multiplicity_and_self_edges(audit):
    totals = audit.totals()
    rows = [
        b"CHEBI:28087\tp\tCHEBI:28087\t\tx\t",
        b"CHEBI:15443\tp\tCHEBI:28017\t\ty\t",
        b"CHEBI:15443\tp\tCHEBI:28017\t\ty\t",
        b"CHEBI:280170\tCHEBI:15443\tother\t\tx\tCHEBI:28087",
    ]
    for row in rows:
        audit.count_row(row, totals)
    assert totals["occurrences"] == 3
    assert totals["both_endpoints_targeted"] == 3
    assert totals["two_distinct_targets"] == 2
    assert totals["by_node"] == {
        "CHEBI:15443": {"subject": 2, "object": 0, "either": 2},
        "CHEBI:28017": {"subject": 0, "object": 2, "either": 2},
        "CHEBI:28087": {"subject": 1, "object": 1, "either": 1},
    }
    assert totals["by_primary_knowledge_source"] == {"x": 1, "y": 2}


def test_stream_partitions_and_authentication(audit, tmp_path, monkeypatch):
    header = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications\n"
    row = b"a\tp\tCHEBI:28087\t\tinfores:bacdive\t\n"
    edges = tmp_path / "edges.tsv"
    edges.write_bytes(header + row * 10)
    parts = []
    for first, last, bits in [(1, 9, b"\x01\x01"), (10, 10, b"\x01")]:
        name = f"{first}.zlib"
        packed = zlib.compress(bits)
        (tmp_path / name).write_bytes(packed)
        parts.append(dict(file=name, first=first, last=last, sha256=audit.digest(packed),
                          bitmap_sha256=audit.digest(bits)))
    manifest = json.dumps(dict(partitions=parts, occurrences=10, eligible=3, excluded=7)).encode()
    (tmp_path / "selected-scope-manifest.json").write_bytes(manifest)
    monkeypatch.setattr(audit, "SCOPE", audit.digest(manifest))
    monkeypatch.setattr(audit, "MEMBER", audit.digest(edges.read_bytes()))
    monkeypatch.setattr(audit, "PILOT", 9)
    monkeypatch.setattr(audit, "PILOT_HASH", audit.digest(row))
    pilot = audit.encoded(audit.scan(edges, tmp_path, False))
    audit.check_canary(pilot)
    with pytest.raises(ValueError, match="Canary result"):
        audit.check_canary(pilot.replace(b"infores:bacdive", b"other"))
    full = audit.scan(edges, tmp_path, True)
    assert full["eligible"]["occurrences"] == 3
    assert full["excluded"]["occurrences"] == 7
    edges.write_bytes(edges.read_bytes() + b"extra")
    with pytest.raises(ValueError, match="Whole release"):
        audit.scan(edges, tmp_path, True)
    (tmp_path / "10.zlib").write_bytes(zlib.compress(b"\x00"))
    with pytest.raises(ValueError, match="Compressed scope"):
        audit.scan(edges, tmp_path, True)
