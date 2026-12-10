"""Controls for versioned accessions and species-row identity in the GTDB audit."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import check_gtdb_source_membership_20261210 as audit  # noqa: E402


def enrolled(tmp_path, monkeypatch, data):
    path = tmp_path / "taxonomy.tsv"
    path.write_bytes(data)
    monkeypatch.setattr(audit, "TAXONOMY", {path.name: hashlib.sha256(data).hexdigest()})
    return path


def test_same_digits_different_accession_or_version_do_not_merge(tmp_path, monkeypatch):
    enrolled(tmp_path, monkeypatch,
             b"RS_GCF_000000001.1\td__Bacteria;s__Example alpha\n"
             b"RS_GCF_000000001.2\td__Bacteria;s__Example alpha_A\n"
             b"GB_GCA_000000001.1\td__Bacteria;s__Example beta\n")
    rows = audit.taxonomy_rows(tmp_path, None)
    assert len(rows) == 3
    assert rows[b"GCF_000000001.1"][:3] == (b"GTDB:s__Example_alpha", "taxonomy.tsv", 1)
    assert rows[b"GCF_000000001.2"][0] == b"GTDB:s__Example_alpha_A"
    assert rows[b"GCA_000000001.1"][2] == 3
    assert audit.taxonomy_rows(tmp_path, b"GCF_000000001.2") == {b"GCF_000000001.2": rows[b"GCF_000000001.2"]}


@pytest.mark.parametrize("data", [
    b"RS_GCA_000000001.1\td__Bacteria;s__Example alpha\n",
    b"RS_GCF_000000001.1\td__Bacteria;g__Example\n",
    b"GB_GCA_000000001.1\td__Bacteria;s__\n",
    b"RS_GCF_000000001.1\td__Bacteria;s__Example alpha\n" * 2,
])
def test_invalid_or_duplicate_taxonomy_mapping_is_rejected(tmp_path, monkeypatch, data):
    enrolled(tmp_path, monkeypatch, data)
    with pytest.raises(ValueError):
        audit.taxonomy_rows(tmp_path, None)


def test_pilot_selection_still_hashes_other_source_rows(tmp_path, monkeypatch):
    data = b"GB_GCA_000000001.1\td__Bacteria;s__Example beta\n"
    path = enrolled(tmp_path, monkeypatch, data)
    path.write_bytes(data.replace(b"beta", b"gamma"))
    with pytest.raises(ValueError, match="Different retained taxonomy"):
        audit.taxonomy_rows(tmp_path, b"GCF_000000001.2")


def test_cli_replays_only_an_identical_private_output(tmp_path, monkeypatch):
    result = {"eligible_occurrences_checked": 1, "same_species": 1}
    monkeypatch.setattr(audit, "compare", lambda *args: result)
    out = tmp_path / "results" / "pilot.json"
    monkeypatch.setattr(sys, "argv", [
        "audit", "--release", ".", "--scope", ".", "--taxonomy", ".", "--out", str(out),
    ])
    audit.main()
    saved = out.read_bytes()
    assert out.stat().st_mode & 0o777 == 0o600
    audit.main()
    out.chmod(0o644)
    with pytest.raises(ValueError, match="private mode-0600"):
        audit.main()
    assert out.read_bytes() == saved
    assert out.stat().st_mode & 0o777 == 0o644
