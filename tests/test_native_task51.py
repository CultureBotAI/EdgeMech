"""Synthetic independent native-Task51 disposition and output binding checks, 2026-12-10."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verified_native_task51_20261210 import ALL_OUTPUTS, checked_observer  # noqa: E402


def test_binds_ten_artifacts_separate_hold_and_terminal_clock():
    pins = {name: {"sha256": hashlib.sha256(name.encode()).hexdigest()} for name in ALL_OUTPUTS}
    samples = "\n".join(f"{name} {pins[name]['sha256']}" for name in sorted(pins))
    text = ("# Sample\n\nPASS for the actual own-case execution. HOLD at the page-reading scope. Root observed exit0."
            "\n\nSession test-session task_complete01:23:45.678Z\n\n" + samples)
    assert checked_observer(text, pins, "test-session", 68, 0) == "2026-12-10T01:23:45.678Z"
    for altered in [text.replace("PASS for", "HOLD for"), text.replace("own-case", "elsewhere"),
                    text.replace("execution", "proposal"), text.replace("HOLD", "PASS"), text.replace("exit0", "pending"),
                    text.replace("task_complete", "estimate"), text.replace("test-session", "different"),
                    text.replace(pins["ASSESSMENT.json"]["sha256"], pins["READBACK.json"]["sha256"])]:
        with pytest.raises(ValueError):
            checked_observer(altered, pins, "test-session", 68, 0)
    for count, failures in [(67, 0), (68, 1)]:
        with pytest.raises(ValueError):
            checked_observer(text, pins, "test-session", count, failures)
