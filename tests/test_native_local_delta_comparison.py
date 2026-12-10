"""Check that the M1 identity comparison only consumes finite authenticated receipt fields."""

import hashlib
import json
import sys
from pathlib import Path

import pytest
from test_native_local_assessment_delta import sample

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from compare_native_local_assessment_delta_20261210 import read_delta  # noqa: E402


@pytest.mark.parametrize("update", [{"new_formal_credit": 1}, {"private_notes": "x"}, {"cumulative_predecessor_verified": True},
                                    {"accepted_in_this_delta": 2}, {"format": "a different schema"}])
def test_invalid_delta_headers_do_not_admit_a_row(tmp_path, update):
    base = {"format": "edgemech-native-local-delta/v1", "accepted_in_this_delta": 1, "originals": [sample()],
            "cumulative_predecessor_verified": False, "new_formal_credit": 0, "new_calibration_credit": 0, "new_production_credit": 0}
    path = tmp_path / "packet.json"
    original = json.dumps(base).encode()
    path.write_bytes(original)
    assert read_delta(path, hashlib.sha256(original).hexdigest()) == base["originals"]
    data = json.dumps(base | update).encode()
    path.write_bytes(data)
    with pytest.raises(ValueError):
        read_delta(path, hashlib.sha256(data).hexdigest())
