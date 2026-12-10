"""Check the public cohort, pilot gate and role multiplicity in the 201-case attachment index."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("extend_task66_68_authored_citations_20261210")


def cohort(reader):
    previous = {"rows": [{"ordinal": n, "occurrence_id": str(n)} for n in range(1, 192)],
                "total": 191, "census_sha256": "prior"}
    new = [{"ordinal": n, "release_ordinal": n, "occurrence_id": str(n), "eligible": True,
            "already_observed": False, "historical_overlap": False, "frozen_overlap": False}
           for n in range(reader.PILOT, reader.PILOT + 10)]
    sources = {f"original-{n}.json": "0" * 64 for n in {r["ordinal"] for r in new} | reader.LPSN}
    census = {"previous_complete_index_sha256": reader.BASE, "previous_census_sha256": "prior",
              "observed_authored_across_hosts": 201, "new_publicly_attested_originals": 10, "added_rows": new}
    return previous, census, sources


def test_only_public_subset_is_enrolled(reader):
    old, census, sources = cohort(reader)
    selected = reader.selection(old, census, sources)
    assert set(selected) == set(range(reader.PILOT, reader.PILOT + 10))
    assert selected.keys().isdisjoint(reader.LPSN)
    census["added_rows"][-1]["ordinal"] = min(reader.LPSN)
    with pytest.raises(ValueError, match="inventory-only"):
        reader.selection(old, census, sources)


def test_predecessor_and_addition_cannot_name_same_occurrence(reader):
    old, census, sources = cohort(reader)
    census["added_rows"][0]["occurrence_id"] = old["rows"][0]["occurrence_id"]
    with pytest.raises(ValueError, match="Duplicate occurrence"):
        reader.selection(old, census, sources)


def test_missing_pilot_stops_before_any_expansion(reader, tmp_path, monkeypatch):
    monkeypatch.setattr(reader, "checked", lambda *args: pytest.fail("Read batch inputs before the pilot"))
    with pytest.raises(FileNotFoundError, match=f"case-{reader.PILOT}"):
        reader.run(tmp_path, tmp_path, tmp_path / "out", "full")


@pytest.mark.parametrize("kind", ["symlink", "readable", "other-owner", "changed-mode", "changed-inode", "ok"])
def test_pilot_checked_through_owned_regular_private_descriptor(reader, tmp_path, monkeypatch, kind):
    target = tmp_path / "target"
    target.write_bytes(b"pilot")
    target.chmod(0o644 if kind == "readable" else 0o600)
    monkeypatch.setattr(reader, "PILOT_SHA", reader.digest(b"pilot"))
    path = target
    if kind == "symlink":
        path = tmp_path / "link"
        path.symlink_to(target)
    if kind == "other-owner":
        monkeypatch.setattr(reader.os, "getuid", lambda: target.stat().st_uid + 1)
    if kind in {"changed-mode", "changed-inode"}:
        original_digest = reader.digest

        def digest_after_change(data):
            if kind == "changed-inode":
                target.rename(tmp_path / "old")
                target.write_bytes(data)
            target.chmod(0o640 if kind == "changed-mode" else 0o600)
            return original_digest(data)

        monkeypatch.setattr(reader, "digest", digest_after_change)
    if kind == "ok":
        reader.verify_pilot(path)
    else:
        with pytest.raises((OSError, ValueError)):
            reader.verify_pilot(path)


def test_pilot_verifies_own_projection_with_only_own_case_enrolled(reader, tmp_path):
    source = json.dumps({"cases": [{"release_ordinal": reader.PILOT}, {"release_ordinal": 295154}]}).encode()
    proof = b"proof"
    group = reader.GROUPS[0]
    (tmp_path / f"{group}-PUBLIC-PROJECTION-01.json").write_bytes(source)
    (tmp_path / f"{group}-PUBLIC-READBACK-01.json").write_bytes(proof)
    single = {reader.PILOT: {"projection_sha256": reader.digest(source), "public_readback_sha256": reader.digest(proof)}}
    reader.verify_public_group(tmp_path, single, single=True)


def test_projection_must_name_exact_enrolled_ordinals(reader, tmp_path):
    member = {"cases": [{"release_ordinal": 1}, {"release_ordinal": 3}]}
    source = json.dumps(member).encode()
    (tmp_path / f"{reader.GROUPS[0]}-PUBLIC-PROJECTION-01.json").write_bytes(source)
    new = {n: {"projection_sha256": reader.digest(source)} for n in (1, 2)}
    with pytest.raises(ValueError, match="membership"):
        reader.verify_public_group(tmp_path, new)


def test_role_counts_retain_repeated_mentions(reader):
    mentions = [{"normalized_doi": "x", "role": role} for role in ("reference_doi", "reference_doi", "record_doi")]
    source = {"strains": [{"records": [{"doi_occurrences": mentions}]}]}
    assert reader.count_mentions(source) == {"reference_doi": 2, "record_doi": 1}


@pytest.mark.parametrize("second", ["a.json", "../b.json", ".."])
def test_manifest_refuses_duplicate_or_outside_member(reader, second):
    blob = f"{'1' * 64}  a.json\n{'2' * 64}  {second}\n".encode()
    with pytest.raises(ValueError, match="Unsafe or duplicate"):
        reader.manifest_entries(blob)
