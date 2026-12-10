"""Check source and timing boundaries for the first completed Task 50 assessment, 2026-12-10."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import nonblind_six_axis_coverage_20261209 as core  # noqa: E402
from task18_deposit_assessments_20261210 import members  # noqa: E402
from verified_native_task50_20261210 import output_inventory, paragraph, verify  # noqa: E402


def test_distinct_reading_scopes_cannot_shadow_one_another():
    assert paragraph("Paper X covers a group.\n\nVerdict.", "Paper X") == "Paper X covers a group."
    for text in ("Verdict.", "Paper X.\n\nPaper X."):
        with pytest.raises(ValueError):
            paragraph(text, "Paper X")


def test_empty_independent_output_inventory_fails():
    with pytest.raises(ValueError):
        output_inventory("Read the outputs.", {}, {})


def test_genuine_task50_source_when_available():
    supplied = os.environ.get("EDGEMECH_NATIVE_TASK50_MANIFEST")
    if not supplied:
        return
    manifest = Path(supplied)
    data, refs = {}, {}
    for path, digest in members(manifest.read_bytes()).items():
        name = Path(path).name
        assert name not in data
        data[name] = core.pinned(manifest.parent / path, digest)
        refs[name] = {"path": path, "sha256": digest}
    row = json.loads(data["ASSESSMENT.json"])
    details = {}
    assert verify(data, refs, row, row, details) == (refs["RELEASE-ROW.tsv"]["sha256"], core.categories(row["axes"]))
    observer = details["independent_disposition"]
    assert observer["observer_outer"]["exact_finish_utc"] is None
    final = Path(observer["independent_final"]["path"]).name
    original = data[final]
    for before, after in [(b"genuinely exited0", b"genuinely exited1"), (b"actual write09:26:10.508Z", b"actual write09:29:11.508Z"),
                          (b"claim SUPPORTED_AS_STATED;", b"claim INSUFFICIENT_EVIDENCE;")]:
        changed = original.replace(before, after)
        assert changed != original
        with pytest.raises(ValueError):
            verify(dict(data, **{final: changed}), refs, row, row, {})
