"""Disabled exact installed/shared and legacy/union runtime observation.
2026-12-02; issues220/228/267. Only imports and maintained runtime_manifest calls.
No authority body, replay, qualification, author, compose, validation or SAVE.
"""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib
import importlib.util as _bootstrap_importlib
import json
import os
import sys
from pathlib import Path
from pathlib import Path as _BootstrapPath

# Prospective parameterized source; not historically executed.
_bootstrap_path = _BootstrapPath(__file__).absolute().parent / "ro_union_package_inputs_20261202.py"
if (
    _bootstrap_path.is_symlink()
    or _bootstrap_hashlib.sha256(_bootstrap_path.read_bytes()).hexdigest()
    != "3da52ef1e506534ad4eeca131c6e8d0822d75952bee3831bf77709da043ee146"
):
    raise ValueError("Input boundary source differs")
_bootstrap_spec = _bootstrap_importlib.spec_from_file_location(
    "ro_union_package_input_boundary", _bootstrap_path
)
_bootstrap_module = _bootstrap_importlib.module_from_spec(_bootstrap_spec)
_bootstrap_spec.loader.exec_module(_bootstrap_module)
_bound = _bootstrap_module.bind(
    __file__,
    "observe_canary_runtime_bound_03",
    {"S": "path", "GUARD": "path", "GUARD_SHA": "digest", "READY": "bool"},
)
READY = _bound["READY"]
S = Path(_bound["S"])
GUARD = Path(_bound["GUARD"])
GUARD_SHA = _bound["GUARD_SHA"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    a = parser.parse_args()
    if not READY:
        raise ValueError("Disabled prospective runtime observation")
    raw = GUARD.read_bytes()
    if hashlib.sha256(raw).hexdigest() != GUARD_SHA:
        raise ValueError("Guard source differs")
    g = {"__name__": "combined_observation_guard", "__file__": str(GUARD)}
    exec(compile(raw, str(GUARD), "exec"), g)
    require = g["require"]
    pin = g["pin"]
    ROOT = g["ROOT"]
    INSTALLED = g["INSTALLED"]
    own = pin(Path(__file__).absolute(), a.source_sha256)
    require(Path.cwd() == ROOT, "Wrong exact observation cwd")
    before = g["checked"]()
    expected_path = os.pathsep.join(
        (str(ROOT / "src"), str(INSTALLED), str(ROOT / "scripts/adhoc"))
    )
    require(
        os.environ.get("PYTHONPATH") == expected_path and os.environ.get("PYTHONNOUSERSITE") == "1",
        "Exact closed source/installed import path required",
    )
    qualification_names = [
        "authority_witness_qualification",
        "authority_role_witness_qualification",
        "authority_category_witness_qualification",
        "authority_role_union_witness_qualification",
    ]
    schemas = {}
    for name in qualification_names:
        module = importlib.import_module("kg_microbe_governance.artifacts.scripts." + name)
        path = INSTALLED / "kg_microbe_governance/artifacts/schema" / (name + ".yaml")
        require(
            module.SCHEMA == json.loads(g["read"](path)),
            "Imported schema differs from installed bytes",
        )
        schemas[name] = pin(path, before["required_resources"][str(path.relative_to(INSTALLED))])
    importlib.import_module("kg_microbe_skills")
    binding = importlib.import_module("scientific_review_binding_20261201")
    local = importlib.import_module("edgemech.occurrence_profile")
    base = importlib.import_module("edgemech.occurrence_review_v3")
    composition = importlib.import_module("edgemech.authority_witness_composition")
    role = importlib.import_module("edgemech.authority_role_witness_composition")
    category = importlib.import_module("edgemech.authority_category_witness_composition")
    union = importlib.import_module("edgemech.authority_role_union_witness_composition")

    require(
        base.UNION_PROFILE == "edgemech-occurrence-review/v3-category-role-union-candidate/v1"
        and local.adapter.UNION_PROFILE
        == "edgemech-occurrence-review/v4-inspection-role-union-candidate/v1",
        "Explicit versioned dispatch differs",
    )
    observed = {}
    for label, base_profile, adapter_profile in (
        ("legacy", base.PROFILE, local.adapter.PROFILE),
        ("union", base.UNION_PROFILE, local.adapter.UNION_PROFILE),
    ):
        observed[label] = {
            "base": base.runtime_manifest(review_profile=base_profile),
            "adapter": local.adapter.runtime_manifest(review_profile=adapter_profile),
            "local_action_runtime": local.runtime_manifest(review_profile=adapter_profile),
            "selector_runtime": binding.runtime_manifest(review_profile=adapter_profile),
        }
        require(
            observed[label]["adapter"]["base_runtime_sha256"]
            == binding.digest(observed[label]["base"]),
            "Actual adapter/base digest mismatch",
        )
        require(
            observed[label]["local_action_runtime"]["adapter_runtime"]
            == observed[label]["adapter"],
            "Local/adapter mismatch",
        )
        require(
            observed[label]["selector_runtime"]["local_actions"]
            == observed[label]["local_action_runtime"],
            "Selector/local mismatch",
        )
    require(
        observed["legacy"]["base"]["profile"] == base.RUNTIME_PROFILE
        and observed["union"]["base"]["profile"] == base.UNION_RUNTIME_PROFILE
        and observed["legacy"]["base"]["profile"] != observed["union"]["base"]["profile"],
        "Legacy/union dispatch fallback",
    )
    observed["composition"] = composition.runtime_manifest()
    observed["role_composition"] = role.runtime_manifest()
    observed["category_composition"] = category.runtime_manifest()
    observed["role_union_composition"] = union.runtime_manifest()
    modules = {}
    helper_names = {
        "scientific_review_binding_20261201",
        "calibration_round_20261116",
        "science_evidence_presentations_20261128",
        "science_evidence_views_20261128",
    }
    for name, module in list(sys.modules.items()):
        if not (
            name == "edgemech"
            or name.startswith("edgemech.")
            or name.startswith("kg_microbe_")
            or name in helper_names
        ):
            continue
        origin = getattr(module, "__file__", None)
        if origin is None:
            roots = list(getattr(module, "__path__", []))
            require(
                roots and all(Path(x).is_relative_to(INSTALLED) for x in roots),
                "Unbound namespace package",
            )
            modules[name] = {"namespace_paths": roots}
            continue
        path = Path(origin).absolute()
        if name.startswith("kg_microbe_"):
            require(
                path.is_relative_to(INSTALLED),
                "Shared module escaped exact installed target: " + name,
            )
            relative = str(path.relative_to(INSTALLED))
            require(relative in before["installed"], "Shared import lacks installed raw pin")
            actual = pin(path, before["installed"][relative]["sha256"])
        else:
            allowed = (
                ROOT / "src"
                if name == "edgemech" or name.startswith("edgemech.")
                else ROOT / "scripts/adhoc"
            )
            require(
                path.is_relative_to(allowed),
                "Edge/helper module escaped exact source root: " + name,
            )
            relative = str(path.relative_to(ROOT))
            require(relative in before["files"], "Project module lacks guarded source pin")
            actual = pin(path, before["files"][relative]["sha256"])
        modules[name] = actual
    require(helper_names <= set(modules), "Required actual helper imports missing")
    require(
        Path(binding.__file__) == ROOT / "scripts/adhoc/scientific_review_binding_20261201.py",
        "Wrong binding import",
    )
    require(
        g["checked"]() == before and pin(Path(__file__).absolute(), a.source_sha256) == own,
        "Source/install changed during runtime observation",
    )

    def digests(value):
        return {k: binding.digest(v) for k, v in value.items()}

    result = {
        "status": "ACTUAL_RUNTIME_OBSERVED_NOT_QUALIFIED_OR_ADMITTED",
        "observed_at_utc": g["now"](),
        "source": own,
        "root": str(ROOT),
        "python": before["python"],
        "input_records": before["input_records"],
        "source_files": 716,
        "canonical_files": 14,
        "installed_files": 345,
        "required_resources": before["required_resources"],
        "imported_schemas": schemas,
        "imported_source_pins": modules,
        "observed": observed,
        "legacy_digests": digests(observed["legacy"]),
        "union_digests": digests(observed["union"]),
        "composition_digests": {
            k: binding.digest(observed[k])
            for k in (
                "composition",
                "role_composition",
                "category_composition",
                "role_union_composition",
            )
        },
        "before_after": "MATCH",
        "qualification_calls": 0,
        "retained_RO_replay": False,
        "native_validation_calls": 0,
        "author_calls": 0,
        "save_calls": 0,
        "scientific_approval": False,
        "calibration_credit": 0,
        "production_credit": 0,
    }
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
