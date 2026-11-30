#!/usr/bin/env python3
"""Inspect the original invocation's import-time distribution binding.

Purpose: #220/#228, 2026-11-30; diagnose a retained runtime refusal read-only.
Inputs: an exact clone, head, original receipt and three expected source hashes.
Output: private JSON with actual paths, distribution metadata digests and runtime
comparisons. Never prepares an invocation, launches a worker, saves, installs,
edits inputs or changes persistent environment/model/policy settings.
The final in-process path normalization is a diagnostic counterfactual only,
never an execution adapter or permission to bypass the maintained validator.
Trusted cooperating workspace; public provenance must omit private output paths.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import stat
import subprocess
import sys
from pathlib import Path


def require(value, message):
    if not value:
        raise ValueError(message)


def pinned(path, expected):
    import hashlib

    require(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode),
            "Input must be a regular nonsymlink file")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, "Input hash changed")
    return raw


def observation(worker, root, receipt):
    inventory = []
    for dist in importlib.metadata.distributions():
        inventory.append({
            "name": dist.metadata.get("Name", "").lower(),
            "version": dist.version,
            "metadata_path": str(dist._path),
            "metadata": {
                name: worker.hashlib.sha256(
                    (dist.read_text(name) or "").encode()).hexdigest()
                for name in ("RECORD", "direct_url.json")
            },
        })
    inventory.sort(key=lambda row: json.dumps(row, sort_keys=True))
    runtime = {
        "git_head": subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip(),
        "helper_sha256": worker.digest(worker.HELPER),
        "codex_path": receipt["codex_path"],
        "codex_sha256": worker.digest(receipt["codex_path"]),
        **worker.runtime_bindings(root, worker.child_environment(root)),
        **worker.repository_bindings(root),
    }
    return {
        "sys_path": list(sys.path), "runtime": runtime,
        "receipt_differences": {
            key: {"receipt": receipt[key], "observed": runtime[key]}
            for key in worker.RUNTIME_KEYS if receipt[key] != runtime[key]
        },
        "distribution_count": len(inventory), "distributions": inventory,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--receipt-sha256", required=True)
    parser.add_argument("--launcher-sha256", required=True)
    parser.add_argument("--invocation-sha256", required=True)
    parser.add_argument("--round-sha256", required=True)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    require(root == args.root and Path(sys.prefix).resolve() == root / ".venv",
            "Require exact clone and its own interpreter")
    require(args.receipt.is_relative_to(root), "Receipt must belong to clone")
    receipt = json.loads(pinned(args.receipt, args.receipt_sha256))
    require(receipt["git_head"] == args.head, "Receipt head differs")
    names = {
        "run_m5_review_worker_20261116": args.launcher_sha256,
        "scientific_invocation_20261117": args.invocation_sha256,
        "calibration_round_20261116": args.round_sha256,
    }
    inputs = {root / "scripts/adhoc" / (name + ".py"): sha
              for name, sha in names.items()}
    for path, sha in inputs.items():
        pinned(path, sha)
    require(all(name not in sys.modules for name in names), "Fresh process required")
    # Emulate the original script directory without importing another checkout.
    sys.path[0] = str(root / "scripts/adhoc")
    worker = importlib.import_module("run_m5_review_worker_20261116")
    require(Path(worker.__file__).resolve() == root / "scripts/adhoc" /
            "run_m5_review_worker_20261116.py", "Wrong launcher import")
    before = observation(worker, root, receipt)
    require(before["runtime"]["git_head"] == args.head, "Live head changed")
    invocation = importlib.import_module("scientific_invocation_20261117")
    require(Path(invocation.__file__).resolve() == root / "scripts/adhoc" /
            "scientific_invocation_20261117.py", "Wrong invocation import")
    after = observation(worker, root, receipt)
    source = str(root / "src")
    seen = False
    normalized_path = []
    for value in sys.path:
        if value == source:
            if seen:
                continue
            seen = True
        normalized_path.append(value)
    sys.path[:] = normalized_path
    counterfactual = observation(worker, root, receipt)
    for path, sha in inputs.items():
        pinned(path, sha)
    pinned(args.receipt, args.receipt_sha256)
    require(counterfactual["runtime"]["git_head"] == args.head, "Live head changed")
    print(json.dumps({
        "schema": "edgemech-import-runtime-diagnostic/v1",
        "scope": "read_only_diagnostic_not_readiness_or_execution_adapter",
        "before_import": before, "after_invocation_import": after,
        "counterfactual_unique_source_path": counterfactual,
        "source_occurrences": {
            "before": before["sys_path"].count(source),
            "after": after["sys_path"].count(source),
            "counterfactual": counterfactual["sys_path"].count(source),
        },
        "invocation_prepared": False, "worker_launched": False,
        "canonical_save": False, "scientific_authorization": False,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
