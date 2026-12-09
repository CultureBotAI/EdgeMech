"""Verify occurrence-level union while preserving token counts across the selected scope."""

import hashlib
import importlib.util
import json
import zlib
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/adhoc/intersect_bacdive_review_scope_20261209.py"
spec = importlib.util.spec_from_file_location("intersect_release_scope", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_duplicate_roles_mixed_records_and_disjoint_masks():
    mask = np.array([True, False, True, False])
    flags = np.zeros(4, dtype=np.uint8)
    tokens = {key: Counter() for key in ("eligible", "excluded")}
    ids = np.array([11, 13])
    raw = np.array(
        [
            mod.EXPLICIT | mod.RAW | mod.DOI_BITS["record_doi"],
            mod.EXPLICIT | mod.RAW | mod.DOI_BITS["reference_doi"],
        ]
    )
    mod.classify_batch(
        np.array([101, 101, 101, 102]),
        np.array([11, 11, 13, 12]),
        np.array(["subject", "publications", "object", "publications"]),
        101,
        mask,
        flags,
        ids,
        raw,
        tokens,
    )
    e, x = mod.coverage(flags[mask]), mod.coverage(flags[~mask])
    assert (
        e["any_explicit_locator"],
        e["any_bibliographic_locator"],
        e["no_explicit_locator"],
    ) == (1, 1, 1)
    assert (
        x["any_explicit_locator"],
        x["explicit_locator_no_raw_record"],
        x["no_explicit_locator"],
    ) == (1, 1, 1)
    assert (sum(tokens["eligible"].values()), sum(tokens["excluded"].values())) == (3, 1)


def test_verified_little_endian_bitmap_and_zero_padding(tmp_path, monkeypatch):
    # The ten ordinal positions cross a byte boundary. The final six positions are padding.
    raw = bytes([0b10001001, 0b00000001])
    compressed = zlib.compress(raw)
    part = tmp_path / "eligibility-0000.bits.zlib"
    part.write_bytes(compressed)
    descriptor = {
        "first": 101,
        "last": 110,
        "file": part.name,
        "eligible": 4,
        "sha256": hashlib.sha256(compressed).hexdigest(),
        "bitmap_sha256": hashlib.sha256(raw).hexdigest(),
    }
    manifest = json.dumps({"partitions": [descriptor]}).encode()
    (tmp_path / "selected-scope-manifest.json").write_bytes(manifest)
    monkeypatch.setattr(mod, "SCOPE", hashlib.sha256(manifest).hexdigest())
    receipt = json.dumps(
        {"compared_every_ordinal_to_source": True, "selected_manifest_sha256": mod.SCOPE}
    ).encode()
    (tmp_path / "verification-receipt.json").write_bytes(receipt)
    monkeypatch.setattr(mod, "SCOPE_REPLAY", hashlib.sha256(receipt).hexdigest())
    mask, first, last, _ = mod.eligibility(tmp_path, 0)
    assert (first, last) == (101, 110)
    assert (np.flatnonzero(mask) + first).tolist() == [101, 104, 108, 109]
    part.write_bytes(zlib.compress(bytes([0b10001001, 0b10000001])))
    with pytest.raises(ValueError, match="Digest mismatch"):
        mod.eligibility(tmp_path, 0)
