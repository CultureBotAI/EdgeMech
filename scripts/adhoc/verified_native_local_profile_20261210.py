"""Project an authenticated native wave original to the finite #649 receipt on its own host.

The ordered case paths, individual final, and closure must already be enrolled.
A wave-specific reader supplies only the existing observer's categorical scope.
No writer or assessor is launched. December 2026.
"""

import json
import re

import nonblind_six_axis_coverage_20261209 as core
from verified_native_table_20261210 import checked_value
from verify_native_local_assessment_delta_20261210 import ENUMS, checked_projection, read_native


def project_original(root, ordinal, paths, *, independent_final, independent_sha256,
                     closure, closure_sha256, bundle_sha256, read_scope, axes_pointer="/axes",
                     decision_field=None):
    paths = tuple(paths)
    core.require(all(re.fullmatch(r"[a-f0-9]{64}", pin) for pin in
                     (independent_sha256, closure_sha256, bundle_sha256)), "Invalid enrolled source digest")
    names = {p.name for p in paths}
    core.require(type(ordinal) is int and ordinal > 0 and len(names) == len(paths)
                 and independent_final in paths and closure not in paths
                 and {"ASSESSMENT.json", "NATIVE-FINAL.md", "RELEASE-ROW.tsv"} <= names,
                 "Ambiguous or incomplete native source roster")
    digests = {}
    assessment = None
    for path in paths:
        blob = read_native(root, path)
        digests[path.name] = core.sha(blob)
        if path.name == "ASSESSMENT.json":
            assessment = blob
    manifest = "".join(f"{digests[p.name]}  {p.as_posix()}\n" for p in paths).encode()
    checked_value(core.sha(manifest), bundle_sha256, "ordered native source roster")
    checked_value(digests[independent_final.name], independent_sha256, "case-specific independent final")
    index = read_native(root, closure)
    checked_value(core.sha(index), closure_sha256, "native closure index")
    assessor = json.loads(assessment)
    n, identifier = core.identify(assessor)
    checked_value(n, ordinal, "authored original")
    if "original_release_row_sha256" in assessor:
        checked_value(assessor["original_release_row_sha256"], digests["RELEASE-ROW.tsv"], "original row hash")
    scope, additional = read_scope(ordinal, digests, index)
    checked_value(set(scope), set(ENUMS) | {"native_task_complete_utc"}, "finite native scope fields")
    core.require(type(additional) is int and additional >= 0, "Invalid additional verified file count")
    axes = core.at_pointer(assessor, axes_pointer)
    if decision_field is not None:
        checked_value(decision_field, "decision", "enrolled authored decision property")
        core.require(isinstance(axes, dict) and axes.keys() == core.CATEGORIES.keys(), "Expected six authored axes")
        for item in axes.values():
            core.require(isinstance(item, dict) and isinstance(item.get(decision_field), str)
                         and ("category" not in item or item["category"] == item[decision_field]),
                         "Missing or conflicting enrolled axis decision")
        axes = {axis: item[decision_field] for axis, item in axes.items()}
    return checked_projection({
        **scope, "ordinal": n, "occurrence_id": identifier, "row_sha256": digests["RELEASE-ROW.tsv"],
        "categories": core.categories(axes),
        "assessment_sha256": digests["ASSESSMENT.json"],
        "native_final_sha256": digests["NATIVE-FINAL.md"], "independent_final_sha256": independent_sha256,
        "verified_file_count": len(paths) + 1 + additional,
    }, ordinal)
