"""Independent-finding regressions, EXISTING-TASK-TIMESTAMP-69-001; issues220/228."""
from datetime import datetime, timezone

import pytest
from test_existing_worker_task_identity import IDENTITY, encode, entries, expected


@pytest.mark.parametrize("stamp", [
    "2026-11-29T11:03:00.003+00:60",
    "2026-11-29T11:42:00.003+00:99",
    "2026-11-29T09:03:00.003-00:60",
    "2026-11-29T08:24:00.003-00:99",
])
def test_invalid_offset_minutes_cannot_normalize_into_valid_task(stamp):
    events = entries()
    events[-1]["timestamp"] = stamp
    with pytest.raises(ValueError):
        IDENTITY.identify_existing_task(encode(events), expected())


@pytest.mark.parametrize("stamp", [
    "2026-11-29T10:03:00.003Z",
    "2026-11-29T10:03:00.003+00:00",
    "2026-11-29T15:33:00.003+05:30",
    "2026-11-29T06:33:00.003-03:30",
])
def test_valid_offset_controls_preserve_the_same_instant(stamp):
    events = entries()
    events[-1]["timestamp"] = stamp
    actor = IDENTITY.identify_existing_task(encode(events), expected())
    result = datetime.fromisoformat(actor["completed_at"]).astimezone(timezone.utc)
    assert result.isoformat() == "2026-11-29T10:03:00.003000+00:00"
