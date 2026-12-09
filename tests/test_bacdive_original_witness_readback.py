"""Check original DOI positions and preferred eligible witnesses for #402, 2026-12-09."""

import hashlib
import importlib
import json
import zlib
from pathlib import Path

import pytest


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("verify_all_bacdive_doi_release_witnesses_20261209")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test_exact_raw_reference_and_zero_mention_strain(verifier, monkeypatch, tmp_path):
    raw = tmp_path / "raw.json"
    raw.write_text(json.dumps([
        {"General": {"BacDive-ID": 17}, "Reference": {"@id": "007", "doi/url": "10.1234/A"}},
        {"General": {"BacDive-ID": 18, "doi": "10.5678/deposit"}},
    ]))
    source = importlib.import_module("verify_bacdive_citation_sidecars_20261208")
    monkeypatch.setattr(source, "RAW_SHA", sha(raw.read_bytes()))
    row = {
        "record_index": 0, "bacdive_id": 17, "pointer": "/0/Reference/doi~1url",
        "role": "reference_doi", "raw_token": "10.1234/A", "start_char": 0, "end_char": 9,
        "normalized_doi": "10.1234/a", "reference_pointer": "/0/Reference", "reference_id": "7",
        "raw_reference_id_json": '"007"',
    }
    assert verifier.original_records(raw, "full", [row]) == (
        {17: 0, 18: 1}, {"10.1234/a"}, {"reference_doi": 1}
    )
    for wrong in ([], [row, row], [dict(row, raw_token="10.1234/a")],
                  [dict(row, raw_reference_id_json="7")], [dict(row, record_index=1)]):
        with pytest.raises(ValueError, match="Raw DOI occurrence"):
            verifier.original_records(raw, "full", wrong)


def test_eligible_release_rank_and_character_offsets(verifier, monkeypatch, tmp_path):
    subject = "kgmicrobe.strain:bacdive_17"
    publication = "https://bacdive.dsmz.de/strain/18"
    lines = [
        "subject\tobject\tpublications\n",
        f"{subject}\tother\t\n",  # ineligible
        f"other\t{subject}\t\n",
        f"other\tother\té| {publication} |{publication}\n",
        f"{subject}\tother\t\n",
        f"{subject}\tother\t\n",
    ]
    member = tmp_path / "release.tsv"
    member.write_bytes("".join(lines).encode())
    mask = bytes([0b11110])
    compressed = zlib.compress(mask)
    (tmp_path / "bits").write_bytes(compressed)
    manifest = tmp_path / "selected-scope-manifest.json"
    manifest.write_text(json.dumps({"occurrences": 5, "partitions": [{
        "file": "bits", "sha256": sha(compressed), "bitmap_sha256": sha(mask), "first": 1, "last": 5,
    }]}))
    monkeypatch.setattr(verifier, "MEMBER", sha(member.read_bytes()))
    monkeypatch.setattr(verifier, "SCOPE", sha(manifest.read_bytes()))
    best, visible = verifier.original_release(member, tmp_path, {17: 0, 18: 1}, {3, 4})
    assert best[17] == (0, 4, 0, "subject", subject, 0, len(subject))
    assert best[18] == (1, 3, 1, "publications", publication, 3, 3 + len(publication))
    assert visible[3][0] == sha(lines[3].encode())
    with pytest.raises(ValueError, match="invalid release ordinal"):
        verifier.original_release(member, tmp_path, {17: 0}, {1})
