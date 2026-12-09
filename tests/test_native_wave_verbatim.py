import importlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
wave = importlib.import_module("wave_nonblind_decisions_20261209")
append = importlib.import_module("append_nonblind_assessments_20261209")

IDENTIFIER = "urn:kg-microbe:occurrence:v1:" + "a" * 64
LABELS = dict(
    claim="supported_with_qualification",
    literature="partially_supported",
    relation="supported_under_project_convention_only",
    subject="supported",
    object="supported",
    source_fidelity="supported_with_qualification",
)


def source(labels=LABELS, *, standardized=False):
    key, label, evidence = (
        ("axes", "category", "evidence") if standardized else ("decisions", "decision", "locators")
    )
    return {
        key: {
            axis: {
                label: value,
                "explanation": "original finding",
                "uncertainty": "case-specific",
                evidence: ["/source"],
            }
            for axis, value in labels.items()
        }
    }


def test_preserves_qualifications_and_axis_pointer():
    vector = wave.literal_decisions(source())
    assert vector["claim"] == "supported_with_qualification"
    assert vector["literature"] == "partially_supported"
    assert vector["relation"] == "supported_under_project_convention_only"
    ledger = {}
    entry = {
        "ordinal": 7,
        "occurrence_id": IDENTIFIER,
        "source": {"path": "case/X", "sha256": "a" * 64},
        "native": {"format": wave.FORMAT},
        "case_pointer": "",
        "supersedes_sha256": None,
        "role": "M5 independently accepted nonblind",
    }
    append.apply_version(ledger, {}, entry, vector)
    version = ledger[7]["versions"][0]
    assert version["axis_pointer"] == "/decisions"
    assert version["categories"] == vector
    assert version["category_vocabulary"] == "native_authored_verbatim"


def test_standardized_axis_validated_independently():
    labels = dict(
        claim="SUPPORTED_AS_STATED",
        literature="SUPPORTS",
        relation="CORRECT",
        subject="CORRECT",
        object="CORRECT",
        source_fidelity="SUPPORTED",
    )
    assert wave.literal_decisions(source(labels, standardized=True))["relation"] == "CORRECT"
    labels["literature"] = "supported_with_qualification"
    with pytest.raises(ValueError, match="invalid literature category"):
        wave.literal_decisions(source(labels, standardized=True))


@pytest.mark.parametrize("field", ["explanation", "uncertainty", "locators"])
def test_qualified_label_cannot_replace_its_explanation(field):
    record = source()
    record["decisions"]["claim"][field] = ""
    with pytest.raises(ValueError):
        wave.literal_decisions(record)


def test_both_containers_rejected():
    with pytest.raises(ValueError):
        wave.literal_decisions(source() | {"axes": {}})


@pytest.mark.parametrize("location,label_field", [("axes", "decision"), ("decisions", "category")])
def test_scoped_reader_preserves_source_location_and_exact_labels(location, label_field):
    record = source()["decisions"]
    for item in record.values():
        item[label_field] = item.pop("decision")
    document = {location: record}
    result = wave.literal_decisions(document, "/" + location)
    assert result["claim"] == LABELS["claim"]
    with pytest.raises(ValueError, match="pointer"):
        wave.literal_decisions(document, "/other")


