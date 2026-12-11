"""Regression for contextual references in the Madin habitat mapping, December 2026."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import prepare_madin_habitat_quality_20261211 as reader  # noqa: E402


def test_context_preserves_literal_bytes_and_missing_reference(tmp_path, monkeypatch):
    records = (
        b"isolation_source,data_source,ref_id\nsurface,A,3\nsurface,A,3\nsurface,B,NA\ndeep,A,4\n"
    )
    references = b'ref_id,ref_type,reference\n3,full_text,"Title \xab"\n4,doi,other\n'
    (tmp_path / "madin_etal.csv").write_bytes(records)
    path = tmp_path / "refs.csv"
    path.write_bytes(references)
    monkeypatch.setattr(reader, "COMPENDIUM", reader.digest(records))
    monkeypatch.setattr(reader, "REFERENCES", reader.digest(references))
    (shared, missing) = reader.compendium_sources(tmp_path, path, {"surface"})["surface"]
    assert shared["matching_records"] == 2
    assert shared["reference_entry"] == {
        "ref_id": "3",
        "ref_type": "full_text",
        "reference_bytes_base64": "VGl0bGUgqw==",
    }
    assert missing["ref_id"] == "NA" and missing["reference_entry"] is None
