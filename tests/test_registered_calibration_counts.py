"""Keep the two calibration denominators distinct and the private reads pinned."""
import hashlib
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/adhoc/audit_registered_calibration_counts_20261209.py"
spec = importlib.util.spec_from_file_location("registered_calibration_counts", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
count_final = audit.count_final
load_pinned = audit.load_pinned
original_pair_readback = audit.original_pair_readback


def fixture():
    axes = ["claim", "literature", "relation", "subject_node", "object_node", "source_fidelity"]
    modeling = axes[2:5]
    threshold = {"denominator": 2, "minimum": 1}
    protocol = {
        "axes": axes,
        "experimental_literature": {
            "applicable_case_ids": ["a"], "not_applicable_case_ids": ["b"], "denominator": 1},
        "thresholds": {
            "resolved_claims": {**threshold, "categories": ["SUPPORTED_AS_STATED"]},
            "resolved_source_fidelity": {**threshold, "categories": ["SUPPORTED"]},
            "resolved_modeling_per_axis": {**threshold, "axes": modeling, "categories": ["CORRECT", "INCORRECT"]}},
    }
    cases = [{"case_id": key, "assessments": [{"axis": axis, "category": "INDETERMINATE"}
                                              for axis in axes]} for key in ("a", "b")]
    return protocol, cases


def test_exercise_across_all_cases_requires_independent_claim():
    protocol, cases = fixture()
    claim, paper, relation, subject = cases[1]["assessments"][:4]
    claim.update(category="SUPPORTED_AS_STATED", assertion_basis="independent")
    paper.update(category="SUPPORTS")
    relation.update(category="INCORRECT")
    subject.update(category="INCORRECT")
    counts = count_final(cases, protocol)
    assert counts["applicable_literature"] == {"denominator": 1, "directional": 0}
    assert counts["exercise_label_ceilings"] == {
        "independent_directional_claim_with_directional_literature": 1, "case_with_incorrect_model": 1}
    claim["assertion_basis"] = "attributed"
    assert count_final(cases, protocol)["exercise_label_ceilings"][
        "independent_directional_claim_with_directional_literature"] == 0


def test_missing_and_duplicate_case_or_axis_rejected():
    protocol, cases = fixture()
    with pytest.raises(ValueError, match="Cohort"):
        count_final(cases[:1], protocol)
    with pytest.raises(ValueError, match="duplicate"):
        count_final(cases + cases[:1], protocol)
    cases[0]["assessments"].append(cases[0]["assessments"][0])
    with pytest.raises(ValueError, match="duplicate"):
        count_final(cases, protocol)


def test_unknown_and_unassessed_do_not_count_as_resolved():
    protocol, cases = fixture()
    cases[0]["assessments"][0]["category"] = "UNASSESSED"
    counts = count_final(cases, protocol)
    assert counts["unassessed"] == 1 and counts["authored_axes"] == 12
    assert all(item["numerator"] == 0 for item in counts["resolution"].values())


def test_pin_checked_before_parse(tmp_path: Path):
    path = tmp_path / "input.json"
    data = b'{"value": 1}'
    digest = hashlib.sha256(data).hexdigest()
    path.write_bytes(data)
    assert load_pinned(path, digest) == {"value": 1}
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        load_pinned(path, digest)


def test_original_pair_readback_requires_same_registration_and_distinct_original_roots():
    initial = {"consumer_execution": {"sha256": "a" * 64}, "original_seals": [{"root": "left"}, {"root": "right"}]}
    counts = {"exact_original_pairs_present": 20, "exact_original_pair_files_present": 40,
              "authored_json_hash_and_review_id_matches": 20, "pair_map_hash_and_byte_matches": 40, "pair_absences": 0}
    saved = {"parent_registration": {"sha256": "a" * 64}, "original_roots": {"b": "right", "a": "left"},
             "current_readback": counts}
    assert original_pair_readback(initial, saved) == counts
    saved["parent_registration"]["sha256"] = "b" * 64
    with pytest.raises(ValueError, match="registration"):
        original_pair_readback(initial, saved)
    saved["parent_registration"]["sha256"] = "a" * 64
    saved["original_roots"]["b"] = "other"
    with pytest.raises(ValueError, match="root set"):
        original_pair_readback(initial, saved)
    saved["original_roots"]["b"] = "left"
    initial["original_seals"][1]["root"] = "left"
    with pytest.raises(ValueError, match="root set"):
        original_pair_readback(initial, saved)
