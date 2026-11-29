"""Prospective command lineage. Synthetic saves only; issues220/228, 2026-11-29."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
from test_m5_review_worker import production_worker as production_worker
from test_m5_review_worker import worker as worker
from test_occurrence_review import case as case


@pytest.fixture
def attempt(production_worker, monkeypatch):
    module, args, controls = production_worker
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    monkeypatch.setattr(module.subprocess, "TimeoutExpired", subprocess.TimeoutExpired, raising=False)
    environment = module.child_environment(args.workdir)
    spec = module.production_spec(args.workdir, args.production_review, args.production_packet,
                                  args.production_proofs, args.package_manifest)
    output = args.workdir / ".temp/existing-attempt"
    recorder = module.ExistingProductionCommands(args.workdir, spec, environment, output)
    return module, args, controls, environment, spec, output, recorder


def test_one_real_synthetic_save_check_with_durable_request_before_execution(attempt, monkeypatch):
    module, args, controls, environment, spec, output, recorder = attempt
    run, observed = module.subprocess.run, []

    def inspect(command, **kwargs):
        directory = output / f"command-{len(observed) + 1:02d}"
        request = json.loads((directory / "invocation.json").read_text())
        assert request["command"] == command and request["cwd"] == str(kwargs["cwd"])
        assert kwargs["timeout"] == 300 and not (directory / "result.json").exists()
        observed.append(request)
        return run(command, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", inspect)
    result = module.save_production(args.workdir, spec, environment, output, validator=recorder)
    assert controls["calls"] == 0 and len(observed) == 5
    assert [r["name"] for r in recorder.records] == list(recorder.ORDER)
    assert sum("save" in c for c in controls["production_commands"]) == 1
    assert sum("check" in c for c in controls["production_commands"]) == 1
    assert module.inspect_production_pair(args.workdir, spec) == result["outputs"]
    for index, record in enumerate(recorder.records, 1):
        directory = output / f"command-{index:02d}"
        assert record["started_at"] <= record["finished_at"]
        assert record["exit_code"] == 0 and record["error"] is None
        assert json.loads((directory / "result.json").read_text()) == record
        for stream in ("stdout", "stderr"):
            path = directory / stream
            assert hashlib.sha256(path.read_bytes()).hexdigest() == record[stream + "_sha256"]
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(output.glob("*receipt*"))
    before = {str(p): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="failed or complete"):
        recorder("production-save", recorder.commands["production-save"], args.workdir, environment)
    assert before == {str(p): p.read_bytes() for p in output.rglob("*") if p.is_file()}


def test_check_failure_preserves_pair_and_cannot_repeat_save(attempt, monkeypatch):
    module, args, controls, environment, spec, output, recorder = attempt
    run = module.subprocess.run

    def fail(command, **kwargs):
        if "edgemech.occurrence_review" in command and "check" in command:
            return subprocess.CompletedProcess(command, 17, b'{"partial":true}', b"fixture failure")
        return run(command, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", fail)
    with pytest.raises(ValueError, match="Recorded production command failed: production-check"):
        module.save_production(args.workdir, spec, environment, output, validator=recorder)
    pair = module.inspect_production_pair(args.workdir, spec)
    assert recorder.records[-1]["exit_code"] == 17 and recorder.failed
    assert (output / "command-05/result.json").is_file()
    with pytest.raises(FileExistsError):
        module.ExistingProductionCommands(args.workdir, spec, environment, output)
    with pytest.raises(ValueError, match="target already exists"):
        module.save_production(args.workdir, spec, environment, output, validator=recorder)
    assert sum("save" in c for c in controls["production_commands"]) == 1
    assert module.inspect_production_pair(args.workdir, spec) == pair


def test_post_save_stream_failure_preserves_partial_attempt(attempt, monkeypatch):
    module, args, controls, environment, spec, output, recorder = attempt
    write = recorder._exclusive_bytes

    def fail(path, raw):
        if path == output / "command-04/stdout":
            raise OSError("injected durable-stream failure")
        return write(path, raw)

    monkeypatch.setattr(recorder, "_exclusive_bytes", fail)
    with pytest.raises(OSError, match="injected"):
        module.save_production(args.workdir, spec, environment, output, validator=recorder)
    assert module.inspect_production_pair(args.workdir, spec)
    assert (output / "command-04/invocation.json").is_file()
    assert not (output / "command-04/result.json").exists()
    assert recorder.failed
    with pytest.raises(ValueError, match="failed or complete"):
        recorder("production-check", recorder.commands["production-check"], args.workdir, environment)
    assert sum("save" in c for c in controls["production_commands"]) == 1


@pytest.mark.parametrize("changed", ["name", "command", "cwd", "environment", "output"])
def test_changed_binding_does_not_execute(attempt, changed):
    module, args, controls, environment, _, output, recorder = attempt
    name, command, root, env, dest = ("production-package",
        list(recorder.commands["production-package"]), args.workdir, dict(environment), output)
    if changed == "name":
        name = "production-save"
    elif changed == "command":
        command.append("--unexpected")
    elif changed == "cwd":
        root = root.parent
    elif changed == "environment":
        env["PYTHONPATH"] = "different"
    else:
        dest = output.parent
    with pytest.raises(ValueError, match="differs from bound"):
        recorder(name, command, root, env, dest)
    assert controls["production_commands"] == [] and list(output.iterdir()) == []


@pytest.mark.parametrize("raw", [b'{"x":1,"x":2}', b'{"value":NaN}', b'[]', b'not-json'])
def test_invalid_response_cannot_advance(attempt, monkeypatch, raw):
    module, args, controls, environment, _, output, recorder = attempt
    monkeypatch.setattr(module.subprocess, "run",
                        lambda command, **kw: subprocess.CompletedProcess(command, 0, raw, b""))
    with pytest.raises(ValueError):
        recorder("production-package", recorder.commands["production-package"], args.workdir, environment)
    assert (output / "command-01/stdout").read_bytes() == raw
    assert json.loads((output / "command-01/result.json").read_text())["exit_code"] == 0
    assert recorder.failed and controls["calls"] == 0
    with pytest.raises(ValueError, match="failed or complete"):
        recorder("production-input", recorder.commands["production-input"], args.workdir, environment)


@pytest.mark.parametrize("kind", ["timeout", "oserror"])
def test_command_errors_do_not_invent_exit_zero(attempt, monkeypatch, kind):
    module, args, _, environment, _, output, recorder = attempt

    def fail(command, **kwargs):
        if kind == "timeout":
            raise subprocess.TimeoutExpired(command, 300, output=b"partial", stderr=b"timeout")
        raise FileNotFoundError(2, "private detail must not enter result")

    monkeypatch.setattr(module.subprocess, "run", fail)
    with pytest.raises(ValueError, match="Recorded production command failed"):
        recorder("production-package", recorder.commands["production-package"], args.workdir, environment)
    raw = (output / "command-01/result.json").read_text()
    result = json.loads(raw)
    assert result["exit_code"] is None and result["error"]
    assert "private detail" not in raw and recorder.failed


@pytest.mark.parametrize("kind", ["outside", "link", "parent-link", "file", "fifo"])
def test_attempt_path_refusal_before_execution(production_worker, kind):
    module, args, controls = production_worker
    environment = module.child_environment(args.workdir)
    spec = module.production_spec(args.workdir, args.production_review, args.production_packet,
                                  args.production_proofs, args.package_manifest)
    private, output = args.workdir / ".temp", args.workdir / ".temp/refused"
    if kind == "outside":
        output = args.workdir / "outside-private"
    elif kind == "link":
        output.symlink_to(private / "absent-target")
    elif kind == "parent-link":
        (private / "indirect").symlink_to(private, target_is_directory=True)
        output = private / "indirect/refused"
    elif kind == "file":
        output.write_bytes(b"preserve")
    else:
        os.mkfifo(output)
    with pytest.raises((ValueError, FileExistsError)):
        module.ExistingProductionCommands(args.workdir, spec, environment, output)
    assert controls["production_commands"] == []
    if kind == "file":
        assert output.read_bytes() == b"preserve"


@pytest.mark.parametrize("timeout", [True, 0, -1, 301, 1.5, "30"])
def test_timeout_bounded_before_output(production_worker, timeout):
    module, args, controls = production_worker
    environment = module.child_environment(args.workdir)
    spec = module.production_spec(args.workdir, args.production_review, args.production_packet,
                                  args.production_proofs, args.package_manifest)
    output = args.workdir / ".temp/refused"
    with pytest.raises(ValueError, match="Bounded command timeout"):
        module.ExistingProductionCommands(args.workdir, spec, environment, output, timeout=timeout)
    assert not output.exists() and controls["production_commands"] == []
