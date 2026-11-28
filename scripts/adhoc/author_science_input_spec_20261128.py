#!/usr/bin/env python3
"""Expand an explicit role policy into a private compiler specification.

Purpose: issues220/228, UTC2026-11-28. Inputs: exact original manifest/routing/
index/policy pins, fresh source ID and separately published target runtime HEAD.
Output: specification JSON on stdout, captured by the maintained audit recorder.
No file writes, copying, compiler/freeze invocation, reviewers, SAVE or scoring.
This data authoring step does not approve content/navigation or target readiness;
the unchanged maintained compiler must independently validate its actual plan.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import compile_science_source_inputs_20261128 as compiler

base = compiler.base
ROOT = Path(__file__).resolve().parents[2]
HELPER = "scripts/adhoc/author_science_input_spec_20261128.py"
SOURCE_HELPERS = (compiler, *compiler.SOURCE_HELPERS)
SOURCE_BINDING = base.source_binding.SourceBinding(globals(), SOURCE_HELPERS)
POLICY = "edgemech-source-disposition-policy/v1"


def require(value, message):
    base.rounds.require(value, message)


def read_pin(root, pin):
    return json.loads(compiler.exact_pin(root, pin), object_pairs_hook=base.rounds.unique_object)


def target_inventory(root, expected_head):
    """Observe target file names using byte-identical maintained consumers.

    The author may execute from a separate owned source branch. It does not claim
    that branch is the target's executing science runtime. Native plan is a later
    invocation from the target itself, with its own source binding.
    """
    SOURCE_BINDING.check(ROOT)
    root = base.invocation.absolute(str(root))
    for _, loaded, sha in SOURCE_BINDING.sources:
        path = str(loaded.relative_to(ROOT))
        if path != HELPER:
            require(base.binding(root, path)["sha256"] == sha, "Target consumer version differs")
    require(re.fullmatch(r"[0-9a-f]{40}", expected_head) is not None, "Exact target HEAD required")
    require(base.git(root, "rev-parse", "HEAD") == expected_head, "Target HEAD changed")
    require(base.git(root, "remote", "get-url", "origin").removesuffix(".git")
            == "https://github.com/CultureBotAI/EdgeMech", "Wrong target origin")
    require(not base.git(root, "status", "--porcelain", "--untracked-files=all"), "Target must be clean")
    require(all(line.startswith("H ") for line in base.git(root, "ls-files", "-v").splitlines()),
            "Hidden target index entries")
    pins = {pin["path"]: pin["sha256"] for pin in base.worker.execution_inventory(root)}
    for path in base.rounds.RUNTIME_PATHS | base.FIXED | {"pyproject.toml", "uv.lock"}:
        pins[path] = base.binding(root, path)["sha256"]
    return pins


def decisions(manifest, policy, indexed, runtime):
    """Mechanical expansion of caller-authored policy, never inferred verdicts."""
    files, _ = compiler.historical_files(manifest)
    require(isinstance(policy, dict) and set(policy) == {"schema", "roles", "runtime_rationale"}
            and policy["schema"] == POLICY, "Invalid role policy")
    roles = policy["roles"]
    require(isinstance(roles, dict) and set(roles) == {p["role"] for p in files.values()},
            "Policy must explicitly cover exactly the original roles")
    base.rounds.text(policy["runtime_rationale"], "runtime rationale")
    for value in roles.values():
        require(isinstance(value, dict) and set(value) == {"action", "rationale"}
                and value["action"] in {"retain_input", "historical_only"}, "Invalid policy action")
        base.rounds.text(value["rationale"], "policy rationale")
    rows = []
    for path, pin in files.items():
        if path in runtime:
            require(not pin.get("evidence_ids"), "Runtime member cannot replace evidence IDs")
            action, rationale = "bind_current_runtime", policy["runtime_rationale"]
        else:
            action, rationale = (roles[pin["role"]][key] for key in ("action", "rationale"))
        if action == "retain_input":
            require(pin["role"] not in compiler.FORBIDDEN_RETAIN, "Historical execution/view role retained")
            require(indexed.get(path) == pin["sha256"], "Retained member is not exact indexed input")
        require(not (pin.get("evidence_ids") or pin["role"] in {"authority", "evidence", "source_witness"})
                or action == "retain_input", "Required evidence cannot become historical-only")
        rows.append({"path": path, "sha256": pin["sha256"], "action": action, "rationale": rationale})
    return rows


def author(root, source_id, expected_head, pins):
    root = base.invocation.absolute(str(root))
    require(isinstance(source_id, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{7,95}", source_id),
            "Invalid fresh source ID")
    require(set(pins) == {"historical_manifest", "routing", "staging_index", "policy"}, "Exact metadata required")
    original = {key: compiler.exact_pin(root, pin) for key, pin in pins.items()}
    manifest = read_pin(root, pins["historical_manifest"])
    require(source_id != manifest["round_id"], "Source ID must differ from historical round")
    policy = read_pin(root, pins["policy"])
    indexed = compiler.staging_index(original["staging_index"])
    runtime = target_inventory(root, expected_head)
    rows = decisions(manifest, policy, indexed, runtime)
    for row in rows:
        if row["action"] == "retain_input":
            compiler.exact_pin(root, {"path": row["path"], "sha256": row["sha256"]})
    require(target_inventory(root, expected_head) == runtime, "Target inventory changed while authoring")
    for key, pin in pins.items():
        require(compiler.exact_pin(root, pin) == original[key], "Metadata changed while authoring")
    return {"schema": compiler.SCHEMA, "source_id": source_id,
            "output": f".temp/{source_id}/source-inputs", "expected_runtime_head": expected_head,
            **{key: value for key, value in pins.items() if key != "policy"}, "decisions": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--expected-head", required=True)
    for key in ("historical-manifest", "routing", "staging-index", "policy"):
        parser.add_argument("--" + key, required=True)
        parser.add_argument("--" + key + "-sha256", required=True)
    args = parser.parse_args()
    pins = {key: {"path": getattr(args, key), "sha256": getattr(args, key + "_sha256")}
            for key in ("historical_manifest", "routing", "staging_index", "policy")}
    print(json.dumps(author(args.root, args.source_id, args.expected_head, pins),
                     indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
