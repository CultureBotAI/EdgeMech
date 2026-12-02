"""2026-12-02 issues220/228/267. Root binds reviewed metadata-only native canary.
Inputs: exact reviewed launcher/templates and completed intake/runtime references.
Outputs: fresh closed request/Root selection/READY-only successor and fixed caller.
No native launch, source grant, scientific read, runtime import, validation or SAVE.
"""

import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
import os
import runpy
from datetime import datetime, timezone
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
    "select_canary_launch03",
    {
        "HERE": "path",
        "OPS": "path",
        "REVIEW": "path",
        "REFS": "json",
        "OPS_SHA": "digest",
        "SOURCE_SHA": "digest",
        "CALLER_SHA": "digest",
        "REVIEW_SHA": "digest",
        "PYTHON_SHA": "digest",
        "PYTHON": "path",
        "REQUEST_TEMPLATE_SHA": "digest",
        "SELECTION_TEMPLATE_SHA": "digest",
    },
)
HERE = Path(_bound["HERE"])
OPS = Path(_bound["OPS"])
OPS_SHA = _bound["OPS_SHA"]
SOURCE_SHA = _bound["SOURCE_SHA"]
CALLER_SHA = _bound["CALLER_SHA"]
REFS = _bound["REFS"]
REVIEW = Path(_bound["REVIEW"])
REVIEW_SHA = _bound["REVIEW_SHA"]
PYTHON_SHA = _bound["PYTHON_SHA"]


def render(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def main():
    if hashlib.sha256(OPS.read_bytes()).hexdigest() != OPS_SHA:
        raise ValueError("primitive drift")
    ops = runpy.run_path(str(OPS), run_name="reviewed_selection_primitives")
    read, write, replace = ops["read"], ops["write"], ops["replace_once"]
    read(REVIEW, REVIEW_SHA)
    request = json.loads(read(HERE / "REQUEST.template01.json", _bound["REQUEST_TEMPLATE_SHA"]))
    selection = json.loads(
        read(HERE / "ROOT-LAUNCH-SELECTION.template01.json", _bound["SELECTION_TEMPLATE_SHA"])
    )
    if request["ready"] or selection["issued"]:
        raise ValueError("template already issued")
    for field, (path, expected) in REFS.items():
        if request[field] is not None:
            raise ValueError("prebound template")
        raw = read(Path(path), expected)
        request[field] = {"path": path, "sha256": expected, "bytes": len(raw)}
    if hashlib.sha256(Path(_bound["PYTHON"]).read_bytes()).hexdigest() != PYTHON_SHA:
        raise ValueError("interpreter drift")
    selection["issued"] = True
    selection["issued_at_utc"] = datetime.now(timezone.utc).isoformat()
    for field, name in [
        ("prompt_sha256", "prompt"),
        ("manifest_sha256", "manifest"),
        ("intake_completion_sha256", "intake_completion"),
        ("intake_readback_sha256", "intake_independent_readback"),
        ("runtime_observation_sha256", "runtime_observation"),
        ("overlay_completion_sha256", "overlay_completion"),
        ("runtime_readback_sha256", "runtime_independent_readback"),
    ]:
        if selection[field] is not None:
            raise ValueError("prebound selection")
        selection[field] = request[name]["sha256"]
    selection_raw = render(selection)
    selection_path = HERE / "ROOT-LAUNCH-SELECTION.issued02.json"
    request["root_launch_selection"] = {
        "path": str(selection_path),
        "sha256": hashlib.sha256(selection_raw).hexdigest(),
        "bytes": len(selection_raw),
    }
    request["ready"] = True
    request["python_sha256"] = PYTHON_SHA
    request_raw = render(request)
    request_path = HERE / "REQUEST.issued02.json"
    old = read(HERE / "launch_fresh05_canary_draft_02.py", SOURCE_SHA)
    bound = replace(old, b"READY = False", b"READY = True")
    if ops["funcs"](old) != ops["funcs"](bound):
        raise ValueError("function drift")
    bound_sha = hashlib.sha256(bound).hexdigest()
    caller = read(HERE / "run_canary_disabled_02.sh", CALLER_SHA)
    caller = replace(
        caller, b"launch_fresh05_canary_draft_02.py", b"launch_fresh05_canary_bound_03.py"
    )
    caller = replace(caller, SOURCE_SHA.encode(), bound_sha.encode())
    caller = replace(caller, b"REQUEST.actual01.json", b"REQUEST.issued02.json")
    caller = replace(
        caller, b"'UNBOUND'", ("'" + hashlib.sha256(request_raw).hexdigest() + "'").encode()
    )
    caller = replace(
        caller, b"# Disabled prospective caller;", b"# Root-issued exact metadata-only caller;"
    )
    outputs = [
        (selection_path, selection_raw),
        (request_path, request_raw),
        (HERE / "launch_fresh05_canary_bound_03.py", bound),
        (HERE / "run_canary_actual_01.sh", caller),
    ]
    resultpath = HERE / "ROOT-SELECTION-03.json"
    for path in [x[0] for x in outputs] + [resultpath]:
        if os.path.lexists(path):
            raise ValueError("existing/partial selection; preserve")
    pins = [write(path, raw) for path, raw in outputs]
    receipt = write(
        resultpath,
        render(
            {
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "source_review": {"path": str(REVIEW), "sha256": REVIEW_SHA},
                "purpose": "Exact metadata-only Root input/READY binding; no native launch",
                "functions_unchanged": True,
                "outputs": pins,
                "predecessor_source_sha256": SOURCE_SHA,
                "predecessor_caller_sha256": CALLER_SHA,
                "native_calls": 0,
                "scientific_approval": False,
                "calibration_credit": 0,
                "production_credit": 0,
            }
        ),
    )
    print(json.dumps({"selection": receipt, "outputs": pins}, sort_keys=True))


if __name__ == "__main__":
    main()
