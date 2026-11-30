"""Issue266, 2026-11-30: incomplete controls retain evidence and stop the sequence."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MODULES = ("preparation_receipt_20261126", "preparation_repair_audit_20261126",
           "prove_bounded_audit_supervision_20261129")


@pytest.fixture
def proof_copy(tmp_path, monkeypatch):
    root = tmp_path / "checkout"
    scripts = root / "scripts/adhoc"
    scripts.mkdir(parents=True)
    (root / "tests").mkdir()
    shutil.copyfile(REPO / "tests/test_preparation_repair_audit_20261126.py",
                    root / "tests/test_preparation_repair_audit_20261126.py")
    for name in MODULES:
        path = scripts / f"{name}.py"
        shutil.copyfile(REPO / "scripts/adhoc" / path.name, path)
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
    return module


def junit_bytes(helper, name, *, meaningful=True):
    report = ET.Element("testsuites")
    suite = ET.SubElement(report, "testsuite")
    if name == "positive":
        for index in range(26):
            case = ET.SubElement(suite, "testcase", name=f"positive_{index}")
            if index == 0 and not meaningful:
                ET.SubElement(case, "failure").text = "positive canary failed"
    else:
        _, _, expected, assertion = helper.CONTROLS[name]
        case = ET.SubElement(suite, "testcase", name=expected)
        if meaningful:
            ET.SubElement(case, "failure").text = assertion
    return ET.tostring(report)


@pytest.mark.parametrize("failed_name", ["positive", "legacy_wait"])
@pytest.mark.parametrize("failure", ["timeout", "spawn", "missing", "malformed", "unnamed"])
def test_incomplete_control_retains_diagnostics_and_stops(
        proof_copy, monkeypatch, failed_name, failure):
    helper = proof_copy
    output = helper.WORK / "incomplete"
    calls = []
    partial_stdout, partial_stderr = b"partial stdout\x00\n", b"partial stderr\xff\n"
    retained_xml = None

    def execute(command, *, cwd, **kwargs):
        nonlocal retained_xml
        case = cwd.parent
        name = case.name
        calls.append(name)
        if name != failed_name:
            assert name == "positive"
            (case / "junit.xml").write_bytes(junit_bytes(helper, name))
            return subprocess.CompletedProcess(command, 0, b"positive passed\n", b"")
        if failure == "spawn":
            raise FileNotFoundError("injected executable unavailable")
        if failure == "timeout":
            # Even an otherwise convincing report cannot turn a timeout into a control pass.
            retained_xml = junit_bytes(helper, name)
            (case / "junit.xml").write_bytes(retained_xml)
            raise subprocess.TimeoutExpired(command, 120, output=partial_stdout,
                                            stderr=partial_stderr)
        if failure == "malformed":
            retained_xml = b"<testsuites><testsuite>"
        elif failure == "unnamed":
            retained_xml = b"<testsuites><testsuite><testcase/></testsuite></testsuites>"
        if retained_xml is not None:
            (case / "junit.xml").write_bytes(retained_xml)
        return subprocess.CompletedProcess(command, 2, partial_stdout, partial_stderr)

    monkeypatch.setattr(helper.subprocess, "run", execute)
    result = helper.execute(output)
    expected_calls = ["positive"] if failed_name == "positive" else ["positive", "legacy_wait"]
    assert calls == expected_calls
    assert result["passed"] is False
    assert result["original_inputs_unchanged"] is True
    assert json.loads((output / "result.json").read_bytes()) == result
    assert result["not_run"] == result["planned_runs"][len(calls):]
    assert all(not (output / name).exists() for name in result["not_run"])
    case = output / failed_name
    run = result["runs"][-1]
    assert json.loads((case / "result.json").read_bytes()) == run
    assert run["meaningful"] is False
    assert run["outcome"] == {
        "timeout": "timeout", "spawn": "spawn_failed", "missing": "junit_unavailable",
        "malformed": "junit_invalid", "unnamed": "junit_invalid",
    }[failure]
    assert run["diagnostics"]
    for stream, expected in (("stdout", partial_stdout), ("stderr", partial_stderr)):
        if failure == "spawn":
            expected = b""
        assert (case / stream).read_bytes() == expected
        assert run[stream]["sha256"] == hashlib.sha256(expected).hexdigest()
    if failure in {"timeout", "spawn"}:
        assert run["exit_code"] is None
        assert not (case / "exit-code").exists()
    else:
        assert run["exit_code"] == 2
        assert (case / "exit-code").read_bytes() == b"2\n"
    if retained_xml is not None:
        assert (case / "junit.xml").read_bytes() == retained_xml
        assert run["junit_sha256"] == hashlib.sha256(retained_xml).hexdigest()
    else:
        assert run["junit_sha256"] is None
    retained = {path.relative_to(output): path.read_bytes()
                for path in output.rglob("*") if path.is_file()}
    with pytest.raises(FileExistsError):
        helper.execute(output)
    assert retained == {path.relative_to(output): path.read_bytes()
                        for path in output.rglob("*") if path.is_file()}
    assert calls == expected_calls


@pytest.mark.parametrize("failed_name", ["positive", "legacy_wait", None])
def test_only_meaningful_complete_controls_allow_next_run(proof_copy, monkeypatch, failed_name):
    helper = proof_copy
    output = helper.WORK / "controls"
    calls = []

    def execute(command, *, cwd, **kwargs):
        case, name = cwd.parent, cwd.parent.name
        calls.append(name)
        meaningful = name != failed_name
        (case / "junit.xml").write_bytes(junit_bytes(helper, name, meaningful=meaningful))
        code = (0 if meaningful else 1) if name == "positive" else (1 if meaningful else 0)
        return subprocess.CompletedProcess(command, code, b"control output\n", b"")

    monkeypatch.setattr(helper.subprocess, "run", execute)
    result = helper.execute(output)
    assert result["passed"] is (failed_name is None)
    if failed_name is None:
        assert calls == result["planned_runs"]
        assert result["not_run"] == []
        assert all(run["meaningful"] for run in result["runs"])
    else:
        assert calls[-1] == failed_name
        assert result["runs"][-1]["outcome"] == "completed"
        assert result["runs"][-1]["meaningful"] is False
        assert result["not_run"] == result["planned_runs"][len(calls):]
    assert json.loads((output / "result.json").read_bytes()) == result
