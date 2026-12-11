"""Exercise independently re-pinned PMID-only reports through the verifier."""

import gzip
import hashlib
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    verify = importlib.import_module("verify_bacdive_pmid_only_items_20261211")
    item = "/0/Reference"
    record = {"General": {"BacDive-ID": 3}, "Reference": {"pubmed": 7}}
    monkeypatch.setattr(verify, "RECORDS", 1)
    monkeypatch.setattr(verify, "iter_records", lambda _: enumerate([record]))
    monkeypatch.setattr(verify, "doi_index", lambda _: ({}, {}))
    args = SimpleNamespace(
        include_item_presence=True,
        raw=None,
        catalog=None,
        pilot_item=item,
        paired=tmp_path / "paired.gz",
        exceptions=tmp_path / "exceptions.json",
        report=tmp_path / "report.gz",
    )
    args.paired.write_bytes(gzip.compress(b'{"doi_keys":{}}'))
    args.exceptions.write_bytes(b"[]")
    for attribute, file in [("PAIRED", args.paired), ("EXCEPTIONS", args.exceptions)]:
        monkeypatch.setattr(verify, attribute, hashlib.sha256(file.read_bytes()).hexdigest())
    summary = {
        "reference_doi_items": 1,
        "bibliography_doi_items": 0,
        "invalid_pmid_fields": 0,
        "items_with_pmid_and_typed_doi": 0,
        "items_without_valid_pmid": 0,
        "items_with_pmid_without_typed_doi": 1,
        "distinct_pmids_without_typed_doi_on_at_least_one_item": 1,
        "such_pmids_paired_somewhere_else_in_raw": 0,
        "such_pmids_absent_from_raw_paired_index": 1,
        "such_items_with_another_literal_doi_on_same_item": 0,
        "such_items_with_external_attribution": 0,
    }
    report = {
        "phase": "canary",
        "raw_sha256": verify.RAW_SHA,
        "paired_archive_sha256": verify.PAIRED,
        "exception_sha256": verify.EXCEPTIONS,
        "frozen_records_verified": 1,
        "summary": summary,
        "rows": [
            {
                "item": item,
                "bacdive_id": 3,
                "source_role": "reference",
                "pmids": ["7"],
                "pmid_fields": {"pubmed": 7},
                "doi_tokens_elsewhere_on_this_item": [],
                "external_attributions": [],
                "doi_keys_paired_with_pmid_on_other_items": {"7": []},
            }
        ],
    }

    def run():
        compressed = gzip.compress(json.dumps(report).encode())
        args.report.write_bytes(compressed)
        args.report_sha256 = hashlib.sha256(compressed).hexdigest()
        return verify.check(args)

    return report, run


def test_complete_report(candidate):
    _, run = candidate
    result = run()
    assert result["verified_items"] == 1
    assert result["identifier_presence_by_item_role"] == {
        "reference": {"both": 0, "doi_only": 0, "pmid_only": 1, "neither": 0},
        "bibliography": {"both": 0, "doi_only": 0, "pmid_only": 0, "neither": 0},
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("raw_sha256", "0" * 64),
        ("paired_archive_sha256", "a" * 64),
        ("exception_sha256", "b" * 64),
        ("frozen_records_verified", 1.0),
        ("frozen_records_verified", 2),
    ],
)
def test_wrong_declared_inputs_and_record_count(candidate, field, value):
    report, run = candidate
    report[field] = value
    with pytest.raises(ValueError):
        run()


@pytest.mark.parametrize("value", [1, False, 0.0])
def test_false_or_inexact_summary_count(candidate, value):
    report, run = candidate
    report["summary"]["such_pmids_paired_somewhere_else_in_raw"] = value
    with pytest.raises(ValueError, match="summary"):
        run()


@pytest.mark.parametrize(
    "field,value", [("bacdive_id", 4), ("bacdive_id", 3.0), ("pmid_fields", {"pubmed": 7.0})]
)
def test_wrong_item_owner_or_pmid_type(candidate, field, value):
    report, run = candidate
    report["rows"][0][field] = value
    with pytest.raises(ValueError, match="owner"):
        run()
