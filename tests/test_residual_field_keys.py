"""Synthetic coverage precedence, pilot verification and set-membership regressions."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts/adhoc"))
import reconcile_residual_field_keys_20261211 as residual  # noqa: E402


@pytest.mark.parametrize("flags,state", [((True, True, True), "direct_or_single"),
                                          ((False, True, True), "common_to_all_alternatives"),
                                          ((False, False, True), "alternative_only"),
                                          ((False, False, False), "outside_measured_families")])
def test_strength_preserves_roles(flags, state):
    assert residual.strength(*flags) == state


def test_qualified_without_possible_rejected():
    with pytest.raises(ValueError, match="missing"):
        residual.strength(True, False, False)


def test_authentic_pilot_required_before_all_keys(tmp_path, monkeypatch):
    phases = []
    monkeypatch.setattr(sys, "argv", ["reader", "--root", str(tmp_path), "--out", str(tmp_path), "--full"])
    monkeypatch.setattr(residual, "compare", lambda root, single: phases.append(single) or {"rows": {}})
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(b"substituted")
    pilot.chmod(0o600)
    with pytest.raises(ValueError, match="pilot differs"):
        residual.main()
    assert phases == [True] and not (tmp_path / "full.json").exists()
