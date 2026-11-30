#!/usr/bin/env python3
"""Offline subprocess fixture driver for retained-input lifetime regressions.

Purpose/inputs: issues220/228/M80,2026-11-30 UTC, method lineage2026-11-29;
exact synthetic fixture descriptor
and candidate helper. Outputs: synthetic attempt artifacts and stdout observations.
Never accepts a real campaign: the marker, roots and source bytes are checked.
This test-only driver is not a live invocation or producer of historical evidence.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--helper", type=Path, required=True)
    parser.add_argument("--scenario", choices=("success", "stall", "cancel", "eof",
                                              "legacy-eof", "legacy-writer", "terminal-success",
                                              "terminal-slow", "terminal-blocked-output",
                                              "terminal-blocked-error"), required=True)
    parser.add_argument("--supervisor", action="store_true")
    options = parser.parse_args()
    root = options.fixture.parent.resolve()
    assert (root / "SYNTHETIC-ONLY").read_bytes() == b"retained-input-test-fixture\n"
    args = SimpleNamespace(**json.loads(options.fixture.read_bytes()))
    for key in ("manifest", "owned_root", "claw", "plan"):
        value = Path(getattr(args, key)).resolve()
        assert value.is_relative_to(root)
        setattr(args, key, value)
    value = json.loads(args.manifest.read_bytes())
    for role in ("source", "destination"):
        assert Path(value[role]["root"]).resolve().is_relative_to(root)
    assert len(value["members"]) == 2
    assert {row["sha256"] for row in value["members"]} == {
        hashlib.sha256(b'{"synthetic": true}\n').hexdigest(),
        hashlib.sha256(b"<synthetic/>\n").hexdigest()}
    if options.supervisor:
        command = [sys.executable, "-B", __file__, "--fixture", str(options.fixture),
                   "--helper", str(options.helper), "--scenario", options.scenario]
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL)
        print("CHILD_PID=" + str(child.pid), flush=True)
        return child.wait()
    spec = importlib.util.spec_from_file_location("retained_probe_candidate", options.helper)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    exec(compile(options.helper.read_bytes(), str(options.helper), "exec"), module.__dict__)
    os.umask(0o077)
    if options.scenario.startswith("terminal-"):
        # Exercise the actual main boundary with a synthetic plan, never copy.
        args.derive_manifest, args.apply, args.seconds = False, False, 0.1
        module.parser = lambda: SimpleNamespace(parse_args=lambda: args)
        result = {"synthetic_terminal": "x" * (1024 * 1024) if options.scenario ==
                  "terminal-blocked-output" else True}
        module.plan = lambda args, budget: result
        if options.scenario == "terminal-slow":
            original = module.encoded
            def slow(value):
                time.sleep(0.3)
                return original(value)
            module.encoded = slow
        if options.scenario == "terminal-blocked-error":
            os.set_blocking(2, False)
            try:
                while True:
                    os.write(2, b"synthetic-full-error-pipe\n" * 128)
            except BlockingIOError:
                # Exhaust the residual space too, so even a tiny diagnostic
                # must encounter backpressure in the independent parent test.
                while True:
                    try:
                        os.write(2, b"x")
                    except BlockingIOError:
                        break
            finally:
                os.set_blocking(2, True)
            def refuse(args, budget):
                raise ValueError("synthetic plan refusal")
            module.plan = refuse
        return module.main()
    args.outer_deadline_monotonic_ns = time.monotonic_ns() + int((args.seconds + 10) * 1e9)
    target = Path(value["destination"]["root"])
    leaf = target / value["members"][0]["path"]
    if options.scenario == "legacy-writer":
        leaf.parent.mkdir(parents=True, mode=0o700)
        with leaf.open("xb", buffering=0) as stream:
            stream.write(b"synthetic legacy writer started\n")
            print("OWNED_WRITE_ACTIVE=" + str(os.getpid()), flush=True)
            for _ in range(8):
                time.sleep(0.15)
                stream.write(b"synthetic continuing write\n")
        return 0
    real_write = module.os.write
    signalled = False

    def observe_write(fd, raw):
        nonlocal signalled
        if leaf.exists() and os.fstat(fd).st_ino == leaf.stat().st_ino and not signalled:
            signalled = True
            print("OWNED_WRITE_ACTIVE=" + str(os.getpid()), flush=True)
            time.sleep(60 if options.scenario in {"stall", "cancel"} else 0.8)
        return real_write(fd, raw)

    real_release = module.LockManager._release_owned_lock

    def observe_release(manager, resource, token):
        if leaf.exists():
            for fd in range(3, 256):
                try:
                    opened = os.fstat(fd)
                except OSError:
                    continue
                assert (opened.st_dev, opened.st_ino) != (leaf.stat().st_dev, leaf.stat().st_ino)
        print("RELEASE_WITHOUT_WRITER_HANDLES", flush=True)
        if options.scenario == "cancel":
            print("RELEASE_BEFORE_SECOND_SIGNAL", flush=True)
            time.sleep(0.4)
        return real_release(manager, resource, token)

    module.os.write = observe_write
    module.LockManager._release_owned_lock = observe_release
    if options.scenario == "legacy-eof":
        # Exact relevant old --hold loop, with the maintained context manager;
        # not a replay/certification of the old helper's unrelated config CLI.
        manager = module.LockManager({"locks_dir": root / "workspace/locks", "my_id": "old-holder"})
        with manager.lock("edgemech", "synthetic-old-holder", timeout=90):
            writer = subprocess.Popen([sys.executable, "-B", __file__, "--fixture",
                                       str(options.fixture), "--helper", str(options.helper),
                                       "--scenario", "legacy-writer"], stdin=subprocess.DEVNULL)
            for line in sys.stdin:
                if line.strip() == "release":
                    break
        print("LEGACY_RELEASED_ON_EOF", flush=True)
        return writer.wait()
    try:
        with module.Budget(args.seconds) as budget:
            result = module.apply(args, budget)
        print(json.dumps(result, sort_keys=True), flush=True)
        return 0
    except (Exception, module.Cancelled) as error:
        print(json.dumps({"error_type": type(error).__name__}), flush=True)
        return 124 if isinstance(error, module.Cancelled) else 1


if __name__ == "__main__":
    raise SystemExit(main())
