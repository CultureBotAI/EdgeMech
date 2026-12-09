"""Prevent type-coercion of original source locators in the #394 independent reader."""

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pytest


@pytest.fixture
def example(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    check = importlib.import_module("verify_unsupported_strain_sources_20261209")
    term = "kgmicrobe.strain:ABC-123-01"
    raw = (term + "\tNCBITaxon:1\t\n").encode()
    row = {"ordinal": 1, "row_sha256": check.lookup.digest(raw), "endpoints": {"subject": term},
           "explicit_locator": False}
    original = {"row_number": 1, "source_row": raw}
    census = {"source": {"header": ["subject", "object", "publications"]},
              "partitions": [{"first_row": 1}]}
    reader = SimpleNamespace(census=census, ends=[1], shard=lambda _: (pa.Table.from_pylist([original]), b"\1"))
    pf = {"partitions": [{"partition": 0, "counts": {"unsupported_only": 1}}]}
    monkeypatch.setattr(check.lookup, "checked", lambda path, sha: json.dumps(
        {check.PREFILTER: pf, check.lookup.CENSUS: census, check.lookup.SCOPE: {}}[sha]).encode())
    monkeypatch.setattr(check.lookup, "ReleaseLookup", lambda *args: reader)
    monkeypatch.setattr(check, "iter_records", lambda path: [(1, {
        "General": {"BacDive-ID": 17},
        "External links": {"culture collection no.": "OTHER 1, ABC 123-01"},
    })])
    report = {
        "phase": "full", "census_sha256": check.lookup.CENSUS, "scope_sha256": check.lookup.SCOPE,
        "release_member_sha256": check.lookup.MEMBER, "prefilter_sha256": check.PREFILTER,
        "raw_bacdive_sha256": check.lookup.RAW, "index_sha256": check.INDEX,
        "index_receipt_sha256": check.INDEX_RECEIPT, "partitions": [0], "occurrences": 1,
        "by_endpoint_disposition": {"one_raw_record_one_literal": 1}, "explicit_locators": 0,
        "distinct_endpoint_spellings": 1, "rows": [row],
        "scientific_review_credit": 0, "additional_bibliographic_coverage_awarded": 0,
        "spellings": check.raw_spellings(tmp_path, {term}),
    }

    def verify():
        path = tmp_path / "candidate.json"
        path.write_text(json.dumps(report))
        return check.verify(path, tmp_path, tmp_path, tmp_path, tmp_path, "full")

    return report, term, verify


@pytest.mark.parametrize("field", ["source_index", "bacdive_id", "token_index", "explicit_locator",
                                   "partition", "ordinal", "credit"])
def test_reject_changed_source_scalar_type(example, field):
    report, term, verify = example
    assert verify()["verification"] == "passed"
    source = report["spellings"][term]["raw_records"][0]
    if field == "source_index":
        source["index"] = 1.0
    elif field == "bacdive_id":
        source["bacdive_id"] = 17.0
    elif field == "token_index":
        source["tokens"][0]["token_index"] = True
    elif field == "explicit_locator":
        report["rows"][0]["explicit_locator"] = 0
    elif field == "partition":
        report["partitions"] = [False]
    elif field == "ordinal":
        report["rows"][0]["ordinal"] = True
    else:
        report["scientific_review_credit"] = False
    with pytest.raises(ValueError):
        verify()
