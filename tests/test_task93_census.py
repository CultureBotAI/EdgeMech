"""Exercise duplicate identities both within Task93 and across the predecessor boundary."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from extend_ordinary_census_task93_20261211 import check_identities  # noqa: E402
from nonblind_six_axis_coverage_20261209 import private_readback  # noqa: E402


@pytest.mark.parametrize("field", ["ordinal", "occurrence_id", "row_sha256"])
@pytest.mark.parametrize("crosses_boundary", [False, True])
def test_rejects_each_type_of_repeated_identity(field, crosses_boundary):
    old = dict(ordinal=1, occurrence_id="a", row_sha256="x")
    new = dict(ordinal=2, occurrence_id="b", row_sha256="y")
    duplicate = dict(ordinal=3, occurrence_id="c", row_sha256="z")
    check_identities([old], [new, duplicate])
    duplicate[field] = (old if crosses_boundary else new)[field]
    with pytest.raises(ValueError, match=f"Repeated census {field}"):
        check_identities([old], [new, duplicate])


def test_pilot_owner_is_checked_on_the_open_file_and_after_reading(tmp_path, monkeypatch):
    path = tmp_path / "pilot.json"
    path.write_bytes(b"pilot")
    path.chmod(0o600)
    owner = os.geteuid()
    private_readback(path, b"pilot", owner_uid=owner)
    with pytest.raises(ValueError, match="Unexpected output owner"):
        private_readback(path, b"pilot", owner_uid=owner + 1)
    observed = path.lstat()
    changed = SimpleNamespace(
        st_dev=observed.st_dev, st_ino=observed.st_ino, st_mode=observed.st_mode, st_uid=owner + 1
    )
    monkeypatch.setattr(Path, "lstat", lambda self: changed)
    with pytest.raises(ValueError, match="Output owner changed"):
        private_readback(path, b"pilot", owner_uid=owner)
