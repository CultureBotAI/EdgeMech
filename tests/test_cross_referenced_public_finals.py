"""Protect a previously completed source from reassignment at redelivery, 2026-12-12."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_cross_referenced_public_finals_20261212 import (  # noqa: E402
    check_locator,
    current_members,
    independent_pair,
    qualified_registration_pairs,
    sha,
)


@pytest.mark.parametrize("fault", ["swapped_readbacks", "repeated_pin", "credited_registration", "wrong_pin_index"])
def test_qualified_registration_and_readback_pairs(fault):
    entries = []
    for i in range(3):
        pin = {"path": f"registration-{i}", "bytes": 21, "sha256": sha(str(i).encode())}
        amounts = dict.fromkeys(["scientific_assessments", "scientific_credit", "census", "live_scheduler_edits", "new_acquisition"], 0)
        entries.append({"pin": pin, "receipt": {"increments": amounts}})
        target = dict(file=pin["path"], bytes=pin["bytes"], sha256=pin["sha256"])
        proof = dict(status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED", whole_bytes_and_JSON_reopened=True, target=target)
        entries.append({"pin": {"sha256": sha(str(i + 3).encode())}, "receipt": proof})
    owner = {"operator_registrations": entries, "operator_receipt_pins": [e["pin"] for e in entries]}
    qualified_registration_pairs(owner)
    if fault == "swapped_readbacks":
        entries[1]["receipt"], entries[3]["receipt"] = entries[3]["receipt"], entries[1]["receipt"]
    elif fault == "repeated_pin":
        entries[1]["pin"] = entries[0]["pin"]
    elif fault == "credited_registration":
        entries[0]["receipt"]["increments"]["census"] = 1
    else:
        owner["operator_receipt_pins"] = owner["operator_receipt_pins"][::-1]
    with pytest.raises(ValueError):
        qualified_registration_pairs(owner)


@pytest.mark.parametrize("change", ["equal-size", "missing", "extra", "different-name"])
def test_current_public_input_map_binds_exactly_the_staged_source_contents(change):
    staged = {"neutral/source.tsv": b"one", "neutral/header.tsv": b"name"}
    case = {"input_sha256": {"source.tsv": sha(b"one"), "header.tsv": sha(b"name")}}
    current_members(case, staged)
    if change == "equal-size":
        staged["neutral/source.tsv"] = b"two"
    elif change == "missing":
        del case["input_sha256"]["source.tsv"]
    elif change == "extra":
        case["input_sha256"]["additional.tsv"] = sha(b"unused")
    else:
        staged["neutral/renamed.tsv"] = staged.pop("neutral/source.tsv")
    with pytest.raises(ValueError, match="input_sha256"):
        current_members(case, staged)


def test_independent_descriptors_cannot_collapse_or_use_boolean_byte_count():
    source = {"bytes": 1, "sha256": "a" * 64}
    runtime = {"bytes": 2, "sha256": "b" * 64}
    independent_pair(source, runtime)
    with pytest.raises(ValueError):
        independent_pair(source, source)
    with pytest.raises(ValueError):
        independent_pair(source, dict(runtime, bytes=True))


@pytest.mark.parametrize("mutation", ["original", "reissued", "public_hash", "native_clock", "delivery", "limits"])
def test_cross_reference_requires_historical_file_identity_clock_and_reader(mutation):
    raw = b"sample public export"
    source, runtime = {"sha256": "a"*64, "bytes": 4}, {"sha256": "b"*64, "bytes": 5}
    case = dict(original=3, status="recorded", source_artifact_readback=source, independent_runtime_readback=runtime,
                actual_source_delivery={"whole": False}, source_limits=["selected pages"],
                native_completion_utc="t4", root_accepted_utc="t5", saved_completion_utc="t3", scientific_start_utc="t1")
    owner = {"saved_utc": "t6"}
    locator = dict(original=3, reissued=False, status="recorded", delivered_public_final=dict(bytes=len(raw), sha256=sha(raw)),
                   locator_authentication=dict(bytes=10, sha256="c"*64), actual_source_delivery=case["actual_source_delivery"],
                   source_artifact_readback=source, runtime_readback=runtime, limits=case["source_limits"],
                   published_dates=dict(final_saved_utc="t6", native_terminal_utc="t4", root_accepted_utc="t5",
                                        saved_completion_utc="t3", scientific_start_utc="t1", exact_outer_exit_utc="UNKNOWN"))
    check_locator(locator, case, owner, raw)
    if mutation == "public_hash":
        locator["delivered_public_final"]["sha256"] = "d"*64
    elif mutation == "native_clock":
        locator["published_dates"]["native_terminal_utc"] = "t5"
    elif mutation == "delivery":
        locator["actual_source_delivery"] = {"whole": True}
    else:
        locator[mutation] = {"original": 3.0, "reissued": True, "limits": []}[mutation]
    with pytest.raises(ValueError):
        check_locator(locator, case, owner, raw)
