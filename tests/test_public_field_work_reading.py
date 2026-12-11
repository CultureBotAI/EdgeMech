"""Direct-work reading uses manually verified case evidence, independently of library holdings."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import index_public_field_work_reading_20261211 as report


def test_case_depth_and_held_body_do_not_confirm_either_work(tmp_path):
    public = {
        "cases": [
            {
                "ordinal": 42,
                "occurrence_id": "occ",
                "row_sha256": "row",
                "depth": "FULL_ARTICLE",
                "actual_personal_access": "selected methods text",
                "work": "compilation",
            }
        ]
    }
    raw = json.dumps(public).encode()
    (tmp_path / "public.json").write_bytes(raw)
    source = {
        "root": "returns",
        "path": "public.json",
        "format": "json",
        "sha256": report.digest(raw),
        "collection": "/cases",
        "ordinal_key": "ordinal",
        "extent_key": "depth",
        "row_key": "row_sha256",
    }
    record = {"kind": "pdf", "state": "verified_local_bytes"}
    holdings = {
        "binding_columns": [
            "ordinal",
            "occurrence_id",
            "row_sha256",
            "acquisition_work_doi",
            "field_pointer",
        ],
        "bindings": [
            ["42", "occ", "row", "primary", "/2"],
            ["42", "occ", "row", "compilation", "/3"],
        ],
        "catalogue_records_by_work_doi": {
            "primary": {"m1": [record], "m5": []},
            "compilation": {"m1": [], "m5": [record]},
        },
        "completed_host_measurements": {},
    }
    manifest = {
        "sources": {"public": source},
        "pilot_sources": ["public"],
        "holdings_sha256": "pin",
        "observations": [],
    }
    roots = {"returns": tmp_path}
    result = report.audit(holdings, manifest, roots, None)
    assert result["body_status"] == {"UNKNOWN": 2}
    assert result["held_body_unconfirmed"] == 2
    note = {
        "ordinal": 42,
        "doi": "compilation",
        "personal_body": "CONFIRMED_SELECTED_TEXT",
        "personal_complete_abstract": "UNKNOWN",
        "checks": [
            {"source": "public", "pointer": "/cases/0/ordinal", "equals": 42},
            {
                "source": "public",
                "pointer": "/cases/0/actual_personal_access",
                "equals": "selected methods text",
            },
            {"source": "public", "pointer": "/cases/0/work", "equals": "compilation"},
        ],
    }
    manifest["observations"].append(note)
    final = report.audit(holdings, manifest, roots, None)
    assert final["body_status"] == {"UNKNOWN": 1, "CONFIRMED_SELECTED_TEXT": 1}
    assert final["held_body_unconfirmed"] == 1
    assert final["works"] == report.audit(holdings, manifest, roots, "42")["works"]
    work_check = note["checks"].pop()
    with pytest.raises(ValueError, match="work identity"):
        report.audit(holdings, manifest, roots, None)
    note["checks"].append(work_check)
    extent_check = note["checks"].pop(1)
    with pytest.raises(ValueError, match="same-case"):
        report.audit(holdings, manifest, roots, None)
    note["checks"].insert(1, extent_check)
    note["checks"][1]["equals"] = "whole paper"
    with pytest.raises(ValueError, match="evidence value differs"):
        report.audit(holdings, manifest, roots, None)
    (tmp_path / "public.json").write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        report.audit(holdings, manifest, roots, None)


def test_conflicting_output_and_wrong_case_check_refused(tmp_path):
    target = tmp_path / "saved"
    report.write_once(target, b"first")
    report.write_once(target, b"first")
    with pytest.raises(ValueError, match="different bytes"):
        report.write_once(target, b"second")
    assert target.read_bytes() == b"first"
    with pytest.raises(ValueError, match="ordinal check"):
        report.check_observation({"ordinal": 42, "checks": []}, {})
    with pytest.raises(ValueError, match="escapes"):
        report.local_member(tmp_path, "../outside")


@pytest.mark.parametrize(
    ("field", "count", "body", "abstract"),
    [
        ("personal_article_bodies", 0, "CONFIRMED_SELECTED_TEXT", "UNKNOWN"),
        ("personal_complete_abstracts", 0, "UNKNOWN", "CONFIRMED_COMPLETE"),
        ("personal_complete_abstracts", 1, "UNKNOWN", "ZERO_CASE_WIDE"),
        ("personal_article_body_access", True, "EXPLICITLY_UNREAD", "UNKNOWN"),
    ],
)
def test_definitive_status_must_agree_with_its_public_counter(field, count, body, abstract):
    doc = {"original": 42, "doi": "10.1000/work", field: count}
    checks = [
        {"source": "public", "pointer": "/" + key, "equals": value} for key, value in doc.items()
    ]
    note = {
        "ordinal": 42,
        "doi": doc["doi"],
        "personal_body": body,
        "personal_complete_abstract": abstract,
        "checks": checks,
    }
    with pytest.raises(ValueError, match="contradicts"):
        report.check_observation(note, {"public": doc})
