"""Check bibliographic ownership and input pins in the Task119 catalogue adapter."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("assay_catalogue_citation_evidence_20261211")


def test_ten_file_pins_include_locator_notes(adapter):
    files = {key: key.encode() for key in adapter.FILES}
    pins = {name: adapter.digest(files[key]) for key, name in adapter.FILES.items()}
    assert adapter.supplied_files(pins, files.__getitem__) == files
    files["locators"] += b"changed"
    with pytest.raises(ValueError, match="filenames or digests"):
        adapter.supplied_files(pins, files.__getitem__)


@pytest.mark.parametrize("locator", [
    b"doi:10.1234/example", b"PMID:12345", b'{"pubmed": 12345}',
    b"https://www.ncbi.nlm.nih.gov/pubmed/12345",
])
def test_pinned_ontology_or_generator_excerpt_with_identifier(adapter, locator):
    files = dict.fromkeys(adapter.FILES, b"metadata")
    files["go_excerpt"] = locator
    pins = {name: adapter.digest(files[key]) for key, name in adapter.FILES.items()}
    with pytest.raises(ValueError, match="literal publication identifier"):
        adapter.supplied_files(pins, files.__getitem__)


def test_resolver_native_owner_and_snapshot_boundaries(adapter):
    catalogue = {
        "kit_pointer": "/api_kits/2", "well_pointer": "/api_kits/2/wells/8",
        "kit_name": "Kit 1", "name": "A_ B",
        "go_terms": ["GO:1"], "item_keys": ["go_terms"], "kit_keys": ["wells"],
    }
    snapshot = {"bytes": 99, "resolved": "/data/assay_kits_simple.json", "sha256": "a" * 64}
    files = {
        "catalogue": json.dumps(catalogue).encode(),
        "build_receipts": json.dumps([{"capture": k, "source": snapshot}
                                     for k in ("raw-before", "raw-after")]).encode(),
        "resolver": (b"original_id\tcanonical_id\trecord_kind\tdisposition\treplacement_chain\n"
                     b'GO:1\tGO:1\tresolution\tcurrent\t["GO:1"]\n'),
        "locators": b"/api_kits/2/wells/8 of assay_kits_simple.json",
    }
    release = {"subject": "kgmicrobe.assay:Kit_1_A__B", "object": "GO:1"}
    pointer, receipts = adapter.catalogue_owner(files, release)
    assert pointer == catalogue["well_pointer"]
    assert receipts == {"captures": ["raw-before", "raw-after"], "catalogue_sha256": "a" * 64,
                        "catalogue_bytes": 99}
    with pytest.raises(ValueError, match="resolver differs"):
        adapter.catalogue_owner(files, {**release, "object": "GO:2"})
    for field in ("kit_name", "name"):
        files["catalogue"] = json.dumps({**catalogue, field: "different"}).encode()
        with pytest.raises(ValueError, match="released assay subject"):
            adapter.catalogue_owner(files, release)
    files["catalogue"] = json.dumps({**catalogue, "item_keys": ["go_terms", "@ref"]}).encode()
    with pytest.raises(ValueError, match="reference schema"):
        adapter.catalogue_owner(files, release)
    files["catalogue"] = json.dumps(catalogue).encode()
    receipts = json.loads(files["build_receipts"])
    receipts[1]["source"]["sha256"] = "b" * 64
    files["build_receipts"] = json.dumps(receipts).encode()
    with pytest.raises(ValueError, match="snapshots differ"):
        adapter.catalogue_owner(files, release)
