"""Check literal source matching and the two physical formats of the rank data."""

import gzip
import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("trace_sulfur_source_originals_20261210")


@pytest.mark.parametrize("compressed", [False, True])
def test_rank_file_magic_and_exact_taxon(reader, tmp_path, monkeypatch, compressed):
    name = "sulfur source: elemental sulfur"
    trait = {"name": name, "percentages": {"false": 100}, "num_observations": 1}
    species = "Sulfurirhabdus autotrophica"
    data = b"".join((json.dumps({"tax_name": taxon, "summaries": [trait]}) + "\n").encode()
                    for taxon in (species + " variant", species))
    payload = gzip.compress(data) if compressed else data
    path = tmp_path / "species.jsonl.gz"
    path.write_bytes(payload)
    monkeypatch.setitem(reader.RANKS, "test", (path.name, hashlib.sha256(payload).hexdigest()))
    result = reader.rank_source(tmp_path, "test")
    assert result["line"] == 2
    assert result["tax_name"] == species
    assert result["summary"] == trait


def test_producer_requires_exact_unique_match(reader):
    release = {"subject": "taxon", "object": "compound", "has_percentage": "0.0", "unit": ""}
    hit = (15, "digest", {k: v for k, v in release.items() if k != "unit"})
    other = (16, "other", {**hit[2], "has_percentage": "100.0"})
    assert reader.next_unique_producer([other, hit], release) == hit
    with pytest.raises(ValueError):
        reader.next_unique_producer([hit, hit], release)
