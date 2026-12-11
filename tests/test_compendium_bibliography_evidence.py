"""Exercise separately owned row bibliography and the public source-delivery boundary."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compendium_bibliography_evidence_20261211 import (  # noqa: E402
    NEUTRAL,
    check_bibliography,
    check_runtime,
    delivered_files,
    digest,
)


def bibliography(data, line=3):
    return {"physical_line": line, "row_sha256": digest(data.splitlines(keepends=True)[2]),
            "file_sha256": digest(data), "fields": {"ref_id": "8", "ref_type": "doi", "reference": "doi.org/10.1234/demo"}}


TABLE = b"ref_id,ref_type,reference\n7,url,https://example.org/\n8,doi,doi.org/10.1234/demo\n"


def test_reference_table_typed_position_and_unique_owner():
    check_bibliography(TABLE, bibliography(TABLE))


@pytest.mark.parametrize("mutation", ["duplicate", "different_article", "float_position", "different_row"])
def test_altered_bibliographic_reference(mutation):
    data = TABLE + TABLE.splitlines(keepends=True)[2] if mutation == "duplicate" else TABLE
    item = bibliography(data, 3.0 if mutation == "float_position" else 3)
    if mutation == "different_article":
        item["fields"]["reference"] += "2"
    if mutation == "different_row":
        item["row_sha256"] = digest(b"other")
    with pytest.raises(ValueError):
        check_bibliography(data, item)


def delivery():
    files = {name: name.encode() for name in NEUTRAL}
    files["neutral_manifest"] = "".join(
        f"{digest(files[name])}  neutral/{name}\n" for name in sorted(NEUTRAL)
    ).encode()
    names = sorted(NEUTRAL)
    groups = [{"files": ns, "source_bytes": sum(len(files[n]) for n in ns), "whole_exact": True}
              for ns in (names[:2], names[2:])]
    return files, {"neutral_manifest_sha256": digest(files["neutral_manifest"]), "actual_source_delivery": {
        "groups": groups, "source_truncations": 0, "additional_positive_sources": 0, "source_recovery_required": False,
        "article_abstract_pdf_image_read": False, "upstream_whole_tables_generator_model_authorities_read": False}}


def test_recorded_delivery():
    files, case = delivery()
    assert set(delivered_files(case, files.__getitem__)) == NEUTRAL


@pytest.mark.parametrize("mutation", ["repeated", "read", "size_type", "changed"])
def test_delivery_scope(mutation):
    files, case = delivery()
    details = case["actual_source_delivery"]
    group = details["groups"][0]
    if mutation == "repeated":
        group["files"].append(group["files"][0])
    if mutation == "read":
        details["article_abstract_pdf_image_read"] = True
    if mutation == "size_type":
        group["source_bytes"] = float(group["source_bytes"])
    if mutation == "changed":
        files["PAPER-LOCATOR.md"] += b"additional"
    with pytest.raises(ValueError):
        delivered_files(case, files.__getitem__)


def runtime_example():
    ident = (5, "example", "row")
    fields = dict(original=5, status="accepted", assessment_scope={}, native_completion_utc="time",
                  outer_exit_code=0, ordinary_completion_delta=1, independent_result="passed", source_roles={},
                  source_extent_by_reader={}, actual_source_delivery={}, source_artifact_readback={},
                  independent_runtime_readback={}, source_limits=[])
    case = dict(fields, scientific_terminal="COMPLETE", occurrence=ident[1], release_row_sha256=ident[2],
                physical_release_line=6)
    runtime = dict(fields, physical_identity=dict(ordinal=5, occurrence_id=ident[1], row_sha256=ident[2]),
                   terminal=dict(native_task_complete_observed=True, same_native_session_and_turn=True,
                                 turn_completed_count=1, turn_failed_count=0, outer_exit_code=0))
    return case, runtime, ident


def test_real_projection_shape():
    check_runtime(*runtime_example())


@pytest.mark.parametrize("change", ["case_digest", "enrolled_digest", "failed_turn", "typed_exit"])
def test_divergent_projection(change):
    case, runtime, ident = runtime_example()
    if change == "case_digest":
        case["release_row_sha256"] = "other"
    if change == "enrolled_digest":
        runtime["physical_identity"]["row_sha256"] = "other"
    if change == "failed_turn":
        runtime["terminal"]["turn_failed_count"] = 1
    if change == "typed_exit":
        runtime["terminal"]["outer_exit_code"] = False
    with pytest.raises(ValueError):
        check_runtime(case, runtime, ident)


def test_other_bibliography_item_has_legacy_bytes():
    data = TABLE + b"9,text,\xabexample\xbb\n"
    check_bibliography(data, bibliography(data))
