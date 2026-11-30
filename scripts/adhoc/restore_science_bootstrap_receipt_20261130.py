#!/usr/bin/env python3
"""Restore one retained bootstrap receipt through the reviewed intake primitives.

Purpose: original-A v3 replay prerequisite, issues #220/#228, UTC2026-11-30.
Inputs: pinned maintained intake module, exact private request and read-only plan.
Output: one absent private receipt plus actual stdout for the maintained auditor.
No preparation, canonical save, source edit, overwritten output or readiness claim.
Trusted cooperating workspace; failed writes remain for inspection, never retried.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import stat
from pathlib import Path


def encoded(value):
    return (json.dumps(value, sort_keys=True) + "\n").encode()


def load_intake(path, expected):
    path = Path(path)
    for parent in path.parents:
        if parent.is_symlink():
            raise ValueError("Symlink module ancestor")
    if path.is_symlink() or not path.is_file():
        raise ValueError("Nonregular intake module")
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Intake module hash differs")
    spec = importlib.util.spec_from_file_location("pinned_intake", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inspect(m, data, *, present=False):
    m.require(data.get("schema") == "edgemech-one-bootstrap-receipt/v1",
              "Wrong request schema")
    owner = m.directory(data["owner"]["root"])
    source = m.directory(data["source"]["root"])
    target = m.directory(data["destination"]["root"])
    m.require(source != target and source != owner and target != owner
              and source.is_relative_to(owner) and target.is_relative_to(owner)
              and not source.is_relative_to(target) and not target.is_relative_to(source),
              "Invalid source/destination roots")
    states = {}
    for name, root in (("owner", owner), ("source", source), ("destination", target)):
        pin = data[name]
        state = m.owner_state(root, pin["head"])
        m.require(state == pin["state"], "Owner/clone state changed: " + name)
        if name != "owner":
            m.require(m.git(root, "rev-parse", "HEAD^{tree}").decode().strip()
                      == pin["tree"], "Clone tree changed")
            m.require(not m.git(root, "diff", "HEAD", "--").strip(),
                      "Tracked clone content changed")
        states[name] = state
    name = data["receipt"]["path"]
    m.require(str(m.relative(name)).startswith(".temp/")
              and Path(name).name == "receipt.json", "Not private receipt")
    original = m.confined(source, name)
    destination = m.confined(target, name, missing=True)
    m.require(destination.parent.is_dir()
              and stat.S_IMODE(destination.parent.stat().st_mode) == 0o700,
              "Destination parent must exist as owned0700")
    pin = data["receipt"]
    m.require(pin["mode"] == "0400" and 0 < pin["bytes"] <= 65536,
              "Receipt bounds/mode differ")
    raw = m.read_regular(original, pin["sha256"], pin["bytes"])
    m.require(stat.S_IMODE(original.stat().st_mode) == 0o400,
              "Donor mode changed")
    if present:
        m.require(m.read_regular(destination, pin["sha256"], pin["bytes"]) == raw
                  and stat.S_IMODE(destination.stat().st_mode) == 0o400,
                  "Restored receipt differs")
    else:
        m.require(not os.path.lexists(destination), "Destination already exists")
    protected = data["protected_destination_inputs"]
    m.require(protected and len({p["path"] for p in protected}) == len(protected),
              "Missing or duplicate protected inputs")
    m.require(all(p["path"] != name for p in protected), "Receipt overlaps protection")
    for binding in protected:
        path = m.confined(target, binding["path"])
        m.read_regular(path, binding["sha256"], binding["bytes"])
        m.require(format(stat.S_IMODE(path.stat().st_mode), "04o") == binding["mode"],
                  "Protected mode changed")
    return {"schema": data["schema"], "states": states,
            "receipt": pin, "source_root": str(source),
            "destination_root": str(target),
            "protected_destination_inputs": protected}, raw, destination


def execute(m, request, request_sha, *, claw, apply=False, expected_plan=None):
    raw_request = m.read_regular(Path(request), request_sha)
    data = m.document(raw_request)
    with m.bounded(60):
        plan, raw, destination = inspect(m, data)
        plan_sha = hashlib.sha256(encoded(plan)).hexdigest()
        if not apply:
            return plan
        m.require(expected_plan == plan_sha, "Exact inspected plan required")
        with m.metadata_lease(Path(claw)):
            m.require(m.read_regular(Path(request), request_sha) == raw_request,
                      "Request changed before lease")
            current, raw, destination = inspect(m, data)
            m.require(current == plan, "State changed before mutation")
            m.exclusive_bytes(destination, raw, 0o400)
            after, _, _ = inspect(m, data, present=True)
            m.require(after == plan, "Protected state changed after copy")
            return {"status": "copied_one_original_receipt_and_read_back",
                    "plan_sha256": plan_sha, "receipt": plan["receipt"],
                    "destination": str(destination), "readiness_claimed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intake-module", type=Path, required=True)
    parser.add_argument("--intake-module-sha256", required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--request-sha256", required=True)
    parser.add_argument("--claw", type=Path, required=True)
    parser.add_argument("--expected-plan-sha256")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--plan", action="store_true")
    modes.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    m = load_intake(args.intake_module, args.intake_module_sha256)
    result = execute(m, args.request, args.request_sha256, claw=args.claw,
                     apply=args.apply, expected_plan=args.expected_plan_sha256)
    print(encoded(result).decode(), end="")


if __name__ == "__main__":
    main()

