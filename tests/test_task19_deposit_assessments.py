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


def test_lmg_v02_requires_the_versioned_directories_for_both_controls_and_sources():
    inputs, controls = {"CASE.json": "1" * 64}, {"INPUTS.sha256": "2" * 64}
    rows = (
        f"{'1' * 64}  ../reviewer-input-02/CASE.json\n{'2' * 64}  ../control-02/INPUTS.sha256\n"
    ).encode()
    task19.verify_evidence_pins(rows, inputs, controls, "-02")
    for earlier in (b"control-02", b"reviewer-input-02"):
        with pytest.raises(ValueError):
            task19.verify_evidence_pins(
                rows.replace(earlier, earlier[:-3]), inputs, controls, "-02"
            )


@pytest.mark.parametrize("change", ["category", "file_size", "missing_owner", "manifest", "failed"])
def test_lmg_v02_requires_saved_categories_terminal_and_readback_pins(change):
    data = {
        name: name.encode()
        for name in (
            "ASSESSMENT.json",
            "REPORT.md",
            "READBACK.json",
            "OWNER-ACCEPTANCE.md",
            "EVIDENCE-PINS.sha256",
        )
    }
    pins = {
        name: {"bytes": len(value), "sha256": task19.core.sha(value)}
        for name, value in data.items()
    }
    inputs, reg = {"RELEASE-ROW.tsv": "row"}, {"manifest_sha256": "manifest"}
    categories = {
        name: "sample"
        for name in (
            "claim",
            "literature",
            "relation",
            "subject_node",
            "object_node",
            "source_fidelity",
        )
    }
    common = {
        "verification_failures": [],
        "original_release_row_sha256": "row",
        "new_literal_quotations": 0,
    }
    end = dict(
        common,
        pins={n: pins[n] for n in ("ASSESSMENT.json", "REPORT.md", "READBACK.json")},
        manifest_sha256="manifest",
        status="completed_nonblind_assessment",
        verified_inputs=1,
        verified_category_paths=6,
    )
    readback = dict(
        common,
        output_pins={n: v for n, v in pins.items() if n != "READBACK.json"},
        registered_manifest_sha256="manifest",
        verified_category_paths={f"axes.{k}.category": v for k, v in categories.items()},
    )
    task19.verify_lmg_terminal(end, readback, data, categories, inputs, reg)
    if change == "category":
        readback["verified_category_paths"]["axes.literature.category"] = "other"
    elif change == "file_size":
        end["pins"]["READBACK.json"]["bytes"] = 0
    elif change == "manifest":
        readback["registered_manifest_sha256"] = "old"
    elif change == "missing_owner":
        del readback["output_pins"]["OWNER-ACCEPTANCE.md"]
    else:
        end["verification_failures"] = ["failed"]
    with pytest.raises(ValueError):
        task19.verify_lmg_terminal(end, readback, data, categories, inputs, reg)


def test_genuine_task18_canary_cannot_authorize_a_task19_manifest():
    directory = (
        Path(__file__).resolve().parents[1] / "docs/reviews/nonblind-census-manifests-20261209"
    )
    for name in ("15-task18-deposit-remainder.json", "16-task19-accession-canary.json"):
        task19.require_task18_predecessor(directory, (directory / name).read_bytes())
    stale = directory / "14-task18-deposit-canary.json"
    with pytest.raises(ValueError, match="complete Task18 predecessor"):
        task19.manifest(Path("unused"), stale, [6611523])
    with pytest.raises(ValueError, match="complete Task18 predecessor"):
        task19.prior_rows(
            Path("unused"), [({"sha256": task19.core.sha(stale.read_bytes())}, [])], {}, {}
        )


@pytest.mark.parametrize("change", ["missing", "occurrence", "row_sha", "old_version"])
def test_replay_requires_every_frozen_predecessor_and_its_versions(monkeypatch, tmp_path, change):
    import json

    old = {
        "ordinal": 10,
        "occurrence_id": "original",
        "row_sha256": "row-hash",
        "versions": [{"sha256": "decision"}],
    }
    monkeypatch.setattr(task19.core, "pinned", lambda *args: json.dumps({"rows": [old]}).encode())
    manifests = [({"sha256": task19.PREVIOUS_MANIFEST}, [])]
    ledger = {
        10: {"occurrence_id": "original", "versions": [{"sha256": "decision"}, {"sha256": "later"}]}
    }
    hashes = {10: "row-hash"}
    assert task19.prior_rows(tmp_path, manifests, ledger, hashes)[10] == old
    if change == "missing":
        ledger.clear()
    elif change == "occurrence":
        ledger[10]["occurrence_id"] = "other"
    elif change == "row_sha":
        hashes[10] = "other"
    else:
        ledger[10]["versions"][0]["sha256"] = "other"
    with pytest.raises(ValueError, match="predecessor occurrence"):
        task19.prior_rows(tmp_path, manifests, ledger, hashes)
