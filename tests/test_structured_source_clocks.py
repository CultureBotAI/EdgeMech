"""Check source/terminal event chronology for a one-file public assessment, 2026-12-12."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_one_public_ordinary_20261211 import structured_source_clocks  # noqa: E402


def test_case_delivery_and_native_completion_are_separate_ordered_observations():
    stamps = [f"2026-01-01T01:{n:02}:00Z" for n in range(12)]
    case = dict(zip(("preparation_start_utc", "reservation_utc", "ready_utc", "preparation_terminal_utc",
                     "actual_start_utc"), stamps[:5], strict=True))
    reader = dict(zip(("first_keys_result_utc", "selected_identity_release_mapping_result_utc",
                       "whole_case_result_utc"), stamps[5:8], strict=True))
    case.update(saved_completion_utc=stamps[8], native_completion_utc=stamps[9],
                outer={"recorded_utc": stamps[10]})
    structured_source_clocks(case, reader, stamps[11])
    with pytest.raises(ValueError, match="chronology"):
        structured_source_clocks(case, {**reader, "whole_case_result_utc": stamps[9]}, stamps[11])
    with pytest.raises(ValueError, match="chronology"):
        structured_source_clocks({**case, "ready_utc": stamps[0]}, reader, stamps[11])
