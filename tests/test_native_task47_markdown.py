"""Task47 neutral certificate boundaries and optional original private manifest replay, 2026-12-10."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import nonblind_six_axis_coverage_20261209 as core  # noqa: E402
from task18_deposit_assessments_20261210 import members  # noqa: E402
from verified_native_task47_markdown_20261210 import (  # noqa: E402
    AXES,
    HOLD,
    check_named_hashes,
    check_observed_axes,
    validate_hold,
    validate_startup,
    verify,
)


def test_named_observer_hashes_reject_swaps_and_duplicate_rows():
    refs = {"A.json": {"sha256": "a" * 64}, "B.json": {"sha256": "b" * 64}}
    table = "\n".join("- " + name + " " + item["sha256"] for name, item in refs.items())
    check_named_hashes(table, refs, refs, labels_at_line_start=True)
    for invalid in (table + "\n" + table, table.replace("A.json", "A.tmp").replace("B.json", "A.json").replace("A.tmp", "B.json")):
        with pytest.raises(ValueError):
            check_named_hashes(invalid, refs, refs, labels_at_line_start=True)


def test_hold_expects_own_independent_finding():
    name = "INDEPENDENT-TASK47-42-INLINE-VERIFIER-FINDING-01.md"
    for observed, data in [(HOLD, {}), ("PASS", {name: b"finding"})]:
        with pytest.raises(ValueError):
            validate_hold(42, observed, data, {})


def test_report_distinguishes_the_signed_artifact_from_the_process_finding():
    name = "INDEPENDENT-TASK47-42-INLINE-VERIFIER-FINDING-01.md"
    refs = {key: {"sha256": token * 64} for key, token in
            ((name, "a"), ("call-and-output.raw.jsonl", "b"), ("executed-source.js", "c"))}
    data = {name: b"HOLD for the explicit no-inline-program process requirement"}
    report = HOLD + " " + " ".join(key + " SHA" + info["sha256"] for key, info in refs.items())
    assert validate_hold(42, report, data, refs) == refs
    for wrong in (report.replace("call-and-output.raw.jsonl", "executed-source.js"), report.replace(" HOLD ", " PASS ")):
        with pytest.raises(ValueError):
            validate_hold(42, wrong, data, refs)


def test_stored_category_order_is_checked():
    axes = dict(zip(AXES, ("SUPPORTED_AS_STATED", "PARTIAL", "UNRESOLVED", "CORRECT", "INCORRECT", "SUPPORTED"),
                    strict=True))
    text = "/".join(axes.values()) + " for claim/literature/relation/subject/object/source_fidelity."
    check_observed_axes(text, axes)
    for wrong in (text.replace("PARTIAL", "SUPPORTS"), text.replace("CORRECT/INCORRECT", "INCORRECT/CORRECT"), text + text):
        with pytest.raises(ValueError):
            check_observed_axes(wrong, axes)


def test_shared_startup_checks_original_identity_and_acceptance():
    session = "01234567-89ab-7cde-aaaa-111111111111"
    turn = "12345678-9abc-7def-bbbb-222222222222"
    refs = {"ISSUANCE.md": {"sha256": "c" * 64}, "ACCEPTANCE.json": {"sha256": "d" * 64}}
    header = "Observed 2026-12-10T00:00:00Z. PASS for these actual identities, issued controls and acceptance-before-scientific-reading only."
    line = f"42: fresh UUID{session}, turn{turn}. ISSUANCE.md SHA" + "c" * 64 + "; ACCEPTANCE.json SHA" + "d" * 64 + "."
    original = header + "\n\n" + line
    validate_startup(original, 42, session, turn, refs)
    for invalid in (original.replace("PASS", "FAIL"), original.replace("42:", "43:"),
                    original + "\n" + line, original + " UUID" + turn, original.replace(" ISSUANCE.md", " ACCEPTANCE.json")):
        with pytest.raises(ValueError):
            validate_startup(invalid, 42, session, turn, refs)


def test_retained_private_manifest():
    if not os.getenv("EDGEMECH_NATIVE_TASK47_MANIFEST"):
        return
    manifest = Path(os.environ["EDGEMECH_NATIVE_TASK47_MANIFEST"])
    refs, data = {}, {}
    for relative, digest in members(manifest.read_bytes()).items():
        path = manifest.parent / relative
        payload = path.read_bytes()
        assert not path.is_symlink() and path.is_file() and core.sha(payload) == digest
        assert path.name not in refs
        refs[path.name] = {"path": relative, "sha256": digest}
        data[path.name] = payload
    row = json.loads(data["ASSESSMENT.json"])
    details = {}
    assert verify({}, data, refs, row, row, details) == (refs["RELEASE-ROW.tsv"]["sha256"], core.categories(row["axes"]))
    assert details["independent_disposition"]["native_task_complete_utc"]
