"""Require a verified enzyme-mapping pilot before opening the bulk inputs (#928)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_bacdive_ec_inputs_20261211 as audit  # noqa: E402


def test_wrong_pilot_rejected_before_any_bulk_read(tmp_path, monkeypatch):
    pilot = tmp_path / "pilot.json"
    pilot.write_text("{}")
    argv = ["audit", "--verified-pilot", str(pilot)]
    for name in ("packet", "release", "scope", "producer", "mapping", "policy", "audit",
                 "finalization", *audit.PINS, "out"):
        argv.extend(["--" + name, str(tmp_path / name)])
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="Unexpected SHA-256 for pilot.json"):
        audit.main()
    assert not (tmp_path / "out").exists()
