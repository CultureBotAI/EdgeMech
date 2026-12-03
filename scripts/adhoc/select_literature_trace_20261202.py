"""Disabled Root selection for one private maintained-library trace invocation.
2026-12-02; issues220/228/267. This prospective source never ran historical
operations. It writes exclusive private artifacts and never calls literature.
"""

import ast
import hashlib
import json
import os
import re
import shlex
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

READY = False
TRACE_DRAFT_SHA256 = "2e4f48d33e9207794a095506e8b0405351d55a125c6900b7f92b3c380ec15c1a"


def read(path, expected):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("indirect path")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        a = os.fstat(f.fileno())
        if not stat.S_ISREG(a.st_mode) or a.st_size > 64 * 1024 * 1024:
            raise ValueError("bounded regular source")
        raw = f.read()
        z = os.fstat(f.fileno())
    if (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns) != (
        z.st_dev,
        z.st_ino,
        z.st_size,
        z.st_mtime_ns,
    ):
        raise ValueError("changed input")
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("input hash mismatch")
    return raw


def funcs(raw):
    return [
        ast.dump(n, include_attributes=False)
        for n in ast.parse(raw).body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def replace_once(raw, a, b):
    if raw.count(a) != 1:
        raise ValueError("replacement is not unique")
    return raw.replace(a, b)


def write(path, raw):
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400), "wb"
    ) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    pin = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    read(path, pin["sha256"])
    return pin


def render_bound(trace_raw, request, review, selected_at, validate):
    validate(request, False)
    selected = json.loads(json.dumps(request))
    selected.update(ready=True, source_review=review, root_issued_at_utc=selected_at)
    validate(selected, True)
    bound = replace_once(trace_raw, b"READY = False", b"READY = True")
    if funcs(trace_raw) != funcs(bound):
        raise ValueError("Reviewed function changed")
    return bound, selected


def validate_selection(value, pin_shape, direct_path):
    fields = {
        "profile",
        "ready",
        "trace_source",
        "request_template",
        "review",
        "authorities",
        "output_directory",
    }
    if type(value) is not dict or set(value) != fields:
        raise ValueError("Closed private selection required")
    if (
        value["profile"] != "maintained-literature-trace-root-selection/v1"
        or value["ready"] is not True
    ):
        raise ValueError("Explicit Root selection required")
    for key in ("trace_source", "request_template", "review"):
        pin_shape(value[key])
    if value["trace_source"]["sha256"] != TRACE_DRAFT_SHA256:
        raise ValueError("Exact reviewed public trace draft required")
    if type(value["authorities"]) is not dict or set(value["authorities"]) != {
        "authority",
        "bindings",
    }:
        raise ValueError("Both exact authority records required")
    for item in value["authorities"].values():
        pin_shape(item)
    output = direct_path(value["output_directory"])
    paths = [Path(value[key]["path"]) for key in ("trace_source", "request_template", "review")]
    paths += [Path(item["path"]) for item in value["authorities"].values()]
    if any(output == path or output in path.parents for path in paths):
        raise ValueError("Selection output must not contain inputs")
    return output


