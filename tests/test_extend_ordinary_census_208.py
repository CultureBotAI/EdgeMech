"""Exercise the evidence boundary for a public ordinary-completion census return."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import extend_ordinary_census_208_20261211 as census  # noqa: E402


@pytest.mark.parametrize("source_hash", ["", "unavailable", "a" * 64])
def test_prior_native_completion_cannot_substitute_for_independent_source(source_hash):
    pins = {"assessment_sha256": "a" * 64, "native_final_sha256": "b" * 64,
            "source": source_hash, "runtime": "c" * 64}
    with pytest.raises(ValueError, match="Missing or conflated"):
        census.evidence(1, pins, "source", "runtime", "2026-12-11T02:00:00Z", "limited packet", "complete")


def test_retains_both_independent_references_and_process_disposition():
    pins = {"assessment_sha256": "a" * 64, "native_final_sha256": "b" * 64,
            "source": "c" * 64, "runtime": "d" * 64}
    row = census.evidence(1, pins, "source", "runtime", "2026-12-11T02:00:00Z", "limited packet",
                          {"note": "retained comparison correction"})
    assert row["independent_source_artifact_sha256"] == pins["source"]
    assert row["independent_native_linkage_sha256"] == pins["runtime"]
    assert row["process"] == {"note": "retained comparison correction"}


def test_single_case_cli_needs_only_earlier_inputs(tmp_path, monkeypatch):
    case = {"ordinal": 7, "occurrence_id": "occurrence7", "row_sha256": "f" * 64,
            "eligible": True, "frozen_overlap": False, "historical_overlap": False}
    inputs = {
        "previous": {"rows": []}, "pilot_physical": {"rows": [case]},
        "prior_status": {"original": 7, "ordinary_completion": {"assessed_axes": 6,
                        "required_detail_fields": 19, "status": "bounded"},
                        "native_completion": {"saved_final_and_native_response_equal": True, "task_complete_utc": "utc"},
                        "outer_execution": {"exit_code": 0}, "source_access_and_limits": "packet",
                        "exact_pins": {"assessment_sha256": "a" * 64, "native_final_sha256": "b" * 64,
                                "accepted_source_review_sha256": "c" * 64,
                                "independent_native_output_linkage_review_sha256": "d" * 64}},
    }
    out = tmp_path / "pilot.json"
    argv = ["reader", "--root", str(tmp_path), "--census", str(tmp_path), "--out", str(out), "--pilot"]
    for name, doc in inputs.items():
        path = tmp_path / name
        data = json.dumps(doc).encode()
        path.write_bytes(data)
        monkeypatch.setitem(census.PINS, name, hashlib.sha256(data).hexdigest())
        argv.extend(["--" + name.replace("_", "-"), str(path)])
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(census, "release_sources", lambda root, shards, records:
                        ([{**r, "historical_overlap": False} for r in records.values()], {}, 0))
    census.main()
    saved = json.loads(out.read_bytes())
    assert list(saved["input_sha256"]) == sorted(inputs)
    assert [row["ordinal"] for row in saved["newly_enrolled"]] == [7]
