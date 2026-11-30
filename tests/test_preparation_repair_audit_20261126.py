"""Issue228 successor: synthetic native-source archives stay inert and append-only."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts/adhoc"


@pytest.fixture
def audit_copy(tmp_path):
    root = tmp_path / "synthetic-checkout"
    scripts = root / "scripts/adhoc"
    scripts.mkdir(parents=True)
    for name in ("preparation_receipt_20261126.py", "preparation_repair_audit_20261126.py"):
        shutil.copyfile(SCRIPTS / name, scripts / name)
    work = root / ".temp/preparation-repairs-236-238-20261126"
    work.mkdir(parents=True)
    return root, work


def execute(audit_copy, *args):
    root, work = audit_copy
    result = subprocess.run([sys.executable, str(root / "scripts/adhoc/preparation_repair_audit_20261126.py"),
                             *map(str, args)], cwd=root, capture_output=True, timeout=8,
                            env={"PATH": os.defpath, "TMPDIR": str(root.parent),
                                 "PYTHONPYCACHEPREFIX": str(root.parent / "pycache")})
    logs = root.parent / "invocations"
    logs.mkdir(exist_ok=True)
    index = len(list(logs.glob("*.stdout")))
    (logs / f"{index}.stdout").write_bytes(result.stdout)
    (logs / f"{index}.stderr").write_bytes(result.stderr)
    return result


def synthetic_history(root):
    items = []
    for timestamp, payload in [
        ("2000-01-01T00:00:00Z", {"type": "custom_tool_call", "name": "exec",
                                "call_id": "excluded", "input": "earlier source"}),
        ("2000-01-01T00:00:01Z", {"type": "custom_tool_call", "name": "exec",
                                "call_id": "included", "input": "NEVER EXECUTE THIS HISTORICAL SOURCE\n"}),
        ("2000-01-01T00:00:02Z", {"type": "custom_tool_call_output", "call_id": "included",
                                "output": "historical synthetic output"}),
        ("2000-01-01T00:00:03Z", {"type": "function_call", "name": "wait",
                                "call_id": "unpaired", "arguments": '{"synthetic":true}'}),
    ]:
        items.append((json.dumps({"timestamp": timestamp, "type": "response_item",
                                  "payload": payload}) + "\n").encode())
    history = root / "synthetic-native.jsonl"
    history.write_bytes(b"".join(items) + b'{"unfinished":')
    return history, items


def test_historical_sources_preserve_exact_bytes_and_pairing(audit_copy):
    root, work = audit_copy
    history, items = synthetic_history(root)
    original = history.read_bytes()
    result = execute(audit_copy, "archive", "--history", history,
                     "--after", "2000-01-01T00:00:00Z", "--until", "2000-01-01T00:00:03Z",
                     "--output", work / "archive")
    assert result.returncode == 0
    assert history.read_bytes() == original
    assert (work / "archive/native-tool-records.jsonl").read_bytes() == b"".join(items[1:])
    assert (work / "archive/producer-0000.original.txt").read_bytes() == b"NEVER EXECUTE THIS HISTORICAL SOURCE\n"
    manifest = json.loads((work / "archive/manifest.json").read_bytes())
    assert manifest["historical_executions_replayed"] is False
    assert [c["execution_evidence"] for c in manifest["calls"]] == [
        "paired_native_output", "output_not_in_snapshot"]
    assert manifest["calls"][0]["original_timestamp"] == "2000-01-01T00:00:01Z"


@pytest.mark.parametrize("bad", ["traversal", "existing", "history_symlink"])
def test_archive_invalid_destinations_leave_existing_bytes(audit_copy, bad):
    root, work = audit_copy
    history, _ = synthetic_history(root)
    original = history.read_bytes()
    output = work / "archive"
    if bad == "traversal":
        output = work / ".." / ".." / "leaked"
    elif bad == "existing":
        output.mkdir()
        (output / "retained").write_bytes(b"retain")
    else:
        alias = root / "alias.jsonl"
        alias.symlink_to(history)
        history = alias
    result = execute(audit_copy, "archive", "--history", history,
                     "--after", "2000-01-01T00:00:00Z", "--output", output)
    assert result.returncode != 0
    assert history.read_bytes() == original
    assert not (root / "leaked").exists()
    if bad == "existing":
        assert (output / "retained").read_bytes() == b"retain"
    else:
        assert not output.exists()


def test_command_failure_is_retained_as_failure(audit_copy):
    root, work = audit_copy
    result = execute(audit_copy, "run", "--output", work / "failure", "--",
                     sys.executable, "-c", "print('synthetic failure');raise SystemExit(7)")
    assert result.returncode == 7
    receipt = json.loads((work / "failure/receipt.json").read_bytes())
    assert receipt["exit_code"] == 7
    assert receipt["classification"] == "OFFLINE_ENGINEERING_REPAIR_COMMAND_NOT_CANARY"
    assert (work / "failure/stdout").read_bytes() == b"synthetic failure\n"


def test_command_cache_symlink_refuses_before_execution(audit_copy):
    root, work = audit_copy
    outside = root.parent / "outside"
    outside.mkdir()
    (outside / "retained").write_bytes(b"retain")
    (work / "tmp").symlink_to(outside)
    result = execute(audit_copy, "run", "--output", work / "run", "--",
                     sys.executable, "-c", "from pathlib import Path;Path('ran').touch()")
    assert result.returncode != 0
    assert not (root / "ran").exists()
    assert not (work / "run").exists()
    assert (outside / "retained").read_bytes() == b"retain"


@pytest.mark.parametrize("mode", ["valid", "tracked_symlink", "existing_output"])
def test_build_snapshot_pins_working_bytes_and_preserves_sources(audit_copy, mode):
    root, work = audit_copy
    payload = root / "candidate.txt"
    payload.write_bytes(b"synthetic candidate")
    for command in (["git", "init", "-q"], ["git", "add", "candidate.txt"]):
        subprocess.run(command, cwd=root, check=True, capture_output=True)
    payload.write_bytes(b"updated working bytes")
    output = work / "build"
    outside = root.parent / "outside"
    outside.write_bytes(b"untouched")
    if mode == "tracked_symlink":
        payload.unlink()
        payload.symlink_to(outside)
    elif mode == "existing_output":
        output.mkdir()
        (output / "retained").write_bytes(b"retain")
    result = execute(audit_copy, "snapshot", "--output", output)
    assert outside.read_bytes() == b"untouched"
    if mode == "valid":
        assert result.returncode == 0
        assert payload.read_bytes() == b"updated working bytes"
        assert (output / "source/candidate.txt").read_bytes() == payload.read_bytes()
        receipt = json.loads((output / "manifest.json").read_bytes())
        assert receipt["source_files"] == 1
        assert receipt["originals_unchanged"] is True
    else:
        assert result.returncode != 0
        assert not (output / "manifest.json").exists()
        assert not (output / "source").exists()
        if mode == "existing_output":
            assert (output / "retained").read_bytes() == b"retain"


def group_absent(pgid):
    with pytest.raises(ProcessLookupError):
        os.killpg(pgid, 0)


@pytest.mark.parametrize("exit_code", [0, 7])
def test_bounded_short_command_keeps_actual_outcome(audit_copy, exit_code):
    root, work = audit_copy
    result = execute(audit_copy, "run", "--output", work / "short",
                     "--timeout-seconds", "1", "--termination-grace-seconds", ".1", "--",
                     sys.executable, "-c", f"print('partial');raise SystemExit({exit_code})")
    assert result.returncode == exit_code
    receipt = json.loads((work / "short/receipt.json").read_bytes())
    observed = receipt["supervision"]
    assert receipt["exit_code"] == observed["command_returncode"] == exit_code
    assert observed["direct_child_joined"] is True
    assert observed["process_group_quiescent"] is True
    assert observed["term_sent"] is observed["kill_sent"] is False
    assert observed["deadline_met"] is None
    assert (work / "short/stdout").read_bytes() == b"partial\n"
    group_absent(observed["process_group"])


@pytest.mark.parametrize("ignore_term", [False, True])
def test_bounded_timeout_stops_writer_and_retains_partial_bytes(audit_copy, ignore_term):
    root, work = audit_copy
    program = (
        "import signal,sys,time\n"
        + ("signal.signal(signal.SIGTERM,signal.SIG_IGN)\n" if ignore_term else "")
        + "print('started',flush=True)\nprint('partial stderr',file=sys.stderr,flush=True)\n"
        "time.sleep(2)\nfrom pathlib import Path\nPath('late-write').write_text('wrong')\n"
    )
    result = execute(audit_copy, "run", "--output", work / "timeout",
                     "--timeout-seconds", ".2", "--termination-grace-seconds", ".1",
                     "--", sys.executable, "-c", program)
    assert result.returncode == 124
    receipt = json.loads((work / "timeout/receipt.json").read_bytes())
    observed = receipt["supervision"]
    assert observed["outcome"] == "timeout"
    assert observed["command_returncode"] == (-signal.SIGKILL if ignore_term else -signal.SIGTERM)
    assert observed["direct_child_joined"] is observed["process_group_quiescent"] is True
    assert observed["term_sent"] is True
    assert observed["kill_sent"] is ignore_term
    assert (work / "timeout/stdout").read_bytes() == b"started\n"
    assert (work / "timeout/stderr").read_bytes() == b"partial stderr\n"
    assert not (root / "late-write").exists()
    group_absent(observed["process_group"])


def test_absolute_deadline_reserves_cleanup_and_refuses_expired_start(audit_copy):
    root, work = audit_copy
    expired = time.monotonic_ns() - 1
    refused = execute(audit_copy, "run", "--output", work / "expired",
                      "--deadline-monotonic-ns", expired, "--",
                      sys.executable, "-c", "from pathlib import Path;Path('ran').touch()")
    assert refused.returncode == 124
    observed = json.loads((work / "expired/receipt.json").read_bytes())["supervision"]
    assert observed["outcome"] == "deadline_exhausted"
    assert observed["launched"] is False and observed["pid"] is None
    assert not (root / "ran").exists()
    deadline = time.monotonic_ns() + 1_500_000_000
    timed = execute(audit_copy, "run", "--output", work / "deadline",
                    "--timeout-seconds", "30", "--termination-grace-seconds", ".1",
                    "--deadline-monotonic-ns", deadline, "--", sys.executable, "-c",
                    "import time;print('started',flush=True);time.sleep(2)")
    assert timed.returncode == 124
    observed = json.loads((work / "deadline/receipt.json").read_bytes())["supervision"]
    assert observed["outcome"] == "timeout"
    assert observed["admitted_run_seconds"] < 1.5
    assert observed["finished_monotonic_ns"] <= deadline
    assert observed["deadline_met"] is True
    assert observed["process_group_quiescent"] is True
    group_absent(observed["process_group"])


@pytest.mark.parametrize("options", [
    ["--timeout-seconds", "nan"], ["--timeout-seconds", "inf"],
    ["--timeout-seconds", "0"], ["--deadline-monotonic-ns", "0"],
    ["--deadline-monotonic-ns", str(2**64)],
    ["--termination-grace-seconds", ".1"],
    ["--timeout-seconds", "1", "--termination-grace-seconds", "nan"],
])
def test_invalid_bound_refuses_before_reservation(audit_copy, options):
    root, work = audit_copy
    result = execute(audit_copy, "run", "--output", work / "invalid", *options,
                     "--", sys.executable, "-c", "from pathlib import Path;Path('ran').touch()")
    assert result.returncode != 0
    assert not (work / "invalid").exists()
    assert not (root / "ran").exists()


def test_bounded_spawn_failure_retains_receipt_without_process_claim(audit_copy):
    root, work = audit_copy
    result = execute(audit_copy, "run", "--output", work / "spawn",
                     "--timeout-seconds", "1", "--", root / "absent-executable")
    assert result.returncode == 1
    receipt = json.loads((work / "spawn/receipt.json").read_bytes())
    assert receipt["supervision"]["outcome"] == "spawn_failed"
    assert receipt["supervision"]["launched"] is False
    assert receipt["supervision"]["process_group_quiescent"] is None
    assert "FileNotFoundError" in receipt["error"]


def test_interrupting_audit_joins_its_writer_and_keeps_receipt(audit_copy):
    root, work = audit_copy
    script = root / "scripts/adhoc/preparation_repair_audit_20261126.py"
    command = [sys.executable, str(script), "run", "--output", str(work / "interrupted"),
               "--timeout-seconds", "5", "--termination-grace-seconds", ".1", "--",
               sys.executable, "-c", "import time;print('ready',flush=True);time.sleep(2)"]
    with (root.parent / "interrupted.stdout").open("wb") as stdout, (
            root.parent / "interrupted.stderr").open("wb") as stderr:
        process = subprocess.Popen(command, cwd=root, stdout=stdout, stderr=stderr,
                                   start_new_session=True,
                                   env={"PATH": os.defpath, "TMPDIR": str(root.parent),
                                        "PYTHONPYCACHEPREFIX": str(root.parent / "pycache")})
        try:
            boundary = time.monotonic() + 3
            child_stdout = work / "interrupted/stdout"
            while (not child_stdout.exists() or b"ready" not in child_stdout.read_bytes()):
                assert process.poll() is None and time.monotonic() < boundary
                time.sleep(.01)
            process.send_signal(signal.SIGTERM)
            assert process.wait(timeout=3) == 128 + signal.SIGTERM
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=3)
    receipt = json.loads((work / "interrupted/receipt.json").read_bytes())
    observed = receipt["supervision"]
    assert observed["outcome"] == "interrupted"
    assert observed["interrupt_signal"] == signal.SIGTERM
    assert observed["command_returncode"] == -signal.SIGTERM
    assert observed["direct_child_joined"] is observed["process_group_quiescent"] is True
    assert (work / "interrupted/stdout").read_bytes() == b"ready\n"
    group_absent(observed["process_group"])


def test_same_group_child_is_stopped_and_reaped_before_receipt(audit_copy):
    root, work = audit_copy
    child = "import time;from pathlib import Path;time.sleep(2);Path('late-child').touch()"
    program = (
        "import os,signal,subprocess,sys,time\n"
        f"child=subprocess.Popen([sys.executable,'-c',{child!r}])\n"
        "def stopping(signum,frame):\n"
        " child.wait(timeout=1)\n raise SystemExit(0)\n"
        "signal.signal(signal.SIGTERM,stopping)\n"
        "print(child.pid,flush=True)\ntime.sleep(2)\n"
    )
    result = execute(audit_copy, "run", "--output", work / "child",
                     "--timeout-seconds", ".3", "--termination-grace-seconds", ".3",
                     "--", sys.executable, "-c", program)
    receipt = json.loads((work / "child/receipt.json").read_bytes())
    observed = receipt["supervision"]
    try:
        assert result.returncode == 124
        assert observed["direct_child_joined"] is observed["process_group_quiescent"] is True
        assert observed["command_returncode"] == 0  # Parent reaped its signalled child.
        with pytest.raises(ProcessLookupError):
            os.kill(int((work / "child/stdout").read_text().strip()), 0)
        group_absent(observed["process_group"])
        assert not (root / "late-child").exists()
    finally:
        try:
            os.killpg(observed["process_group"], signal.SIGKILL)
        except ProcessLookupError:
            pass


def test_signal_during_spawn_keeps_the_created_handle_for_cleanup(audit_copy):
    root, work = audit_copy
    driver = (
        "import os,signal,sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0,str(Path.cwd()/'scripts/adhoc'))\n"
        "import preparation_repair_audit_20261126 as audit\n"
        "original=audit.subprocess.Popen\n"
        "def spawn(*args,**kwargs):\n"
        " child=original(*args,**kwargs)\n"
        " os.kill(os.getpid(),signal.SIGTERM)\n"
        " return child\n"
        "audit.subprocess.Popen=spawn\n"
        "code,pin=audit.run([sys.executable,'-c','import time;time.sleep(2)'],"
        "Path.cwd()/'.temp/preparation-repairs-236-238-20261126/spawn-interrupt',"
        "timeout_seconds=1,termination_grace_seconds=.1)\n"
        "raise SystemExit(code)\n"
    )
    result = subprocess.run([sys.executable, "-c", driver], cwd=root, capture_output=True,
                            timeout=5, env={"PATH": os.defpath, "TMPDIR": str(root.parent),
                                            "PYTHONPYCACHEPREFIX": str(root.parent / "pycache")})
    (root.parent / "spawn-interrupt.stdout").write_bytes(result.stdout)
    (root.parent / "spawn-interrupt.stderr").write_bytes(result.stderr)
    assert result.returncode == 128 + signal.SIGTERM
    observed = json.loads((work / "spawn-interrupt/receipt.json").read_bytes())["supervision"]
    assert observed["outcome"] == "interrupted"
    assert observed["launched"] is True
    assert observed["direct_child_joined"] is observed["process_group_quiescent"] is True
    group_absent(observed["process_group"])


def test_cleanup_observation_failure_cannot_claim_release_evidence(audit_copy):
    root, work = audit_copy
    driver = (
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0,str(Path.cwd()/'scripts/adhoc'))\n"
        "import preparation_repair_audit_20261126 as audit\n"
        "def unavailable(pgid):\n raise PermissionError('injected observation failure')\n"
        "audit.group_exists=unavailable\n"
        "code,pin=audit.run([sys.executable,'-c','print(123)'],"
        "Path.cwd()/'.temp/preparation-repairs-236-238-20261126/cleanup-failure',"
        "timeout_seconds=1,termination_grace_seconds=.05)\n"
        "raise SystemExit(code)\n"
    )
    result = subprocess.run([sys.executable, "-c", driver], cwd=root, capture_output=True,
                            timeout=5, env={"PATH": os.defpath, "TMPDIR": str(root.parent),
                                            "PYTHONPYCACHEPREFIX": str(root.parent / "pycache")})
    (root.parent / "cleanup-failure.stdout").write_bytes(result.stdout)
    (root.parent / "cleanup-failure.stderr").write_bytes(result.stderr)
    assert result.returncode == 125
    receipt = json.loads((work / "cleanup-failure/receipt.json").read_bytes())
    observed = receipt["supervision"]
    assert observed["outcome"] == "cleanup_failed"
    assert observed["command_returncode"] == 0
    assert observed["direct_child_joined"] is True
    assert observed["process_group_quiescent"] is False
    assert observed["cleanup_errors"]
    assert "preserve ownership" in receipt["error"]
    assert (work / "cleanup-failure/stdout").read_bytes() == b"123\n"
    group_absent(observed["process_group"])


@pytest.mark.parametrize("first_signal", [signal.SIGINT, signal.SIGTERM])
@pytest.mark.parametrize("cleanup_case", ["exited", "live_writer", "observation_failure"])
def test_first_and_repeated_signals_during_cleanup_are_retained(
        audit_copy, first_signal, cleanup_case):
    """Issue265: cancellation in cleanup must survive without skipping group teardown."""
    root, work = audit_copy
    repeated_signal = signal.SIGTERM if first_signal == signal.SIGINT else signal.SIGINT
    child = ("import time;print('partial',flush=True);time.sleep(30)"
             if cleanup_case == "live_writer" else "print('partial',flush=True)")
    driver = (
        "import os,signal,sys\nfrom pathlib import Path\n"
        "sys.path.insert(0,str(Path.cwd()/'scripts/adhoc'))\n"
        "import preparation_repair_audit_20261126 as audit\n"
        "original=audit.close_command_group\n"
        "def cleanup(process,grace,observation):\n"
        f" os.kill(os.getpid(),{int(first_signal)})\n"
        f" os.kill(os.getpid(),{int(repeated_signal)})\n"
        + (" def unavailable(pgid):\n  raise PermissionError('injected cleanup observation failure')\n"
           " audit.group_exists=unavailable\n" if cleanup_case == "observation_failure" else "")
        + " return original(process,grace,observation)\n"
        "audit.close_command_group=cleanup\n"
        f"code,pin=audit.run([sys.executable,'-c',{child!r}],"
        "Path.cwd()/'.temp/preparation-repairs-236-238-20261126/cleanup-interrupt',"
        "timeout_seconds=.2,termination_grace_seconds=.1)\n"
        "raise SystemExit(code)\n"
    )
    result = subprocess.run([sys.executable, "-c", driver], cwd=root, capture_output=True,
                            timeout=5, env={"PATH": os.defpath, "TMPDIR": str(root.parent),
                                            "PYTHONPYCACHEPREFIX": str(root.parent / "pycache")})
    (root.parent / "cleanup-interrupt.stdout").write_bytes(result.stdout)
    (root.parent / "cleanup-interrupt.stderr").write_bytes(result.stderr)
    receipt = json.loads((work / "cleanup-interrupt/receipt.json").read_bytes())
    observed = receipt["supervision"]
    assert observed["interrupt_signal"] == first_signal
    assert observed["direct_child_joined"] is True
    assert observed["command_returncode"] == (-signal.SIGTERM if cleanup_case == "live_writer" else 0)
    assert (work / "cleanup-interrupt/stdout").read_bytes() == b"partial\n"
    group_absent(observed["process_group"])
    if cleanup_case == "observation_failure":
        assert result.returncode == receipt["exit_code"] == 125
        assert observed["outcome"] == "cleanup_failed"
        assert observed["process_group_quiescent"] is False
        assert observed["cleanup_errors"]
        assert "preserve ownership" in receipt["error"]
    else:
        assert result.returncode == receipt["exit_code"] == 128 + first_signal
        assert observed["outcome"] == "interrupted"
        assert observed["process_group_quiescent"] is True
        assert observed["term_sent"] is (cleanup_case == "live_writer")
