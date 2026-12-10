"""Test exact input membership and bounded outcome projection for the Task51 companion."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_task51_remaining_20261210 as profile  # noqa: E402
from kg_microbe_curation.identity import occurrence_id  # noqa: E402


@pytest.fixture
def case(tmp_path, monkeypatch):
    n = 10
    paths = profile.source_paths(n)
    blobs = {p: p.name.encode() for p in paths}
    original = next(p for p in paths if p.name == "RELEASE-ROW.tsv")
    digest = profile.core.sha(blobs[original])
    oid = occurrence_id(manifest_sha256=profile.core.MANIFEST, member=profile.core.MEMBER,
                        member_sha256=profile.core.MEMBER_SHA, row_number=n, row_sha256=digest)
    axes = {k: next(v for v in values if v != "UNASSESSED") for k, values in profile.core.CATEGORIES.items()}
    assessment = next(p for p in paths if p.name == "ASSESSMENT.json")
    blobs[assessment] = json.dumps({"ordinal": n, "occurrence_id": oid, "axes": axes}).encode()
    for p, data in blobs.items():
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_bytes(data)
    lines = [f"{profile.core.sha(data)}  {p.as_posix()}\n" for p, data in blobs.items()]
    monkeypatch.setattr(profile, "BUNDLE_PINS", {n: profile.core.sha("".join(lines).encode())})
    independent = profile.core.sha(blobs[paths[-1]])
    monkeypatch.setattr(profile, "FINAL_PINS", {n: independent})
    index_bytes = b"synthetic independent outer acknowledgement"
    (tmp_path / profile.INDEX).write_bytes(index_bytes)
    monkeypatch.setattr(profile, "INDEX_PIN", profile.core.sha(index_bytes))
    scope = {"original_ordinal": n, "independent_final_sha256": independent, "native_completion_utc": "2026-12-10T02:00:00Z",
             "strain_evidence": "TYPE_DESIGNATION", "reading_depth": "TARGETED_PAGES", "source_status": "LIMITED",
             "source_process_status": "HOLD", "artifact_status": "PASS", "process_status": "PASS", "outer_status": "EXIT_0"}
    sample = {"record_type": "additive_nonblind_census_depth_attestation",
              "status": "ROOT_ATTESTED_EXISTING_EVIDENCE_PENDING_INDEPENDENT_READBACK",
              "blind_input": False, "private_bytes_transferred": False, "scientific_approval": False,
              "new_assessments": 0, "production_credit": 0, "calibration_credit": 0, "rows": [scope]}
    data = json.dumps(sample).encode()
    (tmp_path / profile.ATTESTATION).write_bytes(data)
    (tmp_path / profile.READBACK).write_bytes(b"independent finite scope confirmation")
    monkeypatch.setattr(profile, "ATTESTATION_PIN", profile.core.sha(data))
    monkeypatch.setattr(profile, "READBACK_PIN", profile.core.sha((tmp_path / profile.READBACK).read_bytes()))
    monkeypatch.setattr(profile, "ATTESTED_FINALS", {n: independent})
    return tmp_path, n, paths


def test_projects_only_the_enrolled_original(case):
    root, n, paths = case
    result = profile.verify_native_local(root, n)
    assert result["ordinal"] == n and len(paths) == 20 and result["verified_file_count"] == 23
    assert (result["source_status"], result["process_status"], result["outer_status"]) == ("LIMITED", "PASS", "EXIT_0")
    assert result["source_extent"] == "TARGETED_PAGES" and result["scope_level"] == "TYPE_DESIGNATION"
    assert result["native_task_complete_utc"] == "2026-12-10T02:00:00Z"
    assert all(p.name not in result for p in paths)


@pytest.mark.parametrize("basename", ["COMPLETION.json", "events.jsonl", "RELEASE-OBJECT.tsv", "REPORT.md"])
def test_modified_native_role_is_rejected(case, basename):
    root, n, paths = case
    (root / next(p for p in paths if p.name == basename)).write_bytes(b"substitute")
    with pytest.raises(ValueError, match="complete native bundle"):
        profile.verify_native_local(root, n)


def test_requires_case_specific_independent_attestation(case, monkeypatch):
    root, n, _ = case
    monkeypatch.setattr(profile, "ATTESTED_FINALS", {n: "0" * 64})
    with pytest.raises(ValueError, match="attested cases"):
        profile.verify_native_local(root, n)
    with pytest.raises(ValueError, match="Unenrolled"):
        profile.verify_native_local(root, n, Path("some-other-receipt"))


def test_rejects_a_substituted_outer_acknowledgement(case):
    root, n, _ = case
    (root / profile.INDEX).write_bytes(b"different outer result")
    with pytest.raises(ValueError, match="common final and outer"):
        profile.verify_native_local(root, n)


def test_rejects_a_substituted_case_scope_receipt(case):
    root, n, _ = case
    (root / profile.ATTESTATION).write_bytes(b"replacement")
    with pytest.raises(ValueError, match="scope authority"):
        profile.verify_native_local(root, n)


def test_requires_independent_readback(case):
    root, n, _ = case
    (root / profile.READBACK).write_bytes(b"substitute")
    with pytest.raises(ValueError, match="independent scope readback"):
        profile.verify_native_local(root, n)


@pytest.mark.parametrize("change", ["other_original", "duplicate", "process_hold_lost", "bad_reading", "grant_credit"])
def test_rejects_inconsistent_scopes_even_with_updated_attestation_pin(case, monkeypatch, change):
    root, n, _ = case
    path = root / profile.ATTESTATION
    document = json.loads(path.read_bytes())
    row = document["rows"][0]
    if change == "other_original":
        row["original_ordinal"] = n + 1
    elif change == "duplicate":
        document["rows"].append(row)
    elif change == "process_hold_lost":
        row["source_process_status"] = "PASS"
    elif change == "bad_reading":
        row["reading_depth"] = "unstructured narrative"
    else:
        document["production_credit"] = 1
    data = json.dumps(document).encode()
    path.write_bytes(data)
    monkeypatch.setattr(profile, "ATTESTATION_PIN", profile.core.sha(data))
    with pytest.raises(ValueError):
        profile.verify_native_local(root, n)


def test_accepts_only_the_two_known_evidence_table_names():
    standard = profile.source_paths(10)
    alternate = profile.source_paths(10, "EVIDENCE.sha256")
    assert [(x.name, y.name) for x, y in zip(standard, alternate, strict=True) if x != y] == [
        ("EVIDENCE-PINS.sha256", "EVIDENCE.sha256")
    ]
    with pytest.raises(ValueError, match="Unknown evidence"):
        profile.source_paths(10, "../EVIDENCE.sha256")
