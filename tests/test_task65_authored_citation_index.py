"""Reject wrong occurrence bindings and keep native-only citations outside the direct count."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("extend_task65_authored_citations_20261210")


def row(n):
    return {"ordinal": n, "occurrence_id": f"id-{n}", "row_sha256": f"row-{n}"}


def source(n):
    return dict(row(n), eligible=True, already_observed=False, historical_overlap=False, frozen_overlap=False)


def fixture(reader):
    old = [row(n) for n in range(186)]
    receipt = dict(observed_authored_across_hosts=191, new_publicly_attested_originals=5,
                   rows=[source(1), *[source(n) for n in reader.REPORTS]])
    return old, receipt


def test_enrolment_subtracts_prior_members_by_ordinal_and_identity(reader):
    old, receipt = fixture(reader)
    ids = [int(line.split(b"\t")[0]) for line in reader.enroll(receipt, old).splitlines()]
    assert ids == sorted(reader.REPORTS)
    receipt["rows"][0]["occurrence_id"] = "other"
    with pytest.raises(ValueError, match="changed a previous identity"):
        reader.enroll(receipt, old)


@pytest.mark.parametrize("change", ["frozen", "duplicate", "missing"])
def test_ineligible_or_malformed_cohort(reader, change):
    old, receipt = fixture(reader)
    if change == "frozen":
        receipt["rows"][-1]["frozen_overlap"] = True
    elif change == "duplicate":
        receipt["rows"].append(receipt["rows"][-1])
    else:
        receipt["rows"].pop()
    with pytest.raises(ValueError):
        reader.enroll(receipt, old)


def test_native_route_counts_only_own_keys_and_originals(reader):
    direct = [dict(row(1), record_resolution="no_explicit_locator"), dict(row(2), record_resolution="no_explicit_locator")]
    mentions = [{"identity": {"acquisition_doi": "a"}}, {"identity": {"acquisition_doi": "b"}},
                {"identity": {"dataset_doi": "deposit"}}]
    native_rows = [dict(row(1), citation_records=[{"doi_occurrences": mentions}]), dict(row(2), citation_records=[])]
    comparison = reader.native_comparison({"rows": native_rows}, direct, {"b", "c"})
    assert comparison["tested_earlier_unresolved_originals"] == 2
    assert comparison["originals_with_acquisition_keys"] == 1
    assert comparison["additional_to_current_direct"] == ["a"]
    assert comparison["distinct_acquisition_in_union"] == 3
    with pytest.raises(ValueError, match="does not bind"):
        reader.native_comparison({"rows": native_rows + [native_rows[0]]}, direct, {"c"})
    direct[0]["record_resolution"] = "all_ids_have_raw_records"
    with pytest.raises(ValueError, match="does not bind"):
        reader.native_comparison({"rows": native_rows}, direct, {"c"})
