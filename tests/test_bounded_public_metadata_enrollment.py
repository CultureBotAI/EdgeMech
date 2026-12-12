"""Check exact receipt serialization and attribution for a bounded local census entry."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_bounded_public_metadata_20261212 import (  # noqa: E402
    check_runtime_inputs,
    checked_receipts,
)


def observe(name, record, *, escaped):
    data = (json.dumps(record, ensure_ascii=escaped, indent=2) + "\n").encode()
    return {
        "receipt": record,
        "pin": {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()},
    }


def receipt_set(*, source_owner="source", runtime_readback=False, credited_reviews=0):
    task, ordinal = 7, 11
    case = {
        "source_disposition": "bounded",
        "runtime_disposition": "selected",
        "self_readback": {"all_details_visible": False},
    }
    evidence = []
    for name in ("preparation", "admission", "startup", "source_artifact", "runtime"):
        record = {"task": task, "original": ordinal, "label": "résumé"}
        if name == "source_artifact":
            record["original_ordinal"] = record.pop("original")
            record.update(
                owner=source_owner,
                status="bounded",
                scientific_artifacts_modified=False,
                reassessment_performed=False,
            )
        elif name == "runtime":
            record.update(
                owner="runtime",
                disposition="selected",
                self_readback={"all_details_visible": runtime_readback},
            )
        evidence.append(observe(name, record, escaped=True))
        case[name + "_public"] = evidence[-1]["pin"]
    registration = dict(
        task=task,
        owner="café",
        status="REGISTERED_BOUNDED_SAVED_METADATA",
        actions={"new_scientific_reviews": credited_reviews, "new_direct_bindings": 0},
    )
    readback = dict(
        task=task,
        owner="café",
        status="PASS_BOUNDED_SAME_OWNER_READBACK",
        independent_review=False,
        counts={"new_scientific_reviews": 0},
    )
    admin = [
        observe("registration", registration, escaped=False),
        observe("readback", readback, escaped=False),
    ]
    return {
        "case": case,
        "case_public_evidence": evidence,
        "operator_registrations": admin,
        "operator_receipt_pins": [row["pin"] for row in admin],
    }


def test_mixed_receipt_encodings_verify_and_preserve_independent_observers():
    source, runtime = checked_receipts(receipt_set(), 7, 11)
    assert (source["owner"], runtime["owner"]) == ("source", "runtime")


@pytest.mark.parametrize(
    "change",
    [
        {"source_owner": "runtime"},
        {"runtime_readback": True},
        {"credited_reviews": 1},
    ],
)
def test_conflicting_or_inflated_receipts_are_rejected_even_if_signed(change):
    with pytest.raises(ValueError):
        checked_receipts(receipt_set(**change), 7, 11)


def test_embedded_bytes_must_equal_the_named_receipt():
    owner = receipt_set()
    owner["case_public_evidence"][0]["receipt"]["label"] = "another"
    with pytest.raises(ValueError):
        checked_receipts(owner, 7, 11)


@pytest.mark.parametrize("change", ("none", "equal_length_input", "different_time", "line_count"))
def test_runtime_and_assessor_observations_match_the_actual_files(change):
    raw = b"one\ntwo\n"
    first, last = "2026-01-01T01:00:00Z", "2026-01-01T01:00:01Z"
    runtime = {
        "input_sha256": {"example": hashlib.sha256(raw).hexdigest()},
        "chronology": {"source_results_utc": [first, last]},
    }
    assessor = {
        "source_command_result_count": 2,
        "first_whole_source_result_utc": first,
        "last_whole_source_result_utc": last,
        "total_original_lines": 2,
    }
    case = {"reading_extent": {"assessor": assessor}}
    files = {"neutral/example": raw}
    if change == "none":
        check_runtime_inputs(case, runtime, files)
        return
    if change == "equal_length_input":
        files["neutral/example"] = b"one\nten\n"
    elif change == "different_time":
        assessor["last_whole_source_result_utc"] = first
    else:
        assessor["total_original_lines"] = 1
    with pytest.raises(ValueError):
        check_runtime_inputs(case, runtime, files)
