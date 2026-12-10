"""Check the Task52 four-role enrollment and both real category field layouts."""

import json
import sys
from pathlib import Path

import pytest
from kg_microbe_curation.identity import occurrence_id

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_task52_20261210 as profile  # noqa: E402


@pytest.fixture(params=[16836062, 5845460, 5966087])
def case(request, tmp_path, monkeypatch):
    n = request.param
    paths = profile.source_paths(n)
    row = b"synthetic original\n"
    digest = profile.core.sha(row)
    identifier = occurrence_id(manifest_sha256=profile.core.MANIFEST, member=profile.core.MEMBER,
                               member_sha256=profile.core.MEMBER_SHA, row_number=n, row_sha256=digest)
    categories = {k: sorted(set(v) - {"UNASSESSED"})[0] for k, v in profile.core.CATEGORIES.items()}
    key = "categories" if n == 16836062 else "axes"
    authored = {axis: {"decision": value} for axis, value in categories.items()} if n == 16836062 else categories
    assessment = json.dumps({"ordinal": n, "occurrence_id": identifier, key: authored}).encode()
    contents = (assessment, b"native final\n", row, b"independent final\n")
    for path, content in zip(paths, contents, strict=True):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(content)
    (tmp_path / profile.CLOSURE).write_bytes(b"closure\n")
    monkeypatch.setitem(profile.FINAL_PINS, n, profile.core.sha(contents[-1]))
    monkeypatch.setitem(profile.ROW_PINS, n, digest)
    monkeypatch.setattr(profile, "CLOSURE_PIN", profile.core.sha(b"closure\n"))
    rows = []
    for original in profile.FINAL_PINS:
        writer, native, _, observer = profile.source_paths(original)
        rows.append({
            "release_ordinal": original, "assessment_path": writer.relative_to(profile.P).as_posix(),
            "native_final_path": native.relative_to(profile.P).as_posix(),
            "assessment_sha256": profile.core.sha(assessment), "native_final_sha256": profile.core.sha(contents[1]),
            "independent_report": observer.name, "independent_report_sha256": profile.FINAL_PINS[original],
            "source_status": "UNKNOWN", "process_status": "UNKNOWN", "artifact_status": "PASS",
            "reading_depth": "UNKNOWN", "strain_scope": "UNRESOLVED", "outer_status": "EXIT_0",
            "native_completion_utc": "2026-12-10T01:00:00Z",
        })
    payload = json.dumps({
        "record_type": "authorized_finite_operator_metadata_projection", "version": 1,
        "source_index": {"relative_to_this_record": profile.CLOSURE.name, "sha256": profile.CLOSURE_PIN},
        "cases": rows,
    }).encode()
    (tmp_path / profile.PROJECTION).write_bytes(payload)
    monkeypatch.setattr(profile, "PROJECTION_SHA", profile.core.sha(payload))
    readback = profile.F / "synthetic-independent-readback.md"
    (tmp_path / readback).write_bytes(b"synthetic readback")
    monkeypatch.setattr(profile, "READBACK", readback)
    monkeypatch.setattr(profile, "READBACK_SHA", profile.core.sha(b"synthetic readback"))
    return tmp_path, n, categories, paths


def test_uses_its_own_category_field(case):
    root, n, categories, _ = case
    result = profile.verify_native_local(root, n)
    assert result["ordinal"] == n and result["categories"] == categories
    assert result["verified_file_count"] == 7
    assert [result[k] for k in ("source_status", "source_extent", "process_status", "scope_level")] == [
        "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNRESOLVED"]
    assert (result["artifact_status"], result["outer_status"]) == ("PASS", "EXIT_0")


@pytest.mark.parametrize("role", range(7))
def test_substituted_original_member_or_shared_closure_is_rejected(case, role):
    root, n, _, paths = case
    (root / (*paths, profile.CLOSURE, profile.PROJECTION, profile.READBACK)[role]).write_bytes(b"replacement")
    with pytest.raises(ValueError):
        profile.verify_native_local(root, n)


def test_public_witness_identity():
    assert profile.READBACK == profile.F / "TASK52-PUBLIC-ONLY-METADATA-READBACK-01.md"
    assert profile.READBACK_SHA == "3287714502d19028b5dd28b4ae37355f03b8a7300d4e21e40e8ed831e217b820"


@pytest.mark.parametrize("case", [16836062], indirect=True)
@pytest.mark.parametrize("defect", ["missing", "contradictory"])
def test_enrolled_axis_decision_is_required_and_unambiguous(case, defect, monkeypatch):
    root, n, categories, paths = case
    writer = root / paths[0]
    assessment = json.loads(writer.read_bytes())
    axis = next(iter(categories))
    item = assessment["categories"][axis]
    if defect == "missing":
        item["category"] = item.pop("decision")
    else:
        item["category"] = next(value for value in profile.core.CATEGORIES[axis] if value != item["decision"])
    writer.write_bytes(json.dumps(assessment).encode())
    authority = root / profile.PROJECTION
    projection = json.loads(authority.read_bytes())
    next(row for row in projection["cases"] if row["release_ordinal"] == n)["assessment_sha256"] = profile.core.sha(writer.read_bytes())
    authority.write_bytes(json.dumps(projection).encode())
    monkeypatch.setattr(profile, "PROJECTION_SHA", profile.core.sha(authority.read_bytes()))
    with pytest.raises(ValueError, match="Missing or conflicting enrolled axis decision"):
        profile.verify_native_local(root, n)


def test_refuses_caller_selected_authority(case):
    root, n, _, _ = case
    with pytest.raises(ValueError, match="Unenrolled"):
        profile.verify_native_local(root, n, locator=Path("alternate"))


@pytest.mark.parametrize("defect", ["missing_case", "duplicate_case", "closure", "independent", "path",
                                    "writer_digest", "invalid_scope", "invalid_clock"])
def test_refuses_wrong_source_and_scope_fields(case, defect, monkeypatch):
    root, n, _, _ = case
    path = root / profile.PROJECTION
    document = json.loads(path.read_bytes())
    row = next(row for row in document["cases"] if row["release_ordinal"] == n)
    if defect == "missing_case":
        document["cases"].remove(row)
    elif defect == "duplicate_case":
        document["cases"] = [row] * len(document["cases"])
    elif defect == "closure":
        document["source_index"]["sha256"] = "0" * 64
    elif defect == "independent":
        row["independent_report_sha256"] = "0" * 64
    elif defect == "path":
        row["native_final_path"] = row["assessment_path"]
    elif defect == "writer_digest":
        row["native_final_sha256"] = "0" * 64
    elif defect == "invalid_scope":
        row["reading_depth"] = "private description"
    else:
        row["native_completion_utc"] = "unknown"
    encoded = json.dumps(document).encode()
    path.write_bytes(encoded)
    monkeypatch.setattr(profile, "PROJECTION_SHA", profile.core.sha(encoded))
    with pytest.raises(ValueError):
        profile.verify_native_local(root, n)
