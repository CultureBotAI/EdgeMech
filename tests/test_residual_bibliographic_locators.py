"""Synthetic streaming and unresolved-source controls for the residual citation audit."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import audit_residual_bibliographic_locators_20261211 as audit


def pin(data):
    return hashlib.sha256(data).hexdigest()


def test_streamed_sources_bind_each_ordinal_and_count_duplicate_lines(tmp_path, monkeypatch):
    header = b"subject\tpredicate\n"
    rows = [b"a\tp\n", b"b\tq\n", b"c\tr\n"]
    release = tmp_path / "release"
    producer = tmp_path / "producer"
    release.write_bytes(header + b"".join(rows))
    producer.write_bytes(header + rows[1] * 2)
    monkeypatch.setattr(audit, "RELEASE", pin(release.read_bytes()))
    monkeypatch.setattr(audit, "PRODUCER", pin(producer.read_bytes()))
    roster = {2: dict(predicate="q", row_sha256=pin(rows[1]), ordinal="2", doi="10.1000/example")}
    physical = audit.read_release(release, roster)
    found = audit.read_producer(producer, physical)
    assert found == {2: ([2, 3], pin(rows[1]))}
    result = audit.assess(roster[2], physical[2], found[2], [], None)
    assert result == dict(ordinal=2, row_sha256=pin(rows[1]), doi="10.1000/example", status="producer_row_nonunique")

    release.write_bytes(header + rows[0] + rows[1])
    with pytest.raises(ValueError, match="Unexpected or incomplete release"):
        audit.read_release(release, roster)


@pytest.mark.parametrize(("rows", "status"), [([], "no_retained_item"), ([(3, b"{}"), (4, b"{}")], "nonunique_retained_item")])
def test_explicit_diagnostic_limits_exclude_raw_source_fields(rows, status):
    row = dict(ordinal="9", doi="10.1000/example", row_sha256="a" * 64)
    result = audit.assess(row, {"subject": "synthetic", "object": "synthetic"}, ([10], "b" * 64), rows, None)
    assert result["status"] == status
    assert set(result) == {"ordinal", "doi", "row_sha256", "producer_line", "producer_row_sha256", "status"}
