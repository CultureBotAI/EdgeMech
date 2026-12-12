"""Check cutoff-specific scope and abstract versus body identity for the Task208 join."""

import importlib.util
from pathlib import Path

import pytest

FILE = Path(__file__).resolve().parents[1] / "scripts/adhoc/join_witness_plan_holdings_20261212.py"
spec = importlib.util.spec_from_file_location("plan_holdings", FILE)
join = importlib.util.module_from_spec(spec)
spec.loader.exec_module(join)


def plan(doi):
    return dict(
        doi=doi,
        supplied_strong="0",
        best_strong="1",
        best_ordinal="42",
        route="required_record",
        record="9",
    )


def test_unmeasured_key_stays_unknown_and_literal_overlap_preserves_holdings():
    obj = {"kind": "abstract", "object_sha256": "b" * 64, "size_bytes": 50}
    results = join.joined_rows(
        map(plan, ["a", "b", "c"]), {"a"}, {"a": {"m1": [obj], "m5": []}}, {"a", "b"}, None
    )
    assert results[0][5:] == ["native_and_external", 1, 0, "abstract", 0, 0, ""]
    assert results[1][5:] == ["external", 0, 0, "", 0, 0, ""]
    assert results[2][5:] == ["unmeasured", "", "", "", "", "", ""]


def reports():
    row = dict(doi="b", pmid="2", records=[], literal_overlap=False, alternate_spelling_lookups={})
    base = dict(table_sha256="f" * 64, external_works=1, literal_overlap=0)
    return (
        dict(base, node="m1", results=[dict(row, doi_match=False, pmid_match=False)]),
        dict(base, node="m5", results=[dict(row, doi_records=[], pmid_records=[])]),
    )


def test_external_reports_bind_both_identifiers_and_declared_population():
    m1, m5 = reports()
    assert join.external_keys(m1, m5, set()) == {"b"}
    with pytest.raises(ValueError, match="two host-specific"):
        join.external_keys(m1, m1, set())
    with pytest.raises(ValueError, match="row count"):
        join.external_keys(m1, dict(m5, external_works=2), set())
    m5["results"][0]["pmid"] = "3"
    with pytest.raises(ValueError, match="different ordered"):
        join.external_keys(m1, m5, set())


@pytest.mark.parametrize(
    "host,flag,value",
    [
        (0, "pmid_match", True),
        (1, "doi_records", ["found"]),
        (1, "alternate_spelling_lookups", {"alt": {"records": [], "doi_records": ["found"]}}),
    ],
)
def test_positive_typed_selector_rejected_with_empty_combined_records(host, flag, value):
    m1, m5 = reports()
    (m1, m5)[host]["results"][0][flag] = value
    with pytest.raises(ValueError, match="zero-match"):
        join.external_keys(m1, m5, set())


def test_missing_held_resource_rejected():
    bound = dict(
        resources={}, distinct_dois=1, dois_on_both_hosts=0, dois_with_pdf_or_fulltext_bytes=0
    )
    with pytest.raises(ValueError, match="saved holdings counts"):
        join.native_resources(bound)