def main():
    if not READY:
        raise SystemExit("Disabled prospective Root selection")
    if len(sys.argv) != 4 or not all(
        re.fullmatch(r"[0-9a-f]{64}", x) for x in (sys.argv[1], sys.argv[3])
    ):
        raise ValueError("Exact source and private selection pins required")
    own = read(Path(__file__).absolute(), sys.argv[1])
    manifest_path = Path(sys.argv[2])
    if not manifest_path.is_absolute():
        raise ValueError("Absolute private selection required")
    raw_manifest = read(manifest_path, sys.argv[3])

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate selection key")
            result[key] = value
        return result

    spec = json.loads(raw_manifest, object_pairs_hook=unique)
    item = spec.get("trace_source") if type(spec) is dict else None
    if (
        type(item) is not dict
        or set(item) != {"path", "sha256", "bytes"}
        or item["sha256"] != TRACE_DRAFT_SHA256
    ):
        raise ValueError("Exact trace source pin required")
    trace_path = Path(item["path"])
    if not trace_path.is_absolute():
        raise ValueError("Absolute trace source required")
    trace_raw = read(trace_path, TRACE_DRAFT_SHA256)
    if len(trace_raw) != item["bytes"]:
        raise ValueError("Trace source size differs")
    # Exact hash-bound disabled source has only stdlib imports and definitions.
    # Its main/maintained workflow is not invoked.
    scope = {"__name__": "private_trace_selection_contract", "__file__": str(trace_path)}
    exec(compile(trace_raw, str(trace_path), "exec"), scope)
    output = validate_selection(spec, scope["pin_shape"], scope["direct_path"])
    pins = [spec[key] for key in ("trace_source", "request_template", "review")]
    pins += list(spec["authorities"].values())
    for entry in pins:
        if len(read(Path(entry["path"]), entry["sha256"])) != entry["bytes"]:
            raise ValueError("Selected input size differs")
    req_pin = spec["request_template"]
    request = scope["load_request"](Path(req_pin["path"]), req_pin["sha256"], False)
    if Path(request["attempt"]) != output / "actual-trace-01":
        raise ValueError("Attempt must be the exact new selected private child")
    if os.path.lexists(output):
        raise ValueError("Existing or partial selection preserved")
    if not output.parent.is_dir() or any(
        p.is_symlink() for p in (output.parent, *output.parent.parents)
    ):
        raise ValueError("Existing direct private output parent required")
    if output.parent.stat().st_uid != os.getuid():
        raise ValueError("Owned private parent required")
    selected_at = datetime.now(timezone.utc).isoformat()
    bound, selected = render_bound(
        trace_raw, request, spec["review"], selected_at, scope["validate_request"]
    )

    def encode(value):
        return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()

    output.mkdir(mode=0o700)
    write(
        output / "INTENT.json",
        encode(
            {
                "selected_at_utc": selected_at,
                "selector_sha256": hashlib.sha256(own).hexdigest(),
                "selection_sha256": sys.argv[3],
                "input_pins": pins,
                "lookup_calls": 0,
            }
        ),
    )
    source_pin = write(output / "trace_selected_get_bound.py", bound)
    request_pin = write(output / "REQUEST.actual01.json", encode(selected))
    command = [
        "/usr/bin/env",
        "-i",
        "PATH=" + scope["SAFE_PATH"],
        selected["sources"]["python"]["path"],
        "-E",
        "-s",
        "-B",
        source_pin["path"],
        "--source-sha256",
        source_pin["sha256"],
        "--request",
        request_pin["path"],
        "--request-sha256",
        request_pin["sha256"],
    ]
    caller_raw = (
        "#!/bin/bash\nset -euo pipefail\numask 077\nexec " + shlex.join(command) + "\n"
    ).encode()
    caller_pin = write(output / "run_selected_trace.sh", caller_raw)
    for entry in pins:
        read(Path(entry["path"]), entry["sha256"])
    read(manifest_path, sys.argv[3])
    read(Path(__file__).absolute(), sys.argv[1])
    result = {
        "selected_at_utc": selected_at,
        "status": "ONE_SELECTED_TRACE_PREPARED_NOT_EXECUTED",
        "selector_sha256": hashlib.sha256(own).hexdigest(),
        "source_before_sha256": TRACE_DRAFT_SHA256,
        "source_after_sha256": source_pin["sha256"],
        "reviewed_functions_unchanged": True,
        "maintained_workflow_and_transport_unchanged": True,
        "historical_execution_claim": False,
        "lookup_calls": 0,
        "input_pins": pins,
        "outputs": [source_pin, request_pin, caller_pin],
    }
    receipt = write(output / "ROOT-SELECTION.json", encode(result))
    print(json.dumps({"receipt": receipt, "lookup_calls": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