def test_process_hold_is_required_even_when_all_source_work_passed(monkeypatch):
    n = 5986435
    text = (
        f"# Independent actual assessment readback, original {n}\n\n"
        "Reviewer /root/independent. PASS for evidence.\n\n"
        f"{IDENTIFIER} Startup scope caveat remains\n"
        + "\n".join(f"| {name} | {'f' * 64} |" for name in (*wave.FILES, "NATIVE-FINAL.md"))
    )
    monkeypatch.setitem(
        wave.SCOPED_REPORTS,
        n,
        (
            wave.core.sha(text.encode()),
            "unqualified_input_isolation_process_hold",
            "Startup scope caveat remains",
        ),
    )
    disposition = {
        "own_case_evidence_artifacts_and_native_terminal": "PASS",
        "unqualified_process_pass": False,
        "process_disposition": "unqualified_input_isolation_process_hold",
        "scope_finding_sha256": wave.INPUT_SCOPE[n][1],
        "root_triage_sha256": wave.TRIAGE_SHA,
    }
    actor, refs = wave.final_table(
        text, n, IDENTIFIER, report_format=wave.SCOPED_FORMAT, disposition=disposition
    )
    assert actor == "independent" and len(refs) == 7
    for change in (
        {"unqualified_process_pass": True},
        {"unqualified_process_pass": 0},
        {"process_disposition": "PASS"},
        {"scope_finding_sha256": "0" * 64},
    ):
        with pytest.raises(ValueError, match="disposition"):
            wave.final_table(
                text,
                n,
                IDENTIFIER,
                report_format=wave.SCOPED_FORMAT,
                disposition=disposition | change,
            )


@pytest.mark.parametrize("ordinal", [6594951, 6943894])
@pytest.mark.parametrize("field", ["independent_disposition", "decision_pointer"])
def test_scoped_entry_rejects_null_fields_before_reading_a_legacy_report(ordinal, field):
    proof = {
        "format": wave.SCOPED_FORMAT,
        "independent_disposition": {},
        "decision_pointer": "/axes",
    }
    proof[field] = None
    entry = {"ordinal": ordinal, "occurrence_id": IDENTIFIER, "native": proof}
    with pytest.raises(ValueError, match="disposition map"):
        wave.verify(None, entry, {}, lambda *_: pytest.fail("unqualified report read"))


@pytest.mark.parametrize("n", [6594951, 6943894])
def test_scoped_authority_cannot_be_downgraded_to_six_file_legacy_review(n):
    text = (
        f"# Independent actual assessment review: {n}\n\nReviewer /root/reader. {wave.PASS}\n\n"
        f"{IDENTIFIER}\n" + "\n".join(f"| {name} | {'f' * 64} |" for name in wave.FILES)
    )
    with pytest.raises(ValueError, match="Unregistered review format"):
        wave.final_table(text, n, IDENTIFIER)
    with pytest.raises(ValueError, match="type of independent disposition"):
        wave.final_table(text, n, IDENTIFIER, report_format=wave.SCOPED_FORMAT, disposition=None)


def test_writer_hash_must_be_owned_by_the_named_artifact():
    expected = {name: str(i) * 64 for i, name in enumerate(wave.FILES)}
    filenames = wave.FILES[:4]
    writer = {"reopened_files": [{"path": name, "sha256": expected[name]} for name in filenames]}
    wave.check_writer(writer, expected)
    writer["reopened_files"][0]["sha256"], writer["reopened_files"][1]["sha256"] = (
        writer["reopened_files"][1]["sha256"],
        writer["reopened_files"][0]["sha256"],
    )
    with pytest.raises(ValueError, match="file identity"):
        wave.check_writer(writer, expected)


@pytest.mark.parametrize(
    "change",
    [
        {"status": "failed"},
        {"axis_count": 5},
        {"axis_count": True},
        {"assessment_count": 0},
        {"decisions_reopened": ["claim"] * 6},
        {"assessment_sha256": "f" * 64},
        {"readback": {"path": "READBACK.json", "sha256": "f" * 64}},
    ],
)
def test_completion_rejects_contradictory_embedded_assertions(change):
    table = {name: str(i) * 64 for i, name in enumerate(wave.FILES)}
    end = {
        "status": "completed_one_private_nonblind_assessment",
        "axis_count": 6,
        "assessment_count": 1,
        "artifacts_sha256": {name: table[name] for name in wave.FILES[:-1]},
        "assessment": "ASSESSMENT.json",
    }
    wave.check_completed(end, table)
    with pytest.raises((ValueError, KeyError)):
        wave.check_completed(end | change, table)


