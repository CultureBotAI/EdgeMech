"""Offline distinct runtime-measurement boundaries, #220/#228/#206, UTC2026-11-29.

Reuses synthetic Git/source fixtures; no actual clone, provider or scientific action.
The existing runner's timeout/process-group/stream tests remain separately collected.
"""
import json
import sys
from types import SimpleNamespace

import pytest
from test_provision_science_clone_runtime_20261129 import (
    case,  # noqa: F401 -- pytest imports this shared synthetic fixture.
    fixture_file,
    load_script,
    sha,
    synthetic_probe,
)


def write_request(value):
    value.args.request.write_bytes(value.m.provision.encoded(value.data))
    value.args.request_sha256 = sha(value.args.request)


@pytest.fixture
def measurement(case, monkeypatch):  # noqa: F811
    h = case.h
    existing = h.run_step

    def failed_probe(plan, step, **kwargs):
        if step["name"] != "probe":
            return existing(plan, step, **kwargs)
        case.controls["steps"].append("probe")
        actual = dict(step, argv=[sys.executable, "-B", "-c",
                                 "import sys; print('retained failed probe'); sys.exit(7)"])
        return case.real_run(plan, actual, **kwargs)

    monkeypatch.setattr(h, "run_step", failed_probe)
    with pytest.raises(RuntimeError, match="did not complete"):
        h.apply(case.args)
    assert case.controls["steps"] == ["clone", "fetch", "checkout", "sync", "pip-check", "probe"]
    m = load_script("measure_science_clone_runtime_20261129.py")
    monkeypatch.setattr(m, "provision", h)
    monkeypatch.setattr(m, "files", h.files)
    calls = []
    controls = {"exit": 0, "bad_runtime": False}

    def measurement_step(plan, step, **kwargs):
        calls.append(dict(step))
        assert step["name"] == "probe"
        assert "--inspect-plan" in step["argv"] and "--apply" not in step["argv"]
        assert not case.controls["held"]
        assert kwargs["deadline"] <= h.time.monotonic() + 120
        probe = synthetic_probe(h, plan)
        if controls["bad_runtime"]:
            probe["runtime"]["git_head"] = "0" * 40
        actual = dict(step, argv=[sys.executable, "-B", "-c",
                                 "import sys; print(sys.argv[1]); sys.exit(int(sys.argv[2]))",
                                 json.dumps(probe), str(controls["exit"])])
        return case.real_run(plan, actual, **kwargs)

    monkeypatch.setattr(h, "run_step", measurement_step)
    retained = case.owner / ".temp/outer-receipt.json"
    retained.write_text('{"exit_code":1,"classification":"synthetic retained outer"}\n')
    data = {
        "schema": m.SCHEMA, "owner": case.data["owner"],
        "original_plan": {"path": ".temp/attempt/plan.json",
                          "sha256": sha(case.attempt / "plan.json")},
        "original_failure": {"path": ".temp/attempt/failure.json",
                             "sha256": sha(case.attempt / "failure.json")},
        "original_probe": {"path": ".temp/attempt/steps/probe/receipt.json",
                           "sha256": sha(case.attempt / "steps/probe/receipt.json")},
        "retained_inputs": [{"path": ".temp/outer-receipt.json", "sha256": sha(retained)}],
        "attempt": ".temp/measurement-01", "helper_sha256": sha(m.HELPER),
        "provisioning_sha256": sha(h.HELPER), "transport_sha256": sha(h.TRANSPORT),
        "timeout_seconds": 10, "output_bytes": 1024 * 1024}
    args = SimpleNamespace(owned_root=case.owner, request=case.owner / ".temp/measure-request.json",
                           request_sha256=None, plan_sha256=None)
    value = SimpleNamespace(m=m, case=case, data=data, args=args, calls=calls, controls=controls,
                            attempt=case.owner / data["attempt"], retained=retained)
    write_request(value)
    return value


def frozen(value):
    return {str(path.relative_to(value.case.attempt)): path.read_bytes()
            for path in value.case.attempt.rglob("*")
            if path.is_file() and ("steps" in path.parts or path.name in {"plan.json", "failure.json"})}


def reviewed(value):
    plan = value.m.prepare(value.args)
    value.args.plan_sha256 = value.m.files.digest(value.m.provision.encoded(plan))
    return plan


