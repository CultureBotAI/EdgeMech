"""Task48 successor startup, terminal boundaries and optional local receipt check, 2026-12-10."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import nonblind_six_axis_coverage_20261209 as core  # noqa: E402
from task18_deposit_assessments_20261210 import members  # noqa: E402
from verified_native_task48_markdown_20261210 import check_startup, verify  # noqa: E402


def test_single_startup_requires_decision_one_native_identity_and_actual_own_hashes():
    session = "01234567-89ab-7cde-aaaa-111111111111"
    turn = "12345678-9abc-7def-bbbb-222222222222"
    refs = {"ISSUANCE.md": {"sha256": "a" * 64}, "ACCEPTANCE.json": {"sha256": "b" * 64}}
    first = "PASS at observed native startup, issuance, control/input verification and saved acceptance-before-evidence scope."
    second = f"Native UUID{session}, turn{turn}. ISSUANCE.md SHA256{'a' * 64}. Current acceptance agrees with actual SHA256{'b' * 64}."
    good = f"# Task48 42 actual successor02 startup\n\n{first}\n\n{second}"
    check_startup(good, 42, session, turn, refs)
    for example in (good.replace("PASS", "FAIL"), good.replace("42 actual", "43 actual"), good + "\n" + second,
                    good.replace("a" * 64, "b" * 64), good.replace("b" * 64, "a" * 64)):
        with pytest.raises(ValueError):
            check_startup(example, 42, session, turn, refs)


def test_original_private_manifest():
    name = os.getenv("EDGEMECH_NATIVE_TASK48_MANIFEST")
    if not name:
        return
    manifest = Path(name)
    refs, data = {}, {}
    for relative, digest in members(manifest.read_bytes()).items():
        path = manifest.parent / relative
        raw = path.read_bytes()
        assert not path.is_symlink() and path.is_file() and core.sha(raw) == digest and path.name not in refs
        refs[path.name] = {"path": relative, "sha256": digest}
        data[path.name] = raw
    row = json.loads(data["ASSESSMENT.json"])
    details = {}
    assert verify({}, data, refs, row, row, details) == (refs["RELEASE-ROW.tsv"]["sha256"], core.categories(row["axes"]))
    observed = details["independent_disposition"]
    assert observed["observer_scope"]["outer_status"] == "pending_at_independent_cutoff"
    final = Path(observed["independent_final"]["path"]).name
    original = data[final]
    for altered in (original.replace(b"PASS at actual own-case", b"HOLD at actual own-case", 1),
                    original.replace(refs["ASSESSMENT.json"]["sha256"].encode(), refs["REPORT.md"]["sha256"].encode()),
                    original.replace(b"source_fidelity SUPPORTED.", b"source_fidelity UNRESOLVED.")):
        assert altered != original
        with pytest.raises(ValueError):
            verify({}, dict(data, **{final: altered}), refs, row, row, {})
    if observed["prior_refusal"]:
        without_refusal = dict(data)
        del without_refusal[Path(observed["prior_refusal"]["path"]).name]
        with pytest.raises(ValueError):
            verify({}, without_refusal, refs, row, row, {})
    else:
        with pytest.raises(ValueError):
            verify({}, dict(data, **{final: original.replace(b"had no attempted01 launch", b"had an attempted01 launch")}),
                   refs, row, row, {})
