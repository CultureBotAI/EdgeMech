import importlib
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


@pytest.mark.parametrize("wrong", [True, False, 1, None])
def test_native_credit_needs_explicit_zero(wrong):
    with pytest.raises(ValueError):
        wave.check_credit(
            {"credits": {"scientific_workflow": 0, "production": wrong, "calibration": 0}}
        )
