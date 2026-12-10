"""Verify Task49 shared-document identity, terminal and evidence extent, December 2026."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import nonblind_six_axis_coverage_20261209 as core  # noqa: E402
from task18_deposit_assessments_20261210 import members  # noqa: E402
from verified_native_paired_json_20261210 import (  # noqa: E402
    OBSERVER,
    measure_chronology,
    named,
    paired,
    release_projection,
    verify,
)
from verified_native_scaffold_index_20261210 import CALLS, HASHES, tables  # noqa: E402


def test_shared_observer_selects_one_enrolled_row():
    rows = [{"case": "17"}, {"case": "57"}]
    assert paired(rows, "case", 17, [17,57]) == rows[0]
    for incorrect in (rows[:1], rows + rows[:1], [rows[0], rows[0]], [rows[0], {"case": "96"}]):
        with pytest.raises(ValueError):
            paired(incorrect, "case", 17, [17,57])


def test_observer_predecessor_names_and_hashes_stay_paired():
    refs = {"proof.json": {"sha256": "e" * 64}}
    valid = {"path": "private/proof.json", "sha256": "e" * 64}
    named(valid, "proof.json", refs)
    for other in (dict(valid, path="next.json"), dict(valid, sha256="c" * 64)):
        with pytest.raises(ValueError):
            named(other, "proof.json", refs)


def test_two_index_tables_keep_all_rows():
    first = "| " + " | ".join(CALLS) + " |\n| --- | --- | --- | --- | --- |\n| 1 | 8 | ee9ed4 | exit1 | utc |"
    second = "| " + " | ".join(HASHES) + " |\n| --- | --- |\n| left | right |"
    assert tables(first + "\n\n" + second)[0][0][3] == "exit1"
    for invalid in (first + "\n" + second, first + "\n\n" + second + "\n| extra |",
                    first + "\n\n" + second + "\n\n" + second):
        with pytest.raises(ValueError):
            tables(invalid)


@pytest.mark.parametrize("field", ["publications", "source_citation", "value", "unit"])
def test_blank_field_cannot_acquire_a_value(field):
    edge = {f"column{i}": "test" for i in range(7)} | {name: "" for name in ("publications", "source_citation", "value", "unit")}
    edge.update({f"blank{i}": "" for i in range(19)})
    observed = {k: v for k, v in edge.items() if v}
    observed["columns_8_through_30"] = "All empty, including publications, explicit source locator, unit and value."
    release_projection(edge, observed)
    with pytest.raises(ValueError, match="original field"):
        release_projection(edge, dict(observed, **{field: "unrecorded"}))
    edge[field] = observed[field] = "actually populated"
    with pytest.raises(ValueError, match="blank release columns"):
        release_projection(edge, observed)
    del observed["columns_8_through_30"]
    observed["extent"] = "Read all 30 original columns, including the 22 empty cells."
    release_projection(edge, observed)
    with pytest.raises(ValueError, match="number of empty release cells"):
        release_projection(edge, dict(observed, extent="Read 30 columns, including the 23 empty cells."))


def test_acceptance_and_completion_clocks_match_their_observed_events():
    clocks = [f"2026-12-10T00:00:{i:02}Z" for i in range(10)]
    start = {"native_started_at": clocks[0], "acceptance": {
        "measured_verification_clock": clocks[1], "actual_write_call_at": clocks[2],
        "write_result_at": clocks[3], "reopened_and_hashed_result_at": clocks[4],
        "first_scientific_input_call_at": clocks[5]}}
    final = {"completion_clock": clocks[7], "actual_completion_file_write_call_at": clocks[8], "native": {"timestamp": clocks[9]}}
    measure_chronology(clocks[1], start, clocks[6], clocks[7], final)
    with pytest.raises(ValueError, match="independently read acceptance clock"):
        measure_chronology(clocks[3], start, clocks[6], clocks[7], final)
    for wrong in (clocks[6], "2026-12-10T00:00:11Z"):
        with pytest.raises(ValueError, match="Native chronology"):
            measure_chronology(clocks[1], start, clocks[6], clocks[7], dict(final, actual_completion_file_write_call_at=wrong))


def test_retained_paired_native_readback():
    if not os.getenv("EDGEMECH_NATIVE_PAIRED_MANIFEST"):
        return
    manifest = Path(os.environ["EDGEMECH_NATIVE_PAIRED_MANIFEST"])
    refs, data = {}, {}
    for path, digest in members(manifest.read_bytes()).items():
        name = Path(path).name
        assert name not in refs
        data[name] = core.pinned(manifest.parent / path, digest)
        refs[name] = {"path": path, "sha256": digest}
    row = json.loads(data["ASSESSMENT.json"])
    number = row["ordinal"]
    cfg = {"roster": [160219, 7094918]}
    details = {}
    assert verify(cfg, data, refs, row, row, details) == (refs["RELEASE-ROW.tsv"]["sha256"], core.categories(row["axes"]))
    assert details["independent_disposition"]["observer_outer"]["exact_finish_time"] is None
    for field in ("case", "checks", "extent", "outer"):
        final = json.loads(data[OBSERVER[3]])
        case = next(entry for entry in final["cases"] if entry["case"] == str(number))
        if field == "case":
            case["case"] = str(7094918 if number == 160219 else 160219)
        elif field == "checks":
            del case["independent_saved_data_checks"]["all_input_hashes"]
        elif field == "extent":
            case["source_read_extent"]["actual_calls"] = []
        else:
            case["outer"]["handle"] += 1
        with pytest.raises(ValueError):
            verify(cfg, {**data, OBSERVER[3]: json.dumps(final).encode()}, refs, row, row, {})
