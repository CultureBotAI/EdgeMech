"""Synthetic source-roster and serialized-receipt controls, 2026-12-12."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_one_public_ordinary_20261211 import (  # noqa: E402
    check_operator_registrations,
    check_partial_redisplay,
    check_qualified_start,
    check_whole_source_times,
    public_readback,
    qualified_file_roster,
)


def test_runtime_receipt_uses_the_original_character_escaping():
    record = {"word": "é"}
    raw = (json.dumps(record, ensure_ascii=True, indent=2) + "\n").encode()
    receipt = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    public_readback(record, receipt, ascii_escaped=True)
    with pytest.raises(ValueError):
        public_readback(record, receipt)


@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("change", [None, "swapped", "duplicate_start", "terminal", "early_source",
                                    "different_write_call", "call_after_result"])
def test_whole_readback_source_and_native_clocks_agree(change, selected):
    clocks = {key: f"2026-01-01T00:00:{i:02}Z" for i, key in enumerate((
        "native_task_started_utc", "literal_acceptance_write_call_utc", "acceptance_write_result_utc", "acceptance_reopen_result_utc",
        "first_full_source_call_utc", "first_result", "last_result", "whole_assessment_self_readback_result_utc",
        "measured_completion_utc", "completion_write_result_utc", "whole_completion_reopen_result_utc",
        "native_task_complete_utc", "root_outer_receipt_utc"))}
    times = [clocks["first_result"], clocks["last_result"]]
    clocks.update(source_results_utc=times, exact_outer_exit_utc="UNKNOWN", exact_acceptance_file_write_utc="UNKNOWN")
    start = {key: clocks[key] for key in ("native_task_started_utc", "literal_acceptance_write_call_utc", "acceptance_write_result_utc",
            "acceptance_reopen_result_utc", "first_full_source_call_utc", "source_results_utc")}
    case = {"reservation_utc": "2025-12-31T23:59:59Z", "native_clocks": clocks,
            "actual_source_delivery": {"first_identity_release_result_utc": times[0], "remaining_eleven_result_utc": times[1]},
            "scientific_startup_chronology": start, "root_recorded_utc": "2026-01-01T00:00:13Z",
            "native_completion_utc": clocks["native_task_complete_utc"], "saved_completion_utc": clocks["measured_completion_utc"]}
    src = {"process": {"native_terminal_utc": case["native_completion_utc"], "outer_exit_code": 0,
                       "exact_outer_finish_utc": "UNKNOWN", "outer_receipt_recorded_utc": clocks["root_outer_receipt_utc"]}}
    if change == "swapped":
        times.reverse()
    elif change == "duplicate_start":
        start["native_task_started_utc"] = clocks["acceptance_write_result_utc"]
    elif change == "terminal":
        src["process"]["native_terminal_utc"] = clocks["root_outer_receipt_utc"]
    elif change == "early_source":
        clocks["first_full_source_call_utc"] = start["first_full_source_call_utc"] = clocks["native_task_started_utc"]
    elif change == "different_write_call":
        start["literal_acceptance_write_call_utc"] = clocks["acceptance_write_result_utc"]
    elif change == "call_after_result":
        clocks["literal_acceptance_write_call_utc"] = start["literal_acceptance_write_call_utc"] = clocks["acceptance_reopen_result_utc"]
    if selected:
        delivery = case["actual_source_delivery"]
        delivery["remaining_nine_result_utc"] = delivery.pop("remaining_eleven_result_utc")
        clocks["whole_numbered_report_and_excerpted_assessment_result_utc"] = clocks.pop("whole_assessment_self_readback_result_utc")
        clocks["whole_axes_and_selected_assessment_objects_result_utc"] = "2026-01-01T00:00:07.500Z"
    if change:
        with pytest.raises(ValueError):
            check_whole_source_times(case, src, "2026-01-01T00:00:13Z", selected=selected)
    else:
        check_whole_source_times(case, src, "2026-01-01T00:00:13Z", selected=selected)


def test_registrations_keep_two_owners_for_the_shared_coverage_scope():
    notes = [{"owner": k, "scope": s} for k, s in (("224", "census"), ("224", "scheduling"), ("224", "coverage"),
                                                    ("321", "citation"), ("321", "siblings"), ("224", "coverage"))]
    owner = {"disposition": "ONE_ORDINARY_SIX_AXIS_COMPLETION_AND_SIX_DATED_OPERATOR_REGISTRATIONS",
             "boundaries": {"operator_registrations": 6, "distinct_operator_packet_scopes": 5,
                            "shared_coverage_registered_in_two_owner_lanes": True, "live_scheduler_mutation": False},
             "operator_source_uptakes": notes}
    with pytest.raises(ValueError, match="Different operator scopes"):
        check_operator_registrations(owner, 153)


@pytest.mark.parametrize("first,last,total", [(-1, 3, 5), (2, True, 5), (2, 1.0, 5), (0, 0, 5), (2, 3, 5)])
def test_partial_redisplay_rejects_invalid_character_counts(first, last, total):
    excerpt = dict(first_characters=first, last_characters=last, total_characters_reported=total)
    with pytest.raises(ValueError, match="excerpted assessment redisplay"):
        check_partial_redisplay(excerpt, {})


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("change", [None, "start_disagrees", "after_completion", "before_reservation"])
def test_start_is_the_same_observation_and_follows_reservation(change):
    prefix = "2026-01-01T00:00:"
    start, header = prefix + "05.450Z", prefix + "08.417Z"
    case = {"reservation_utc": prefix + "02Z", "scientific_startup_chronology": {
        "native_task_started_utc": start, "preacceptance_release_header_result_utc": header}}
    clocks = {"native_task_started_utc": start, "preacceptance_release_header_result_utc": header,
              "native_task_complete_utc": prefix + "10.234Z"}
    if change == "start_disagrees":
        case["scientific_startup_chronology"]["native_task_started_utc"] = prefix + "04.000Z"
    elif change == "after_completion":
        clocks["native_task_started_utc"] = case["scientific_startup_chronology"]["native_task_started_utc"] = prefix + "11Z"
    elif change == "before_reservation":
        case["reservation_utc"] = prefix + "06Z"
    if change:
        with pytest.raises(ValueError):
            check_qualified_start(case, clocks)
    else:
        check_qualified_start(case, clocks)


def test_embedded_readback_preserves_original_bytes():
    sample = {"value": "é", "parts": 1}
    encoded = '{\n  "value": "é",\n  "parts": 1\n}\n'.encode()
    receipt = {"sha256": digest(encoded), "bytes": len(encoded)}
    public_readback(sample, receipt)
    with pytest.raises(ValueError):
        public_readback(dict(reversed(sample.items())), receipt)
    with pytest.raises(ValueError):
        public_readback(sample, dict(receipt, bytes=float(len(encoded))))


@pytest.mark.parametrize("changed", [None, "runtime", "source", "manifest", "wrapper", "size"])
def test_both_reader_rosters_match_the_whole_source_manifest(changed):
    header, raw = b"id\n", b"5\n"
    token = digest(header + raw)
    item = {"sha256": token, "bytes": len(header + raw)}
    files = {"edge.tsv": item}
    case = {"neutral_manifest_sha256": digest(f"{token}  neutral/edge.tsv\n".encode()),
            "neutral_release_file_sha256": token}
    src = {"source_pins": [dict(item, basename="edge.tsv")]}
    runtime = {"input_sha256": {"edge.tsv": token}}
    if changed == "runtime":
        runtime["input_sha256"]["edge.tsv"] = "b" * 64
    elif changed == "source":
        src["source_pins"][0]["bytes"] += 1
    elif changed == "manifest":
        case["neutral_manifest_sha256"] = "b" * 64
    elif changed == "wrapper":
        raw = b"6\n"
    elif changed == "size":
        files["edge.tsv"]["bytes"] = float(len(header + raw))
    if changed:
        with pytest.raises(ValueError):
            qualified_file_roster(files, src, runtime, case, "edge.tsv", header, raw)
    else:
        assert qualified_file_roster(files, src, runtime, case, "edge.tsv", header, raw) == len(header + raw)
