"""Focused offline input tests for six prospective package helper counterparts.
Only synthetic input binding and fail-before-operation bootstrap are exercised.
No historical helper operation, target, process, signal, network or runtime call.
"""

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import runpy
import sys
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent


def need(v, m):
    if not v:
        raise AssertionError(m)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, value):
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o400), "wb"
    ) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    need(path.read_bytes() == raw, "fixture readback")
    return digest(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.absolute()
    need(not any(p.is_symlink() for p in (out, *out.parents)), "symlink output")
    need(
        not out.is_relative_to("/tmp") and not out.is_relative_to("/private/tmp"), "durable fixture"
    )
    out.mkdir(mode=0o700)
    mapping_raw = (HERE / "PACKAGE-HISTORICAL-SOURCE-MAPPING-01.json").read_bytes()
    mapping = json.loads(mapping_raw)
    template_raw = (HERE / "PACKAGE-HELPER-INPUTS.template01.json").read_bytes()
    template = json.loads(template_raw)
    path = HERE / "ro_union_package_inputs_20261202.py"
    need(
        digest(path.read_bytes()) == mapping["input_boundary_source"]["sha256"], "boundary raw pin"
    )
    spec = importlib.util.spec_from_file_location("tested_package_input_boundary", path)
    boundary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(boundary)
    results = []
    operations = []
    original_argv = sys.argv[:]
    original_environment = os.environ.copy()

    def forbid(*a, **k):
        operations.append("forbidden external operation")
        raise AssertionError("operation reached")

    def reset():
        sys.argv[:] = ["synthetic"]
        os.environ.pop(boundary.ENV_PATH, None)
        os.environ.pop(boundary.ENV_SHA, None)

    try:
        with ExitStack() as stack:
            for target in (
                "subprocess.run",
                "subprocess.Popen",
                "subprocess.check_call",
                "subprocess.check_output",
                "os.system",
                "os.kill",
                "os.killpg",
                "os.execv",
                "os.execve",
                "socket.create_connection",
            ):
                stack.enter_context(patch(target, forbid))
            for module in mapping["modules"]:
                name = module["module"]
                source = HERE / module["prospective_file"]
                fields = mapping["input_fields"][name]
                need(digest(source.read_bytes()) == module["prospective_sha256"], "module pin")
                reset()
                try:
                    runpy.run_path(str(source), run_name="prospective_refusal_only")
                except ValueError as exc:
                    need(
                        str(exc) == "Explicit reviewed helper inputs required; no machine defaults",
                        "wrong refusal",
                    )
                else:
                    raise AssertionError("unbound helper did not refuse")
                results.append(
                    {"case": name + " refuses absent inputs before retained code", "passed": True}
                )
                selected = copy.deepcopy(template)
                selected["status"] = "ROOT_SELECTED_PROSPECTIVE_HELPER_INPUTS"
                selected["execution_authorized"] = True
                values = {}
                for key, kind in fields.items():
                    values[key] = (
                        str(out / "synthetic-absent-path")
                        if kind == "path"
                        else "0" * 64
                        if kind == "digest"
                        else False
                        if kind == "bool"
                        else {}
                        if kind == "json"
                        else 1
                    )
                selected["modules"] = {name: values}
                fixture = out / (name + "-synthetic.json")
                pin = write(fixture, selected)
                reset()
                sys.argv[:] = [
                    "synthetic",
                    "--helper-inputs",
                    str(fixture),
                    "--helper-inputs-sha256",
                    pin,
                ]
                bound = boundary.bind(str(source), name, fields)
                need(bound == values, "exact fixed module binding")
                results.append(
                    {"case": name + " accepts exact synthetic input boundary only", "passed": True}
                )
            name = mapping["modules"][0]["module"]
            source = HERE / mapping["modules"][0]["prospective_file"]
            fields = mapping["input_fields"][name]
            for label, document in [
                ("unissued record", template),
                ("execution authorization false", {**selected, "execution_authorized": False}),
            ]:
                fixture = out / (label.replace(" ", "-") + ".json")
                pin = write(fixture, document)
                reset()
                sys.argv[:] = [
                    "synthetic",
                    "--helper-inputs",
                    str(fixture),
                    "--helper-inputs-sha256",
                    pin,
                ]
                try:
                    boundary.bind(str(source), name, fields)
                except ValueError:
                    results.append({"case": label + " refuses", "passed": True})
                else:
                    raise AssertionError(label + " accepted")
            need(not operations, "external operation occurred")
    finally:
        sys.argv[:] = original_argv
        os.environ.clear()
        os.environ.update(original_environment)
    result = {
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS_FIXED_SIX_INPUT_BOUNDARY_CONTROLS",
        "controls": results,
        "control_count": len(results),
        "mapping_sha256": digest(mapping_raw),
        "template_sha256": digest(template_raw),
        "boundary_sha256": digest(path.read_bytes()),
        "test_source_sha256": digest(Path(__file__).read_bytes()),
        "synthetic_metadata_only": True,
        "historical_operations_reexecuted": 0,
        "candidate_operations": 0,
        "process_network_signal_calls": 0,
        "runtime_calls": 0,
        "native_calls": 0,
        "scientific_approval": False,
    }
    pin = write(out / "RESULT.json", result)
    print(
        json.dumps(
            {"sha256": pin, "control_count": len(results), "external_operations": 0}, sort_keys=True
        )
    )


if __name__ == "__main__":
    main()
