"""Compare externally pinned context seals using the existing typed replay gates.

2026-12-06, issues #220/#228/#267. Inputs are the exact frozen manifest and
separate original reviewer seal pins. Output is an in-memory comparison only.
The three explicit inspection profiles follow the maintained context sealer;
this dispatcher neither registers a profile nor grants scientific admission.
"""
from __future__ import annotations

from pathlib import Path

import calibration_round_20261116 as rounds

HELPER = "scripts/adhoc/compare_scientific_context_20261202.py"
SCHEMA = "edgemech-supplemental-context-initial-comparison/v1-candidate"
# Fixed maintained semantics, not another matrix/schema framework.
require, text, digest = rounds.require, rounds.text, rounds.digest
verify, baseline, freeze = rounds.verify, rounds.baseline, rounds.freeze
PROTOCOL, COHORT, PINS = rounds.PROTOCOL, rounds.COHORT, rounds.PINS
_compare_checked = rounds._compare_checked

def compare_v4(root, *, manifest_pin, reviewers):
    """Compare two externally pinned original v4 seals; never issue bindings.

    Issue220/228/267, 2026-12-01. The fixed maintained sealer replays each
    complete original ten-case set. Distinct bound identities and roots do
    not establish blind independence or attest a live reviewer process.
    """
    import seal_scientific_context_initial_20261202 as initial

    reader = initial.binding.Reader(root)
    manifest = reader.json(manifest_pin)
    replay = verify(reader.root, manifest_pin["path"])
    protocol, _ = baseline(reader.root)
    helper_path = HELPER
    frozen = {item["path"]: item for item in manifest["files"]}
    require(helper_path in frozen and frozen[helper_path]["sha256"]
            == digest(Path(__file__).read_bytes()), "Comparison implementation is not frozen")
    for item in manifest["files"]:
        reader.raw({key: item[key] for key in ("path", "sha256")})
    initial.binding.closed(reviewers, {"reviewer-a", "reviewer-b"}, "v4 comparison reviewers")
    roots = []
    for slot in ("reviewer-a", "reviewer-b"):
        item = initial.binding.closed(reviewers[slot], {"root", "seal"}, "v4 original seal reference")
        original_root = Path(text(item["root"], "original reviewer root"))
        require(original_root.is_absolute() and ".." not in original_root.parts
                and str(original_root.resolve()) == item["root"] and original_root.is_dir(),
                "Original reviewer root must be exact")
        initial.binding.pin(item["seal"])
        roots.append(original_root)
    require(not roots[0].is_relative_to(roots[1]) and not roots[1].is_relative_to(roots[0]),
            "Original reviewer roots overlap")
    checked, matrices, labels, inputs = [], [], [], []
    common_selector = None
    common_profile = None
    for slot, original_root in zip(("reviewer-a", "reviewer-b"), roots, strict=True):
        seal_pin = reviewers[slot]["seal"]
        source = initial.binding.Reader(original_root)
        document = source.json(seal_pin)
        require(document["manifest"] == manifest_pin and document["reviewer_slot"] == slot
                and document["review_profile"] in {
                    initial.binding.local.adapter.PROFILE,
                    initial.binding.local.adapter.UNION_PROFILE,
                    initial.binding.local.adapter.NONPAPER_PROFILE,
                },
                "Original seal profile/manifest/slot differs")
        initial.binding.pin(document["selector"])
        if common_selector is None:
            common_selector = document["selector"]
            common_profile = document["review_profile"]
        require(document["selector"] == common_selector and document["review_profile"] == common_profile,
                "Original seals use different execution selectors")
        require(source.json(manifest_pin) == manifest, "Original frozen manifest differs")
        result = initial.check_v4(original_root, seal_pin=seal_pin)
        require(result["status"] == "V4_INITIAL_SEAL_CHECKED_NOT_ADMITTED"
                and result["cases"] == 10 and result["authored_axes"] == 60
                and result["native_admission"] is False and result["scientific_approval"] is False
                and result["calibration_credit"] == result["production_credit"] == 0
                and result["canonical_persistence"] == "not_attempted",
                "Unexpected complete v4 seal check")
        actual, matrix, receipt_pin = initial._v4_outputs(original_root, seal_pin)
        require(actual == document and result["seal"] == seal_pin
                and result["matrix"] == document["matrix"] and result["receipt"] == receipt_pin,
                "Original v4 seal changed during comparison")
        source.json(document["matrix"])
        source.json(receipt_pin)
        for item in document["inputs"]:
            source.raw(item)
        labels.append(initial.validate_typed_matrix(original_root, manifest_pin["path"], matrix, document["validations"]))
        matrices.append(matrix)
        checked.append({"slot": slot, "root": str(original_root), "seal": dict(seal_pin),
                        "matrix": dict(document["matrix"]), "receipt": receipt_pin,
                        "original_saved_at": document["saved_at"], "check": result})
        inputs.append((source, document))
    result = _compare_checked(matrices[0], labels[0], matrices[1], labels[1], replay, protocol,
                              [{"root": item["root"], **item["matrix"]} for item in checked])
    for source, document in inputs:
        initial._v4_recheck(source.root, document)
        source.recheck()
    reader.recheck()
    require(digest(Path(__file__).read_bytes()) == frozen[helper_path]["sha256"],
            "Comparison implementation changed")
    return {**result, "schema": SCHEMA,
            "review_profile": common_profile,
            "manifest": dict(manifest_pin), "selector": dict(common_selector), "original_seals": checked,
            "scope": "complete_original_initial_comparison_not_final_calibration",
            "interpretation": "Operational agreement between externally bound reviewer records; blind independence and live process identity are not inferred.",
            "native_admission": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0}
