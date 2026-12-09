"""Check #462 release and raw-record bindings before an appendix is emitted."""

import hashlib
import importlib
import json
from dataclasses import replace
from pathlib import Path

import pytest


@pytest.fixture
def exporter(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("export_identity_assessment_dois_20261209")


def fixture_case(case, path, owner):
    review = {
        "ordinal": case.ordinal,
        "occurrence_id": case.occurrence_id,
        "row_sha256": case.row_sha256,
        **owner,
    }
    data = json.dumps(review).encode()
    path.write_bytes(data)
    return replace(case, assessment_sha256=hashlib.sha256(data).hexdigest())


def test_all_reviewed_layouts_and_swapped_files(exporter, tmp_path):
    first, second, third = exporter.CASES
    layouts = (
        {"raw_provenance": {"index": first.raw_index, "record": first.bacdive_id}},
        {"source_evidence": {"raw_bacdive": {"record_index": second.raw_index,
                                             "bacdive_id": second.bacdive_id}}},
        {"native": {"raw": {"record_index": third.raw_index, "bacdive_id": third.bacdive_id}}},
    )
    files = [tmp_path / f"{c.ordinal}.json" for c in exporter.CASES]
    cases = [fixture_case(c, p, o) for c, p, o in zip(exporter.CASES, files, layouts, strict=True)]
    exporter.check_assessments(cases, files)
    with pytest.raises(ValueError, match="Wrong assessment file"):
        exporter.check_assessments(cases, files[::-1])
    with pytest.raises(ValueError, match="Expected 3 assessment files"):
        exporter.check_assessments(cases, files[:1])


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ({"ordinal": 7682713}, "Reviewed release occurrence"),
        ({"occurrence_id": "urn:other"}, "Reviewed release occurrence"),
        ({"row_sha256": "0" * 64}, "Reviewed release occurrence"),
        ({"raw_index": 12922}, "Reviewed BacDive record"),
        ({"bacdive_id": 13019}, "Reviewed BacDive record"),
    ],
)
def test_changed_case_table_cannot_relabel_valid_evidence(exporter, tmp_path, capsys,
                                                         changed, message):
    case = exporter.CASES[0]
    path = tmp_path / "assessment.json"
    owner = {"raw_provenance": {"index": case.raw_index, "record": case.bacdive_id}}
    bound = fixture_case(case, path, owner)
    with pytest.raises(ValueError, match=message):
        exporter.collect(tmp_path / "unread-raw", tmp_path / "unread-catalog",
                         [replace(bound, **changed)], [path])
    assert capsys.readouterr().out == ""


def test_changed_evidence_with_identical_identity_is_rejected(exporter, tmp_path):
    case = exporter.CASES[0]
    path = tmp_path / "assessment.json"
    owner = {"raw_provenance": {"index": case.raw_index, "record": case.bacdive_id}}
    bound = fixture_case(case, path, owner)
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Wrong assessment file"):
        exporter.check_assessments([bound], [path])