def test_unpinned_original_probe_is_refused(measurement):
    v = measurement
    v.data.pop("original_probe", None)
    write_request(v)
    with pytest.raises(ValueError, match="Invalid fields.*measurement request"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


def test_valid_changed_original_invocation_is_refused(measurement):
    v = measurement
    path = v.case.attempt / "steps/probe/invocation.json"
    value = json.loads(path.read_text())
    value["argv"] = ["invented-executable", "invented-argument"]
    path.chmod(0o600)
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="Original invocation differs"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


def test_plan_has_only_measurement_and_preserves_original(measurement):
    v = measurement
    before = frozen(v)
    plan = reviewed(v)
    assert not v.attempt.exists() and not v.calls
    assert plan["scope"] == "distinct_current_runtime_measurement"
    assert len(plan["commands"]) == 1 and plan["commands"][0]["name"] == "probe"
    assert plan["original_setup"]["status"] == "FAILED"
    assert len(plan["runtime_keys"]) == 14
    assert plan["preserved_inputs"][str(v.retained)]["sha256"] == sha(v.retained)
    assert plan["environment"]["HOME"] == str(v.attempt / "home")
    assert not plan["scientific_authorization"] and not plan["authorizes_reviewer_launch"]
    assert frozen(v) == before


def test_measurement_only_success_has_distinct_receipts_and_no_setup_reclassification(measurement):
    v = measurement
    before = frozen(v)
    plan = reviewed(v)
    result = v.m.measure(v.args)
    assert len(v.calls) == 1
    assert v.calls[0] == v.m.measurement_command(plan, v.args.plan_sha256)
    assert len(result["probe"]["runtime"]) == 14 and result["production_coverage"] == 0
    assert result["original_setup_status"] == "FAILED"
    assert result["original_setup_reclassified"] is False
    assert not result["scientific_authorization"] and not result["authorizes_reviewer_launch"]
    assert not result["retry_or_cleanup_authorized"]
    assert frozen(v) == before and not (v.case.attempt / "completion.json").exists()
    assert (v.attempt / "completion.json").is_file()
    assert not (v.attempt / "failure.json").exists()
    with pytest.raises(ValueError, match="Occupied measurement"):
        v.m.measure(v.args)
    assert len(v.calls) == 1  # Completed observations are never replayed.


def test_changed_original_probe_receipt_hash_refuses(measurement):
    v = measurement
    path = v.case.attempt / "steps/probe/receipt.json"
    value = json.loads(path.read_text())
    value["exit_code"] = 9
    path.chmod(0o600)
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="Input hash differs"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


@pytest.mark.parametrize("exit_code,termination", [(None, "exited"), (0, "exited"), (7, "timeout")])
def test_unknown_or_different_original_terminal_boundary_refuses(
        measurement, exit_code, termination):
    v = measurement
    path = v.case.attempt / "steps/probe/receipt.json"
    value = json.loads(path.read_text())
    value.update(exit_code=exit_code, termination=termination)
    path.chmod(0o600)
    path.write_text(json.dumps(value))
    v.data["original_probe"]["sha256"] = sha(path)
    write_request(v)
    with pytest.raises(ValueError, match="Original child exit/termination"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


def test_owner_change_after_reservation_prevents_child_and_keeps_failure(measurement, monkeypatch):
    v = measurement
    reviewed(v)
    real = v.m._prepare

    def changed(args, **kwargs):
        if kwargs.get("occupied"):
            (v.case.owner / "owner.txt").write_text("concurrent post-reservation edit")
        return real(args, **kwargs)

    monkeypatch.setattr(v.m, "_prepare", changed)
    with pytest.raises(ValueError, match="Owner state changed"):
        v.m.measure(v.args)
    assert not v.calls
    assert (v.attempt / "plan.json").is_file()
    assert (v.attempt / "failure.json").is_file()
    assert not (v.attempt / "completion.json").exists()


def test_unreviewed_plan_cannot_reserve_or_execute(measurement):
    v = measurement
    v.args.plan_sha256 = "0" * 64
    with pytest.raises(ValueError, match="Reviewed measurement plan differs"):
        v.m.measure(v.args)
    assert not v.attempt.exists() and not v.calls


@pytest.mark.parametrize("field", ["helper_sha256", "provisioning_sha256", "transport_sha256"])
def test_changed_producer_pin_refuses_before_reservation(measurement, field):
    v = measurement
    v.data[field] = "0" * 64
    write_request(v)
    with pytest.raises(ValueError, match="Input hash differs"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


@pytest.mark.parametrize("name", [".temp/attempt", ".temp/clone", ".temp/source",
                                  ".temp/clone/new-measurement"])
def test_overlapping_output_refuses(measurement, name):
    v = measurement
    v.data["attempt"] = name
    write_request(v)
    with pytest.raises(ValueError, match="overlaps protected"):
        v.m.prepare(v.args)
    assert not v.calls


@pytest.mark.parametrize("name", ["plan.json", "failure.json", "steps/probe/stdout",
                                  "steps/probe/receipt.json", "steps/clone/invocation.json"])
def test_changed_original_evidence_refuses(measurement, name):
    v = measurement
    reviewed(v)
    path = v.case.attempt / name
    path.chmod(0o600)
    path.write_text("changed retained evidence\n")
    with pytest.raises((ValueError, KeyError)):
        v.m.measure(v.args)
    assert not v.attempt.exists() and not v.calls
    assert path.read_text() == "changed retained evidence\n"


def test_completion_marker_is_preserved_and_blocks_observation(measurement):
    v = measurement
    (v.case.attempt / "completion.json").symlink_to(v.case.attempt / "missing")
    with pytest.raises(ValueError, match="completion marker exists"):
        v.m.prepare(v.args)
    assert (v.case.attempt / "completion.json").is_symlink()
    assert not v.calls


@pytest.mark.parametrize("scope", ["source", "destination"])
def test_extra_ignored_execution_source_refuses(measurement, scope):
    v = measurement
    fixture_file(getattr(v.case, scope) / "src/.temp/injected.py", b"# synthetic contaminant\n")
    with pytest.raises(ValueError, match="Protected source membership"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


def test_duplicate_json_key_refuses_before_action(measurement):
    v = measurement
    raw = v.args.request.read_text().rstrip()
    v.args.request.write_text(raw[:-1] + ', "schema": "' + v.m.SCHEMA + '"}\n')
    v.args.request_sha256 = sha(v.args.request)
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


def test_nonregular_retained_input_refuses_without_blocking(measurement):
    import os

    v = measurement
    fifo = v.case.owner / ".temp/retained.fifo"
    os.mkfifo(fifo, 0o600)
    v.data["retained_inputs"] = [{"path": ".temp/retained.fifo", "sha256": "0" * 64}]
    write_request(v)
    with pytest.raises(ValueError, match="owned regular file"):
        v.m.prepare(v.args)
    assert not v.attempt.exists() and not v.calls


def test_owner_change_before_reservation_prevents_measurement(measurement, monkeypatch):
    v = measurement
    reviewed(v)
    real = v.m._prepare
    count = 0

    def changed(args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            (v.case.owner / "owner.txt").write_text("concurrent owner edit")
        return real(args, **kwargs)

    monkeypatch.setattr(v.m, "_prepare", changed)
    with pytest.raises(ValueError, match="Owner state changed"):
        v.m.measure(v.args)
    assert not v.attempt.exists() and not v.calls


@pytest.mark.parametrize("fault", ["nonzero", "bad_runtime", "changed_original_after_probe"])
def test_measurement_failure_retains_partial_receipts_without_old_attempt_repair(
        measurement, monkeypatch, fault):
    v = measurement
    before = frozen(v)
    reviewed(v)
    if fault == "nonzero":
        v.controls["exit"] = 7
    elif fault == "bad_runtime":
        v.controls["bad_runtime"] = True
    else:
        real = v.m.provision.run_step

        def changed(*args, **kwargs):
            result = real(*args, **kwargs)
            v.retained.write_text("changed external retained receipt")
            return result

        monkeypatch.setattr(v.m.provision, "run_step", changed)
    with pytest.raises((ValueError, RuntimeError)):
        v.m.measure(v.args)
    assert len(v.calls) == 1 and frozen(v) == before
    failure = json.loads((v.attempt / "failure.json").read_text())
    assert failure["original_setup_status"] == "FAILED"
    assert failure["completion_marker_may_exist"] is False
    assert (v.attempt / "steps/probe/receipt.json").is_file()
    assert not (v.attempt / "completion.json").exists()


def test_post_publication_error_keeps_marker_and_refuses_retry(measurement, monkeypatch):
    v = measurement
    reviewed(v)
    real = v.m.files.publish

    def changed(path, value):
        result = real(path, value)
        if path == v.attempt / "completion.json":
            raise OSError("synthetic directory-flush failure after publication")
        return result

    monkeypatch.setattr(v.m.files, "publish", changed)
    with pytest.raises(OSError):
        v.m.measure(v.args)
    assert (v.attempt / "completion.json").is_file()
    assert json.loads((v.attempt / "failure.json").read_text())["completion_marker_may_exist"]
    with pytest.raises(ValueError, match="Occupied measurement"):
        v.m.measure(v.args)
    assert len(v.calls) == 1
