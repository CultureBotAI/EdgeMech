"""Reject an altered single-candidate result before comparing the other fourteen."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_residual_agency_census_20261211 as review  # noqa: E402


def test_real_pilot_pin_rejects_right_key_wrong_work(tmp_path):
    file = tmp_path / "pilot.json"
    file.write_bytes(review.encoded({"inputs": review.PINS, "works": {"10.11501/3055203": {}}}))
    with pytest.raises(ValueError, match="enrolled digest"):
        review.checked_file(file, review.PILOT)
