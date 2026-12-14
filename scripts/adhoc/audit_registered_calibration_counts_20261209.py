"""Project the registered December 7 calibration's neutral receipts to counts only.

2026-12-09. Inputs are eight pinned coordinator files. Output is aggregate JSON
on stdout. This observer never reads the reviewer roots or executes a finalizer.
"""
import argparse
import hashlib
import json
from pathlib import Path


PINS = {
    "protocol": "d24b9e1e9833d70407bf06a04ae6c0ff92f5564149a3b51e6402e5416e866517",
    "manifest": "05a8132a6d86e84ced1580bbd88204df0881d40bfff9226ee6deedef40ef9750",
    "initial": "52001cd8be5f31225b402a3276091ebbbfb6ad1dd933320382dc1376c28b0076",
    "initial_acceptance": "0637add9f9558333ec36e2e37712034bb83337d73a8df44ac0439fc7b65ccaee",
    "prepared": "51fc203a84311c725078a13e62d3a33a7c8b09abdd61f10f762100e14d3587d6",
    "validated": "17fef7870af48a1dc52b44012e08e270ec56a29c70a888ffe4eb412bad643da3",
    "final_acceptance": "f530e549c7eb60912b70a29f07c226b6e116623bf50ec054513980b587f2d7ad",
    "saved_originals": "fc76176c4580be490422abfdc658f9587c14c1814dcf13dd5a85be24d215b688",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_pinned(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, "Source digest mismatch")
    return json.loads(data)


def matrix(cases, axes):
    result = {}
    for case in cases:
        case_id = case["case_id"]
        rows = {item["axis"]: item for item in case["assessments"]}
        require(case_id not in result and len(rows) == len(case["assessments"])
                and set(rows) == set(axes), "Incomplete or duplicate case/axis")
        result[case_id] = rows
    return result


def count_final(cases, protocol):
    thresholds = protocol["thresholds"]
    axes = protocol["axes"]
    by_case = matrix(cases, axes)
    literature = protocol["experimental_literature"]
    applicable = set(literature["applicable_case_ids"])
    other = set(literature["not_applicable_case_ids"])
    require(not applicable & other and len(applicable) == literature["denominator"]
            and applicable | other == set(by_case), "Cohort differs from protocol")
    directional = {"SUPPORTS", "REFUTES", "CONFLICTING"}
    claim = thresholds["resolved_claims"]
    fidelity = thresholds["resolved_source_fidelity"]
    modeling = thresholds["resolved_modeling_per_axis"]
    relevant = {"claim": claim, "source_fidelity": fidelity}
    relevant.update({axis: modeling for axis in modeling["axes"]})
    authored = sum(len(row) for row in by_case.values())
    return {
        "cases": len(cases), "authored_axes": authored,
        "unassessed": sum(item["category"] == "UNASSESSED" for row in by_case.values() for item in row.values()),
        "resolution": {axis: {
            "numerator": sum(row[axis]["category"] in threshold["categories"] for row in by_case.values()),
            "denominator": threshold["denominator"], "minimum": threshold["minimum"]}
            for axis, threshold in relevant.items()},
        "applicable_literature": {"denominator": len(applicable),
            "directional": sum(by_case[cid]["literature"]["category"] in directional for cid in applicable)},
        "exercise_label_ceilings": {
            # The frozen exercise gate has no seven-case filter. Evidence replay is a further requirement.
            "independent_directional_claim_with_directional_literature": sum(
                row["claim"]["category"] in claim["categories"]
                and row["claim"].get("assertion_basis", "independent") == "independent"
                and row["literature"]["category"] in directional for row in by_case.values()),
            "case_with_incorrect_model": sum(any(row[axis]["category"] == "INCORRECT"
                for axis in modeling["axes"]) for row in by_case.values())},
    }


def original_pair_readback(initial, saved):
    roots = list(saved["original_roots"].values())
    compared = [item["root"] for item in initial["original_seals"]]
    parent = saved["parent_registration"]["sha256"]
    require(parent and parent == initial["consumer_execution"]["sha256"],
            "Original pair registration differs from comparison")
    require(len(roots) == len(compared) == len(set(roots)) == 2
            and all(isinstance(root, str) and root for root in roots)
            and set(roots) == set(compared), "Original pair root set differs from comparison")
    return {key: saved["current_readback"][key] for key in (
        "exact_original_pairs_present", "exact_original_pair_files_present",
        "authored_json_hash_and_review_id_matches", "pair_map_hash_and_byte_matches", "pair_absences")}


def audit(sources):
    protocol, manifest = sources["protocol"], sources["manifest"]
    initial, acceptance = sources["initial"], sources["initial_acceptance"]
    validated, final_acceptance = sources["validated"], sources["final_acceptance"]
    stage = validated["stage_result"]
    require([f["sha256"] for f in manifest["files"] if f["role"] == "protocol"] == [PINS["protocol"]]
            and manifest["thresholds_changed"] is False, "Protocol binding differs")
    require(acceptance["accepted"] and acceptance["actual_compare_calls"] == 1
            and acceptance["recorded_comparison"]["sha256"] == PINS["initial"]
            and initial["manifest"]["sha256"] == PINS["manifest"], "Initial binding differs")
    require(final_acceptance["accepted"] and final_acceptance["native_final_validation_calls"] == 1
            and final_acceptance["result"]["sha256"] == PINS["validated"]
            and stage["manifest"]["sha256"] == PINS["manifest"]
            and stage["audit"]["sha256"] == PINS["prepared"], "Final binding differs")
    final_cases = stage["matrix"]["cases"]
    final_rows = matrix(final_cases, protocol["axes"])
    require(final_rows == matrix(sources["prepared"]["final_cases"], protocol["axes"])
            and set(final_rows) == {c["case_id"] for c in manifest["cases"]},
            "Prepared and validated assessments or registered cases differ")
    require(initial["round_id"] == manifest["round_id"] == stage["matrix"]["round_id"],
            "Round identity differs")
    critical = initial["critical_errors"]
    require(set(critical) == set(protocol["thresholds"]["critical_overclaims"]["classes"]),
            "Critical label classes differ")
    return {
        "schema": "edgemech-registered-calibration-counts/1",
        "round_id": manifest["round_id"], "input_sha256": PINS,
        "initial": {
            "same_model": initial["same_model"], "gates": initial["initial_gates"],
            "resolution_per_reader": list(initial["initial_resolution_counts_not_final_gates"].values()),
            "directional_per_reader": [{k: row[k] for k in ("exact_directional", "experimental_denominator")}
                                       for row in initial["literature_counts"].values()],
            "disagreements": len(initial["disagreements"]), "critical_label_classes": critical,
        },
        "final": count_final(final_cases, protocol),
        "original_pair_readback": original_pair_readback(initial, sources["saved_originals"]),
        "formal_gate_verdict_issued_by_this_audit": False,
        "calibration_credit": stage["calibration_credit"], "production_credit": stage["production_credit"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for role in PINS:
        parser.add_argument("--" + role.replace("_", "-"), required=True, type=Path)
    args = parser.parse_args()
    inputs = {role: load_pinned(getattr(args, role), digest) for role, digest in PINS.items()}
    print(json.dumps(audit(inputs), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
