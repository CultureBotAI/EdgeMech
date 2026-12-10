"""Check Task19 source boundaries, dual credit spellings and literal member pins."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import task19_deposit_assessments_20261210 as task19  # noqa: E402


def test_compatible_ordinal_aliases_must_identify_one_release_row():
    oid = "urn:kg-microbe:occurrence:v1:" + "b" * 64
    assert task19.identity({"row_number": 7, "occurrence_id": oid}) == (7, oid)
    for alternate in [8, 7.0, True]:
        with pytest.raises(ValueError):
            task19.identity({"original_row_number": 7, "ordinal": alternate, "occurrence_id": oid})


@pytest.mark.parametrize("bad", [1, False, 0.0])
@pytest.mark.parametrize("alias", ["scientific", "scientific_credit", "formal_scientific_credit"])
def test_rejects_conflicting_or_malformed_credit_even_in_a_nested_container(bad, alias):
    doc = {"credit": {"scientific": 0, "calibration": 0, "production": 0}}
    task19.check_zero(doc, required=True)
    doc["credits"] = {alias: bad}
    with pytest.raises(ValueError):
        task19.check_zero(doc, required=True)


def test_requires_every_registered_research_and_control_pin_once():
    inputs, controls = {"CASE.md": "1" * 64}, {"INPUTS.sha256": "2" * 64}
    research = f"{inputs['CASE.md']}  ../reviewer-input/CASE.md\n".encode()
    control = f"{controls['INPUTS.sha256']}  ../control/INPUTS.sha256\n".encode()
    task19.verify_evidence_pins(control + research, inputs, controls)
    for bad in [
        research,
        control + control,
        control + research + control,
        control + research.replace(b"CASE.md", b"OTHER.md"),
    ]:
        with pytest.raises(ValueError):
            task19.verify_evidence_pins(bad, inputs, controls)


def test_scoped_final_table_cannot_rebind_the_assessment_or_repeat_its_hash():
    names = [
        "ASSESSMENT.json",
        "completion.json",
        "REPORT.md",
        "READBACK.json",
        "NATIVE-FINAL.md",
        "EVIDENCE.sha256",
    ]
    refs = {name: {"sha256": str(i) * 64} for i, name in enumerate(names)}
    lines = [f"|{name}|{ref['sha256']}|" for name, ref in refs.items()]
    task19.signed_outputs("\n".join(lines), refs, names[-1])
    for bad in [lines[1:], lines + [lines[0]], [lines[0].replace("0", "a"), *lines[1:]]]:
        with pytest.raises(ValueError):
            task19.signed_outputs("\n".join(bad), refs, names[-1])
