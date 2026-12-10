"""Bounded regressions for caller-issued case controls, raw rows and date metadata, December 2026."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_issued_reviews_20261210 as issued  # noqa: E402


@pytest.mark.parametrize("variant", ["genuine", "changed_task", "swapped", "extra", "lost_newline"])
def test_issuance_consumes_the_original_task_and_named_pins(variant):
    task = b"One original only.\n"
    controls = {"control/TASK-7-01.md": "a" * 64, "control/REGISTRATION-7-01.json": "b" * 64,
                "control/INPUTS.sha256": "c" * 64}
    text = task + b"\nIndependent caller-issued SHA256 bindings for this unchanged case task:\n"
    text += ("\n".join(f"{k} {v}" for k, v in controls.items()) + "\n").encode()
    text += (b"Verify these exact expected values before saved acceptance and scientific inspection. "
             b"This binding block adds no evidence, rating, quotation allowance or credit.\n")
    if variant == "changed_task":
        text = text.replace(b"One original", b"Two originals")
    elif variant == "swapped":
        text = text.replace(b"a" * 64, b"temp").replace(b"b" * 64, b"a" * 64).replace(b"temp", b"b" * 64)
    elif variant == "extra":
        text += b"Another instruction.\n"
    elif variant == "lost_newline":
        task += b"\n"
    if variant == "genuine":
        issued.check_issuance(task, text, controls)
    else:
        with pytest.raises(ValueError):
            issued.check_issuance(task, text, controls)


@pytest.mark.parametrize("layout", ["full", "populated", "named_blanks"])
@pytest.mark.parametrize("variant", ["genuine", "wrong_node", "extra_column", "different_raw", "different_producer"])
def test_source_release_projection_preserves_declared_values_and_blanks(layout, variant):
    names = ["subject", "predicate", "object"] + [f"field{i}" for i in range(27)]
    original = dict.fromkeys(names, "")
    original.update(subject="strain", predicate="has_quality", object="shape")
    nodes = ["id"] + [f"node{i}" for i in range(12)]
    data = {"EDGE-HEADER.tsv": issued.tsv(original), "RELEASE-ROW.tsv": issued.tsv(original.values()),
            "NODE-HEADER.tsv": issued.tsv(nodes), "PRODUCER-HEADER.tsv": issued.tsv(names[:13]),
            "PRODUCER-PROJECTION.tsv": issued.tsv(list(original.values())[:13])}
    for role in ("subject", "object"):
        data[f"RELEASE-{role.upper()}.tsv"] = issued.tsv([original[role]] + [""] * 12)
    if variant == "wrong_node":
        data["RELEASE-OBJECT.tsv"] = issued.tsv(["other"] + [""] * 12)
    elif variant == "different_producer":
        data["PRODUCER-PROJECTION.tsv"] = issued.tsv(["other"] + list(original.values())[1:13])
    inputs = {k: hashlib.sha256(v).hexdigest() for k, v in data.items()}
    view = dict(original) if layout == "full" else {k: v for k, v in original.items() if v}
    if layout == "named_blanks":
        view["empty_columns"] = [k for k, v in original.items() if not v]
    if variant == "extra_column":
        view["unregistered"] = "value"
    elif variant == "different_raw":
        inputs["RELEASE-ROW.tsv"] = "0" * 64
    if variant == "genuine":
        issued.verify_release(view, layout, data, inputs)
    else:
        with pytest.raises(ValueError):
            issued.verify_release(view, layout, data, inputs)


@pytest.mark.parametrize("variant", ["genuine", "different_original", "changed_semantics", "extra_path", "reversed",
                                     "swapped_documents", "wrong_measurement", "wrong_owner", "reused_turn",
                                     "duplicate_attestation", "missing_attestation"])
def test_day_label_addendum_preserves_original_science_and_two_paths(variant):
    oid = "urn:kg-microbe:occurrence:v1:" + "0" * 64
    row = {"ordinal": 7, "occurrence_id": oid, "axes": {}}
    patch_name, finding_name, revision, original = "patch.json", "finding.md", "correction.md", "final.md"
    names = ["ASSESSMENT.json", patch_name, finding_name, revision, original]
    refs = {name: {"sha256": str(i + 1) * 64} for i, name in enumerate(names)}
    cfg = {"files": [patch_name, finding_name, revision], "original_review": original,
           "measured_utc": "2026-12-10T06:29:41Z", "completed": "06:30:03.102Z"}
    patch = {"ordinal": 7, "occurrence_id": oid, "original_file": "ASSESSMENT.json",
             "original_sha256": refs["ASSESSMENT.json"]["sha256"], "corrected_utc": cfg["measured_utc"], "patch": []}
    for role in ("subject_node", "object_node"):
        value = f"September release {role}"
        row["axes"][role] = {"details": {"authority_version": "30 " + value}, "category": "CORRECT"}
        patch["patch"].append({"op": "replace", "path": f"/axes/{role}/details/authority_version", "value": value})
    finding = "ASSESSMENT.json, SHA256" + refs["ASSESSMENT.json"]["sha256"]
    session = "00000001-0000-0000-0000-000000000000"
    original_turn = "00000002-0000-0000-0000-000000000000"
    new_turn = "00000003-0000-0000-0000-000000000000"
    attestation = f"Same native UUID{session}; correction turn{new_turn} started06:29:09.329Z."
    correction = (f"{attestation}\nPASS for the additive correction to the two unsupported day labels. original finding{refs[finding_name]['sha256']} "
                  f"and final review{refs[original]['sha256']}. {patch_name}, SHA256{refs[patch_name]['sha256']} "
                  f"Native task_complete{cfg['completed']}; measured correction time is06:29:41Z.")
    final = f"{finding_name}, SHA{refs[finding_name]['sha256']}"
    if variant == "different_original":
        patch["original_sha256"] = "0" * 64
    elif variant == "changed_semantics":
        patch["patch"][0]["value"] += " other"
    elif variant == "extra_path":
        patch["patch"].append({"op": "replace", "path": "/axes/subject_node/category", "value": "INCORRECT"})
    elif variant == "reversed":
        patch["patch"].reverse()
    elif variant == "swapped_documents":
        correction = correction.replace("original finding", "final review", 1)
    elif variant == "wrong_measurement":
        correction = correction.replace("is06:29:41Z", "is06:30:03Z")
    elif variant == "wrong_owner":
        correction = correction.replace(f"UUID{session}", f"UUID{new_turn}")
    elif variant == "reused_turn":
        correction = correction.replace(f"turn{new_turn}", f"turn{original_turn}")
    elif variant == "duplicate_attestation":
        correction += "\n" + attestation
    elif variant == "missing_attestation":
        correction = correction.replace(attestation, "")
    data = {patch_name: json.dumps(patch).encode(), finding_name: finding.encode(), revision: correction.encode()}
    if variant == "genuine":
        result = issued.verify_version(cfg, data, refs, row, final, session, original_turn)
        assert result["scientific_version_increment"] == 0
        assert row["axes"]["subject_node"]["details"]["authority_version"].startswith("30 ")
    else:
        with pytest.raises(ValueError):
            issued.verify_version(cfg, data, refs, row, final, session, original_turn)
