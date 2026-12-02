"""Focused offline controls for the prospective helper input boundary.
2026-12-02; issue228. No target import, guard, command, process query or signal.
Synthetic files live only in the explicitly supplied fresh durable output path.
"""

import argparse
import ast
import copy
import hashlib
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, value):
    raw = (
        value
        if isinstance(value, bytes)
        else (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    )
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400), "wb"
    ) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    assert path.read_bytes() == raw
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    a = parser.parse_args()
    tools = a.candidate_dir.absolute()
    out = a.output.absolute()
    assert not any(p.is_symlink() for p in (tools, *tools.parents, out, *out.parents))
    assert (
        not out.exists()
        and out.parent.is_dir()
        and not out.is_relative_to("/tmp")
        and not out.is_relative_to("/private/tmp")
    )
    out.mkdir(mode=0o700)
    loader = tools / "ro_union_validation_inputs_20261202.py"
    raw = loader.read_bytes()
    module_spec = importlib.util.spec_from_file_location("boundary_under_test", loader)
    m = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(m)
    selected = "guard_shared_union_01"
    source = tools / (selected + ".py")
    base = {
        "schema": m.SCHEMA,
        "status": "ROOT_SELECTED_PROSPECTIVE_HELPER_INPUTS",
        "execution_authorized": True,
        "helper_sources": {
            p.name: {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size}
            for p in (loader, source)
        },
        "modules": {
            selected: {
                "ROOT": str(out),
                "EXPECTED_SHA": "a" * 64,
                "READY": True,
                "GROUP": 123,
                "RECORD": {"path": str(out)},
            }
        },
    }
    fields = {
        "ROOT": "path",
        "EXPECTED_SHA": "digest",
        "READY": "bool",
        "GROUP": "positive_int",
        "RECORD": "json",
    }
    records = []
    number = 0
    calls = []

    def forbidden(*args, **kwargs):
        calls.append("forbidden")
        raise AssertionError("Process/target operation forbidden by offline control")

    def check(
        label,
        doc=None,
        expected="ValueError",
        cli=True,
        env=None,
        hash_override=None,
        raw_override=None,
        source_override=None,
    ):
        nonlocal number
        number += 1
        path = out / (str(number).zfill(2) + "-input.json")
        if raw_override is not None:
            pin = write(path, raw_override)
        elif doc is not None:
            pin = write(path, doc)
        else:
            pin = None
        argv = ["offline-control"]
        if cli and pin:
            argv += [
                "--helper-inputs",
                str(path),
                "--helper-inputs-sha256",
                hash_override or pin["sha256"],
            ]
        before = len(calls)
        outcome = None
        error = None
        with patch.dict(os.environ, env or {}, clear=True), patch.object(sys, "argv", argv):
            try:
                result = m.bind(source_override or source, selected, fields)
                assert result == base["modules"][selected]
                assert (
                    os.environ[m.ENV_PATH] == str(path) and os.environ[m.ENV_SHA] == pin["sha256"]
                )
                outcome = "ACCEPT"
            except Exception as exc:
                outcome = type(exc).__name__
                error = str(exc)
        assert outcome == expected, (label, outcome, error)
        assert len(calls) == before
        records.append(
            {"label": label, "outcome": outcome, "error": error, "external_operations": 0}
        )

    with (
        patch("subprocess.Popen", forbidden),
        patch("subprocess.run", forbidden),
        patch("subprocess.check_output", forbidden),
        patch("subprocess.check_call", forbidden),
        patch("os.kill", forbidden),
        patch("os.killpg", forbidden),
    ):
        check("valid exact path/hash/types", base, expected="ACCEPT")
        check("missing explicit binding")
        check("wrong input hash", base, hash_override="0" * 64)
        bad = copy.deepcopy(base)
        bad["status"] = "UNISSUED_TEMPLATE"
        check("unissued status", bad)
        bad = copy.deepcopy(base)
        bad["execution_authorized"] = False
        check("execution not selected", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["ROOT"] = None
        check("null future root", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["ROOT"] = "relative/root"
        check("relative root", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["ROOT"] = str(out / ".." / "other")
        check("traversal root", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["ROOT"] = "/tmp/nonpersistent-validation"
        check("ephemeral root", bad)
        link = out / "indirect"
        link.symlink_to(out, target_is_directory=True)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["ROOT"] = str(link)
        check("symlink root", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["ROOT"] = 7
        check("nonstring path", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["EXPECTED_SHA"] = "A" * 64
        check("noncanonical digest", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["READY"] = 1
        check("integer is not boolean", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["GROUP"] = True
        check("boolean is not group integer", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["GROUP"] = 0
        check("invalid group zero", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["extra"] = "value"
        check("unexpected module field", bad)
        bad = copy.deepcopy(base)
        bad["modules"]["unregistered_helper"] = {}
        check("unknown helper", bad)
        bad = copy.deepcopy(base)
        bad["extra"] = "value"
        check("unexpected record field", bad)
        bad = copy.deepcopy(base)
        bad["helper_sources"][source.name]["sha256"] = "0" * 64
        check("wrong selected helper source", bad)
        bad = copy.deepcopy(base)
        bad["helper_sources"][loader.name]["sha256"] = "0" * 64
        check("wrong input boundary source", bad)
        bad = copy.deepcopy(base)
        bad["helper_sources"][source.name]["bytes"] += 1
        check("wrong source size", bad)
        bad = copy.deepcopy(base)
        bad["modules"][selected]["RECORD"]["path"] = str(link / "file")
        check("nested metadata path symlink", bad)
        check("duplicate JSON key", raw_override=b'{"schema":"x","schema":"y"}')
        check("half inherited input binding", base, env={m.ENV_PATH: str(out / "other")})
        check(
            "conflicting explicit and inherited binding",
            base,
            env={m.ENV_PATH: str(out / "other"), m.ENV_SHA: "1" * 64},
        )
        # Every selected module must refuse before its old body can reach a live operation.
        mapping = json.loads((tools / "HISTORICAL-SOURCE-MAPPING-02.json").read_bytes())
        for item in mapping["modules"]:
            path = tools / item["prospective_file"]
            text = path.read_text()
            assert sha(text.encode()) == item["prospective_sha256"]
            assert "/Users/" not in text and "/private/" not in text
            _tree = ast.parse(text)
            with patch.dict(os.environ, {}, clear=True), patch.object(sys, "argv", [str(path)]):
                try:
                    exec(
                        compile(text, str(path), "exec"),
                        {"__name__": "__main__", "__file__": str(path)},
                    )
                except ValueError as exc:
                    assert "Explicit reviewed helper inputs required" in str(exc)
                else:
                    raise AssertionError("Unbound successor did not refuse")
            records.append(
                {
                    "label": item["module"] + " missing binding blocks entry",
                    "outcome": "ValueError",
                    "external_operations": 0,
                }
            )
            if item["module"] in {
                "run_short_bound_02",
                "run_full_bound_02",
                "build_snapshot_bound_02",
            }:
                assert "RO_UNION_HELPER_INPUTS" in text and "RO_UNION_HELPER_INPUTS_SHA256" in text
        assert not calls
    result = {
        "status": "PASS_FOCUSED_EXPLICIT_INPUT_BOUNDARY_CONTROLS",
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "sha256": sha(Path(__file__).read_bytes()),
            "bytes": Path(__file__).stat().st_size,
        },
        "input_boundary": {"sha256": sha(raw), "bytes": len(raw)},
        "controls": records,
        "control_count": len(records),
        "candidate_supervisor_operations": 0,
        "process_queries": 0,
        "signals": 0,
        "project_imports": 0,
        "testsuite_reruns": 0,
        "native_calls": 0,
        "limit": "Tests exercise the explicit input boundary and refusal before execution. No positive live validation/recovery equivalence or historical re-execution is claimed.",
    }
    pin = write(out / "RESULT.json", result)
    print(json.dumps(pin, sort_keys=True))


if __name__ == "__main__":
    main()
