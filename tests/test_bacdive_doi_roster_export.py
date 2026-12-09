"""Check deterministic bytes, strict source roles and complete-subset accounting, 2026-12-09."""

import gzip
import importlib
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


@pytest.fixture
def roster(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("export_typed_bacdive_doi_roster_20261209")


def test_deterministic_utf8_and_gzip(roster):
    keys = ["10.1234/µ", "10.1234/z", "10.1234/µ"]
    raw = roster.line_bytes(keys)
    assert raw == "10.1234/z\n10.1234/µ\n".encode()
    one = roster.gzip_bytes(raw)
    assert one == roster.gzip_bytes(roster.line_bytes(reversed(keys)))
    assert one[4:8] == b"\0" * 4
    assert gzip.decompress(one) == raw
    with pytest.raises(ValueError):
        roster.line_bytes(["10.1234/a\nb"])


def test_roster_must_reject_roles_outside_reference_and_bibliography(roster):
    def parquet(roles):
        out = pa.BufferOutputStream()
        pq.write_table(pa.table({"role": roles, "normalized_doi": ["10.1234/a"] * len(roles)}), out)
        return out.getvalue().to_pybytes()

    assert roster.mention_keys(parquet(["reference_doi", "bibliography_doi"])) == {"10.1234/a"}
    for role in ("record_doi", "text_candidate", None):
        with pytest.raises(ValueError):
            roster.mention_keys(parquet(["reference_doi", role]))


def test_overlap_measured_by_keys_not_only_cardinality(roster):
    with pytest.raises(ValueError):
        roster.accession_comparison({"a", "b"}, {"a", "c"}, True)
    subset = roster.accession_comparison({"a", "b"}, {"a"}, True)
    assert subset["full_containment_verified"] and subset["exported_outside_accession"] == 1
    pilot = roster.accession_comparison({"a"}, {"a", "b"}, False)
    assert pilot["exported_also_in_accession"] == 1 and not pilot["full_containment_verified"]
