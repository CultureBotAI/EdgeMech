"""Task70 lease-publication regressions; issues220/228, UTC2026-11-29.

Independent pre-fix source f19796da and its two meaningful failures are retained
privately. This maintained successor uses real LockManager ownership with a
synthetic clock, synthetic canonical inputs and no live campaign mutation.
"""
from __future__ import annotations

import time
from contextlib import ExitStack
from datetime import timedelta

import pytest
from test_existing_worker_readiness import LockManager, finish, invoke, terminal
from test_existing_worker_readiness import operation as operation
from test_m5_review_worker import production_worker as production_worker
from test_m5_review_worker import worker as worker
from test_occurrence_review import case as case


@pytest.fixture
def contender(operation):
    locks = operation[5]
    with ExitStack() as leases:
        yield LockManager({**locks, "my_id": "synthetic-cooperating-successor"}), leases


@pytest.mark.parametrize("stage", ["operation", "finalize"])
@pytest.mark.parametrize("point", ["after_replay", "after_pending_fsync"])
@pytest.mark.parametrize("failure", ["control", "contender", "deadline"])
def test_publication_requires_current_lease_and_deadline(operation, contender, monkeypatch, stage, point, failure):
    e, module, args, controls, _, locks, config, _, _ = operation
    output = args.workdir / config["output"]
    if stage == "finalize":
        invoke(operation)
        terminal(operation)
    calls = list(controls["production_commands"])
    pair = module.inspect_production_pair(args.workdir, config["production"]) if stage == "finalize" else None
    clock = {"utc": LockManager._utc_now(), "monotonic": time.monotonic(), "injected": False}
    monkeypatch.setattr(LockManager, "_utc_now", staticmethod(lambda: clock["utc"]))
    monkeypatch.setattr(e.time, "monotonic", lambda: clock["monotonic"])
    competitor, leases = contender
    marker = output / ("readiness-receipt.json" if stage == "finalize" else "operation-result.json")

    def inject():
        if clock["injected"]:
            return
        clock["injected"] = True
        if failure == "contender":
            clock["utc"] += timedelta(seconds=e.LEASE_SECONDS + 1)
            leases.enter_context(competitor.lock("edgemech", "synthetic-successor", timeout=600))
        elif failure == "deadline":
            clock["monotonic"] += e.OPERATION_SECONDS + 1

    replay, write = e.validate_operation, e.exclusive

    def slow_replay(*args, **kwargs):
        result = replay(*args, **kwargs)
        if point == "after_replay":
            inject()
        return result

    def slow_pending(path, raw):
        result = write(path, raw)
        if point == "after_pending_fsync" and path == marker.with_name("." + marker.name + ".pending"):
            inject()
        return result

    monkeypatch.setattr(e, "validate_operation", slow_replay)
    monkeypatch.setattr(e, "exclusive", slow_pending)
    action = finish if stage == "finalize" else invoke
    if failure == "control":
        action(operation)
        assert marker.exists()
    else:
        with pytest.raises(ValueError, match="Owner lease changed|deadline elapsed"):
            action(operation)
        assert not marker.exists()
        if stage == "finalize" and point == "after_replay":
            assert not (output / "completed-native.jsonl").exists()
        if point == "after_pending_fsync":
            assert marker.with_name("." + marker.name + ".pending").is_file()
    assert clock["injected"]
    if failure == "contender":
        assert competitor.check_lock("edgemech")["locked_by"] == competitor.my_id
    else:
        assert competitor.check_lock("edgemech") is None
    if stage == "finalize":
        assert controls["production_commands"] == calls
        assert module.inspect_production_pair(args.workdir, config["production"]) == pair
    else:
        assert sum("save" in c for c in controls["production_commands"]) == 1
        assert sum("check" in c for c in controls["production_commands"]) == 1


@pytest.mark.parametrize("failure", ["control", "contender", "deadline"])
def test_last_return_pin_read_is_inside_the_owned_deadline(operation, contender, monkeypatch, failure):
    e, module, args, controls, _, _, config, _, _ = operation
    competitor, leases = contender
    marker = args.workdir / config["output"] / "operation-result.json"
    clock = {"utc": LockManager._utc_now(), "monotonic": time.monotonic(), "reads": 0}
    monkeypatch.setattr(LockManager, "_utc_now", staticmethod(lambda: clock["utc"]))
    monkeypatch.setattr(e.time, "monotonic", lambda: clock["monotonic"])
    original = e.read

    def slow_final_pin(path, *args, **kwargs):
        raw = original(path, *args, **kwargs)
        if path == marker:
            clock["reads"] += 1
            if clock["reads"] == 2:
                if failure == "contender":
                    clock["utc"] += timedelta(seconds=e.LEASE_SECONDS + 1)
                    leases.enter_context(competitor.lock("edgemech", "return-pin-successor", timeout=600))
                elif failure == "deadline":
                    clock["monotonic"] += e.OPERATION_SECONDS + 1
        return raw

    monkeypatch.setattr(e, "read", slow_final_pin)
    if failure == "control":
        assert invoke(operation)["readiness"] is False
    else:
        with pytest.raises(ValueError, match="Owner lease changed|deadline elapsed"):
            invoke(operation)
        assert (marker.parent / "failure.json").is_file()
        with pytest.raises(ValueError, match="Failed operation"):
            finish(operation)
    assert clock["reads"] >= 2 and marker.is_file()
    assert sum("save" in c for c in controls["production_commands"]) == 1
    assert sum("check" in c for c in controls["production_commands"]) == 1
    module.inspect_production_pair(args.workdir, config["production"])
    if failure == "contender":
        assert competitor.check_lock("edgemech")["locked_by"] == competitor.my_id
    else:
        assert competitor.check_lock("edgemech") is None
