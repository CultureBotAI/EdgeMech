"""Exercise host boundaries, catalogue-only rows, and exact external selectors."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import bacdive_reviewer_holdings_20261212 as holdings  # noqa: E402


def native():
    doi, _ = holdings.CONTROL
    first = dict(matching_dois=[doi], kind="fulltext", state="verified_local_bytes",
                 record_sha256=holdings.CONTROL_RECORD, object_sha256=holdings.CONTROL_OBJECT, size_bytes=141076)
    other = dict(first, matching_dois=["10.1000/example", "10.1000/alias"], kind="supplement",
                 state="catalog_only", record_sha256="1" * 64)
    objects = [first, other]
    encoded = json.dumps(objects, sort_keys=True, separators=(",", ":")) + "\n"
    boundary = dict(native_finished="2026-12-12T08:45:25.808798Z",
                    full_report_sha256="14c9d5f0254022f9b21b5d2406d80ba227b333bb81a36ad3e2f7b2e05787326b",
                    owner_compared_06_to_08_utc="2026-12-12T08:49:41Z",
                    ordered_objects_jq_cS_lf_sha256=holdings.digest(encoded.encode()))
    report = dict(host="m5", selected_roster_keys=3, roster_sha256=holdings.PINS[holdings.ROSTER],
                  objects=objects, finished="2026-12-12T06:09:23.750337+00:00")
    return report, boundary, {doi, "10.1000/example", "10.1000/alias"}


def test_native_record_aliases_and_catalogue_state_keep_08_evidence_date():
    report, bound, roster = native()
    rows = holdings.native_rows("m5", report, bound, roster)
    assert [(r[1], r[2], r[3]) for r in rows[1:]] == [
        ("10.1000/example", "catalog_only", "supplement"),
        ("10.1000/alias", "catalog_only", "supplement"),
    ]
    assert rows[0][5:7] == (holdings.CONTROL_OBJECT, 141076)
    assert {r[7] for r in rows} == {bound["native_finished"]}


def test_m5_object_array_and_owner_observation_must_both_match():
    report, bound, roster = native()
    with pytest.raises(ValueError, match="06-to-08"):
        holdings.native_rows("m5", report, {**bound, "owner_compared_06_to_08_utc": ""}, roster)
    report["objects"].reverse()
    with pytest.raises(ValueError, match="ordered objects"):
        holdings.native_rows("m5", report, bound, roster)


def test_m1_typed_flags_follow_the_exact_selector_not_an_alternate():
    doi, pmid = holdings.FIRST
    row = dict(doi=doi, pmid=pmid, doi_match=False, pmid_match=True,
               records=[{"matched": ["doi:10.1000/other", "pmid:" + pmid]}])
    assert holdings.selector_flags("m1", row) == (False, True)
    with pytest.raises(ValueError, match="typed"):
        holdings.selector_flags("m1", dict(row, doi_match=0))
    with pytest.raises(ValueError, match="disagree"):
        holdings.selector_flags("m1", dict(row, doi_match=True))


def test_m5_uses_record_lists_assigned_to_each_exact_selector():
    row = dict(doi_records=[], pmid_records=[holdings.CONTROL_RECORD],
               records=[dict(record_sha256=holdings.CONTROL_RECORD)],
               alternate_spelling_lookups={"other": True})
    assert holdings.selector_flags("m5", row) == (False, True)
    with pytest.raises(ValueError, match="record arrays"):
        holdings.selector_flags("m5", dict(row, doi_records="false"))
    with pytest.raises(ValueError, match="record arrays"):
        holdings.selector_flags("m5", dict(row, doi_records=["1" * 64]))


def test_external_rows_keep_per_selector_clock_and_reject_duplicate_pairs():
    doi, pmid = holdings.CONTROL
    control = dict(doi=doi, pmid=pmid, doi_records=[holdings.CONTROL_RECORD],
                   pmid_records=[holdings.CONTROL_RECORD], records=[dict(
                       record_sha256=holdings.CONTROL_RECORD, object_sha256=holdings.CONTROL_OBJECT,
                       size_bytes=141076, state="verified_local_bytes", kind="fulltext")])
    first = dict(doi=holdings.FIRST[0], pmid=holdings.FIRST[1], doi_records=[], pmid_records=[], records=[])
    actual = dict(first, literal_overlap=False, measured_at_utc="2026-12-12T05:16:09.677588+00:00")
    directory = holdings.EXT["m5"]
    full = dict(node="m5", table_sha256=holdings.V10, catalog_sha256="catalog",
                selectors_sha256=holdings.PINS[holdings.SELECTORS],
                first_sha256=holdings.PINS[directory + "/first.json"],
                positive_sha256=holdings.PINS[directory + "/positive.json"], results=[actual])
    inputs = (dict(host="m5", catalog_sha256="catalog", result=control),
              dict(host="m5", catalog_sha256="catalog", result=first), {holdings.FIRST: False})
    assert holdings.external_rows("m5", full, *inputs) == [
        ("m5", *holdings.FIRST, False, False, "2026-12-12T05:16:09.677588Z")]
    with pytest.raises(ValueError, match="repeated"):
        holdings.external_rows("m5", dict(full, results=[actual, actual]), *inputs)
    with pytest.raises(ValueError, match="classified"):
        holdings.external_rows("m5", dict(full, results=[dict(actual, literal_overlap=True)]), *inputs)