def test_two_file_completion_binds_both_named_file_hashes():
    table = {name: str(i) * 64 for i, name in enumerate(wave.FILES)}
    end = {
        "status": "assessment_saved_and_author_readback_passed",
        "saved_decision_count": 6,
        "assessment": "ASSESSMENT.json",
        "assessment_sha256": table["ASSESSMENT.json"],
        "readback": "READBACK.json",
        "readback_sha256": table["READBACK.json"],
    }
    wave.check_completed(end, table)
    with pytest.raises(ValueError):
        wave.check_completed(end | {"assessment_sha256": end["readback_sha256"]}, table)


@pytest.mark.parametrize("invalid", [{"status": "failed"}, {"assessment_count": 0}])
def test_refreshed_final_table_does_not_override_failed_writer(invalid):
    text = review()
    table = wave.final_table(text, 7, IDENTIFIER)[1]
    end = {
        "status": "completed_one_private_nonblind_assessment",
        "axis_count": 6,
        "assessment_count": 1,
        "artifacts_sha256": {name: table[name] for name in wave.FILES[:-1]},
        **invalid,
    }
    bytes_written = json.dumps(end).encode()
    new_digest = wave.core.sha(bytes_written)
    refreshed = text.replace(table["completion.json"], new_digest)
    checked = wave.final_table(refreshed, 7, IDENTIFIER)[1]
    assert checked["completion.json"] == new_digest
    with pytest.raises(ValueError):
        wave.check_completed(json.loads(bytes_written), checked)


def test_swapped_session_identity_refused():
    thread, turn = "0" * 8 + "-1111-2222-3333-" + "4" * 12, "1" * 8 + "-2222-3333-4444-" + "5" * 12
    owner = {"native": {"thread": thread, "turn": turn}}
    wave.check_session(owner, {"thread": thread, "turn": turn}, f"{thread} {turn}")
    with pytest.raises(ValueError, match="thread identity"):
        wave.check_session(owner, {"thread": turn, "turn": thread}, f"{thread} {turn}")


def review():
    header = f"# Independent actual assessment review: 7\n\nReviewer /root/reader. {wave.PASS}.\n\n{IDENTIFIER}\n"
    return header + "\n".join(f"| {name} | {i:064x} |" for i, name in enumerate(wave.FILES))


@pytest.mark.parametrize("change", ["duplicate", "missing", "preparation", "other", "hold"])
def test_terminal_verdict_and_exact_artifact_table(change):
    original = review()
    assert len(wave.final_table(original, 7, IDENTIFIER)[1]) == 6
    if change == "duplicate":
        text = original + "\n" + original.splitlines()[-1]
    elif change == "missing":
        text = "\n".join(original.splitlines()[:-1])
    elif change == "preparation":
        text = original.replace("actual assessment review", "source preparation")
    elif change == "other":
        text = original.replace(IDENTIFIER, "elsewhere")
    else:
        text = original.replace(wave.PASS, "HOLD pending review")
    with pytest.raises(ValueError):
        wave.final_table(text, 7, IDENTIFIER)


@pytest.mark.parametrize(
    "other",
    [
        {"production_credit": 1},
        {"credit": {"production": 1}},
        {"calibration": 1},
        {"formal_scientific_credit": True},
        {"native_literal_proof_credit": 1},
        {"credit": {"canonical_SAVE": True}},
        {"credit": []},
    ],
)
def test_all_declared_credit_containers_are_checked(other):
    doc = {"credits": {"scientific_workflow": 0, "calibration": 0, "production": 0}}
    with pytest.raises(ValueError):
        wave.check_credit(doc | other)
    wave.check_credit(doc | {"credit": {"production": 0}, "production_credit": 0})


@pytest.mark.parametrize("wrong", [True, False, 1, None])
def test_native_credit_needs_explicit_zero(wrong):
    with pytest.raises(ValueError):
        wave.check_credit(
            {"credits": {"scientific_workflow": 0, "production": wrong, "calibration": 0}}
        )
