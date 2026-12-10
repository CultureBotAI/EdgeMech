"""Exercise the native-local finite output boundary and private exclusive publication."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verify_native_local_assessment_delta_20261210 as local  # noqa: E402


def sample():
    ordinal = 10
    row = "a" * 64
    urn = local.occurrence_id(manifest_sha256=local.core.MANIFEST, member=local.core.MEMBER,
                              member_sha256=local.core.MEMBER_SHA, row_number=ordinal, row_sha256=row)
    return {"ordinal": ordinal, "row_sha256": row, "occurrence_id": urn,
            "categories": {k: next(iter(v)) for k, v in local.core.CATEGORIES.items()},
            "assessment_sha256": row, "native_final_sha256": row, "independent_final_sha256": row,
            "native_task_complete_utc": "2026-12-10T01:00:00Z", "verified_file_count": 3,
            "artifact_status": "PASS", "process_status": "LIMITED", "source_status": "PASS", "outer_status": "UNKNOWN",
            "source_extent": "UNKNOWN", "scope_level": "UNRESOLVED"}


@pytest.mark.parametrize(("key", "value"), [
    ("observation", "free form"), ("source_extent", "an article title"), ("process_status", "untyped"),
    ("native_final_sha256", "not a sha"), ("verified_file_count", True), ("artifact_status", "HOLD"),
    ("occurrence_id", "urn:kg-microbe:occurrence:v1:" + "f" * 64), ("native_task_complete_utc", "unknown")])
def test_only_finite_permitted_fields_can_be_published(key, value):
    record = sample()
    assert local.checked_projection(record, 10) == record
    with pytest.raises(ValueError):
        local.checked_projection(dict(record, **{key: value}), 10)


def test_six_categories_cannot_carry_paper_text_or_omit_an_axis():
    record = sample()
    for categories in (dict(record["categories"], subject_node="private source"), {"claim": "SUPPORTED_AS_STATED"}):
        with pytest.raises(ValueError):
            local.checked_projection(dict(record, categories=categories), 10)


def test_protect_original_operator_files_and_publish_600(tmp_path):
    campaign = tmp_path / "campaign"
    campaign.mkdir(mode=0o700)
    elsewhere = tmp_path / "operator"
    elsewhere.mkdir(mode=0o700)
    value = {"count": 1}
    with pytest.raises(ValueError):
        local.publish(campaign, campaign / "forbidden.json", value)
    destination = elsewhere / "receipt.json"
    digest = local.publish(campaign, destination, value)
    assert local.core.sha(destination.read_bytes()) == digest
    assert json.loads(destination.read_bytes()) == value
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        local.publish(campaign, destination, value)
    elsewhere.chmod(0o755)
    with pytest.raises(ValueError):
        local.publish(campaign, elsewhere / "second.json", value)


def test_source_symlinks_and_parent_paths_refused(tmp_path):
    root = tmp_path / "campaign"
    root.mkdir()
    (root / "case").mkdir()
    original = root / "case" / "file"
    original.write_bytes(b"source")
    (root / "linked").symlink_to(original)
    (root / "linked-dir").symlink_to(original.parent, target_is_directory=True)
    assert local.read_native(root, Path("case/file")) == b"source"
    for path in (Path("linked"), Path("linked-dir/file"), Path("../campaign/case/file"), original):
        with pytest.raises(ValueError):
            local.read_native(root, path)


def test_original_pilot_when_available():
    campaign = os.environ.get("EDGEMECH_NATIVE_LOCAL_PILOT")
    if campaign:
        result = local.checked_projection(local.pilot(Path(campaign)), local.PILOT)
        assert result["verified_file_count"] == 22
        assert result["independent_final_sha256"] == local.PILOT_FINAL


def test_unknown_or_repeated_requested_originals_refuse_before_reading(tmp_path):
    for entries in ([], [local.PILOT, local.PILOT], [111]):
        with pytest.raises(ValueError, match="Unknown or duplicate"):
            local.verify_enrolled(tmp_path, entries)


def test_diagnostic_contains_only_public_code_location():
    try:
        local.checked_projection({"private": "original paper text"}, local.PILOT)
    except ValueError as error:
        result = local.diagnostic(error)
    assert result.startswith("verify_native_local_assessment_delta_20261210-")
    assert result.rsplit("-", 1)[1].isdigit()


def test_missing_campaign_root_stays_within_cli_diagnostic(tmp_path, monkeypatch, capsys):
    sentinel = "private-missing-root-sentinel"
    output = tmp_path / "output.json"
    monkeypatch.setattr(sys, "argv", ["verify", "--campaign-root", str(tmp_path / sentinel),
                                     "--ordinal", str(local.PILOT), "--out", str(output)])
    with pytest.raises(SystemExit) as caught:
        local.main()
    assert caught.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "verification failed" in captured.err and "Traceback" not in captured.err
    assert sentinel not in captured.err and str(tmp_path) not in captured.err and not output.exists()
