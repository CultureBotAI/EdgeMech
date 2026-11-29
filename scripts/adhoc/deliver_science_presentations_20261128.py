#!/usr/bin/env python3
"""Deliver native presentation inputs without assembling a scientific package.

Purpose: issues220/228, UTC2026-11-28. Inputs: exact local source manifest,
already reviewed view bytes/modes, an exact specification and committed runtime.
Outputs: one exclusive private attempt with byte-identical views, reconstructed
receipt/directory, contract-only preview, validation and completion/failure.
Context successor2026-11-29 adds a read-only render action for separately reviewed
context profiles. Its exact input/runtime specification produces stdout only;
the maintained audit may retain those bytes. No source editing, reviewer,
provider, SAVE or scoring occurs. A rendered view is not a delivered contract.
A source-input freeze and content/visibility review remain separate authorities.
Prospective preflight successor2026-11-29 checks existing implementation metadata
before reservation. Historical pins remain immutable; a mismatch requires a
separately reviewed source-input successor, never an in-place hash replacement.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from pathlib import Path

import assemble_scientific_package_20261128 as base

p = base.rounds.presentations
ROOT = Path(__file__).resolve().parents[2]
HELPER = "scripts/adhoc/deliver_science_presentations_20261128.py"
SCHEMA = "edgemech-presentation-delivery/v1"
CONTEXT_SCHEMA = "edgemech-context-render/v1"
SOURCE_HELPERS = (base, *base.SOURCE_HELPERS)
SOURCE_BINDING = base.source_binding.SourceBinding(globals(), SOURCE_HELPERS)


def require(value, message):
    p.require(value, "delivery: " + message)


def encoded(value):
    """Serialize native metadata while preserving parsed JSON number tokens."""
    def emit(item):
        if isinstance(item, p.projection.Number):
            parsed = p.parsed(item.token.encode("ascii"))
            require(isinstance(parsed, p.projection.Number) and p.same(parsed, item),
                    "invalid numeric token")
            return item.token
        if isinstance(item, dict):
            require(all(type(key) is str for key in item), "nonstring metadata key")
            return "{" + ",".join(json.dumps(key) + ":" + emit(item[key])
                                  for key in sorted(item)) + "}"
        if isinstance(item, list):
            return "[" + ",".join(emit(part) for part in item) + "]"
        require(item is None or type(item) in {str, bool, int}, "unsupported metadata value")
        return json.dumps(item, ensure_ascii=True, allow_nan=False)
    payload = (emit(value) + "\n").encode("utf-8")
    require(len(payload) <= p.MAX_BYTES and p.same(p.parsed(payload), value),
            "metadata serialization changed content or exceeded bound")
    return payload


def owned(root, path=None):
    target = root if path is None else root / p.relative(path)
    require(target.stat(follow_symlinks=False).st_uid == os.getuid(), "input owner differs")
    parent = target if target.is_dir() else target.parent
    while True:
        require(not parent.is_symlink() and parent.is_dir()
                and parent.stat().st_uid == os.getuid(), "parent owner/type differs")
        if parent == root:
            break
        require(parent.is_relative_to(root), "parent escapes root")
        parent = parent.parent


def read_pin(root, pin):
    raw = p.pinned(root, pin)
    owned(root, pin["path"])
    return raw


def render_context(root, spec_path, expected_sha):
    """Bounded read-only view generation; do not reserve or publish any output."""
    root = SOURCE_BINDING.check(base.invocation.absolute(str(root)))
    owned(root)
    spec_pin = {"path": spec_path, "sha256": expected_sha}
    initial_spec = read_pin(root, spec_pin)
    spec = p.parsed(initial_spec)
    p.exact(spec, {"schema", "expected_runtime_head", "source_root", "source", "mode"},
            "invalid context-render specification")
    require(spec["schema"] == CONTEXT_SCHEMA, "unsupported context-render specification")
    expected_head, mode = spec["expected_runtime_head"], spec["mode"]
    require(isinstance(expected_head, str) and re.fullmatch(r"[0-9a-f]{40}", expected_head),
            "exact context runtime head required")
    require(isinstance(mode, str) and mode in {
        p.projection.API20E_CONTEXT, p.projection.FAPROTAX_CONTEXT, p.projection.PRODUCER_STATEMENT},
            "unsupported context-render mode")
    runtime = base.runtime(root)
    SOURCE_BINDING.check(root, runtime["execution_files"])
    require(runtime["git_head"] == expected_head, "context runtime head changed")
    source_root = base.invocation.absolute(spec["source_root"])
    owned(source_root)
    original = read_pin(source_root, spec["source"])
    if mode == p.projection.API20E_CONTEXT:
        projected, _, _ = p.projection.api20e_context(p.parsed(original))
    elif mode == p.projection.FAPROTAX_CONTEXT:
        projected, _, _ = p.projection.faprotax_context(original)
    else:
        projected, _, _ = p.projection.producer_statement(original)
    result = encoded(projected)
    p.projection.describe(original, result, mode)
    require(read_pin(root, spec_pin) == initial_spec, "context specification changed")
    require(read_pin(source_root, spec["source"]) == original, "context source changed")
    SOURCE_BINDING.check(root, runtime["execution_files"])
    require(base.runtime(root) == runtime, "context runtime changed")
    return result


def state(root, spec_path, expected_sha):
    root = SOURCE_BINDING.check(base.invocation.absolute(str(root)))
    owned(root)
    spec_pin = {"path": spec_path, "sha256": expected_sha}
    spec = p.parsed(read_pin(root, spec_pin))
    p.exact(spec, {"schema", "delivery_id", "output", "expected_runtime_head",
                   "source_manifest", "projections"}, "invalid delivery specification")
    require(spec["schema"] == SCHEMA, "unsupported specification")
    identifier = spec["delivery_id"]
    require(isinstance(identifier, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{7,95}", identifier),
            "invalid fresh delivery ID")
    output = p.relative(spec["output"])
    require(output == f".temp/{identifier}/presentation-inputs", "private output namespace required")
    expected_head = spec["expected_runtime_head"]
    require(isinstance(expected_head, str) and re.fullmatch(r"[0-9a-f]{40}", expected_head),
            "exact runtime head required")
    runtime = base.runtime(root)
    SOURCE_BINDING.check(root, runtime["execution_files"])
    require(runtime["git_head"] == expected_head, "runtime head changed")
    source = p.parsed(read_pin(root, spec["source_manifest"]))
    files, evidence = p.indexed(source)
    p.legacy(source)
    p.cases(source, evidence)
    require(identifier != source.get("round_id"), "delivery ID equals source ID")
    projections = spec["projections"]
    require(isinstance(projections, list) and 0 < len(projections) <= p.MAX_ENTRIES,
            "bounded projections required")
    # Native reconstruction validates exact modes/content, aliases and identities
    # before any directory reservation. Views still point at their retained inputs.
    for entry in projections:
        p.exact(entry, {"source_path", "view", "mode"}, "invalid delivery projection")
        path = p.relative(entry["source_path"])
        require(path in files, "unknown original source")
        read_pin(root, {key: files[path][key] for key in ("path", "sha256")})
        read_pin(root, entry["view"])
    receipt, directory = p.compose(root, spec["source_manifest"], projections)
    # Match preview's original-row normalization and contract check before any
    # output reservation. Historical adapters can share current runtime paths.
    metadata = {path: {**item, "visibility": "coordinator_only"}
                for path, item in files.items()}
    for pin in receipt["implementations"]:
        if pin["path"] in metadata:
            p.metadata_member(metadata, pin, "proof_adapter", "coordinator_only")
    occupied = set(files) | {spec_path, spec["source_manifest"]["path"]}
    occupied |= {entry["view"]["path"] for entry in projections}
    occupied |= {pin["path"] for pin in runtime["execution_files"]}
    target = Path(output)
    require(all(not target.is_relative_to(Path(path))
                and not Path(path).is_relative_to(target) for path in occupied),
            "output overlaps an original/input/runtime path")
    return {"schema": SCHEMA, "specification": spec_pin, "spec": spec,
            "runtime": runtime, "source": source, "retained_receipt": receipt,
            "retained_directory": directory, "output": output,
            "scientific_authorization": False, "production_coverage": 0,
            "live_saves": 0, "scoring_runs": 0}


def plan(root, spec_path, expected_sha):
    planned = state(root, spec_path, expected_sha)
    target = base.rounds.safe(root, planned["output"], exists=False)
    require(not target.exists() and not target.is_symlink(),
            "attempt exists; preserve and inspect, never retry")
    # Check existing ancestors before base.reserve creates the private suffix.
    parent = target.parent
    while not parent.exists():
        require(not parent.is_symlink(), "dangling output parent")
        parent = parent.parent
    owned(root, str(parent.relative_to(root))) if parent != root else owned(root)
    ignored = base.subprocess.run(["git", "-C", str(root), "check-ignore", "--quiet",
                                   "--no-index", planned["output"]], check=False)
    require(ignored.returncode == 0, "output must be gitignored")
    return planned


def recheck(root, planned):
    pin = planned["specification"]
    require(p.same(state(root, pin["path"], pin["sha256"]), planned),
            "input/runtime/owner state changed")


def persist(root, output, name, value=None, *, raw=None):
    return base.persist(root, output, name, payload=encoded(value) if raw is None else raw)


def preview(source, source_pin, receipt_pin, directory_pin, receipt):
    # This deliberately lacks calibration round/cohort headers. It exercises only
    # the native presentation contract, not an initial package or launch plan.
    files = {item["path"]: {**copy.deepcopy(item), "visibility": "coordinator_only"}
             for item in source["files"]}
    def add(pin, role, visibility):
        if pin["path"] in files:
            p.metadata_member(files, pin, role, visibility)
        else:
            files[pin["path"]] = {**pin, "role": role, "visibility": visibility}
    add(source_pin, "source_manifest_provenance", "coordinator_only")
    add(receipt_pin, "evidence_presentation_receipt", "coordinator_only")
    add(directory_pin, "evidence_presentation_directory", "reviewer")
    for entry in receipt["entries"]:
        add(entry["view"], "evidence_view", "reviewer")
    for pin in receipt["implementations"]:
        add(pin, "proof_adapter", "coordinator_only")
    return {"schema": p.MANIFEST_SCHEMA, "files": list(files.values()),
            "cases": copy.deepcopy(source["cases"]),
            "presentations": {"source_manifest": source_pin, "receipt": receipt_pin,
                              "directory": directory_pin},
            "scope": "presentation_contract_only_not_a_calibration_package"}


def deliver(root, spec_path, expected_sha, *, write=False):
    root = SOURCE_BINDING.check(base.invocation.absolute(str(root)))
    planned = plan(root, spec_path, expected_sha)
    if not write:
        return planned
    recheck(root, planned)
    output, spec = planned["output"], planned["spec"]
    base.reserve(root, output)  # Exclusive per-attempt writer; no replacement.
    try:
        plan_pin = persist(root, output, "delivery-plan.json", planned)
        recheck(root, planned)
        specs, view_pins = [], []
        for index, entry in enumerate(spec["projections"], start=1):
            raw = read_pin(root, entry["view"])
            view = persist(root, output, f"views/{index:03d}.json", raw=raw)
            require(view["sha256"] == entry["view"]["sha256"], "view copy changed")
            specs.append({**entry, "view": view})
            view_pins.append(view)
        recheck(root, planned)
        receipt, directory = p.compose(root, spec["source_manifest"], specs)
        receipt_pin = persist(root, output, "presentation-receipt.json", receipt)
        directory_pin = persist(root, output, "presentation-directory.json", directory)
        candidate = preview(planned["source"], spec["source_manifest"],
                            receipt_pin, directory_pin, receipt)
        candidate_pin = persist(root, output, "contract-preview.json", candidate)
        validation = p.validate(root, read_pin(root, candidate_pin))
        validation_pin = persist(root, output, "native-validation.json", validation)
        recheck(root, planned)
        for pin in (plan_pin, *view_pins, receipt_pin, directory_pin,
                    candidate_pin, validation_pin):
            read_pin(root, pin)
        require(p.same(p.validate(root, read_pin(root, candidate_pin)), validation),
                "persisted native validation changed")
        recheck(root, planned)
        result = {"schema": SCHEMA, "status": "PRESENTATIONS_DELIVERED_NOT_PACKAGE_OR_SCIENCE_READY",
                  "finished_at_utc": base.utc(), "specification": planned["specification"],
                  "source_manifest": spec["source_manifest"], "runtime": planned["runtime"],
                  "plan": plan_pin, "views": view_pins, "receipt": receipt_pin,
                  "directory": directory_pin, "contract_preview": candidate_pin,
                  "validation": validation_pin, "scientific_authorization": False,
                  "production_coverage": 0, "live_saves": 0, "scoring_runs": 0,
                  "scope": "exact_presentation_delivery_only_no_content_admission_or_complete_navigation"}
        persist(root, output, "completion.json", result)
        recheck(root, planned)
        return result
    except BaseException as error:
        try:
            persist(root, output, "failure.json",
                    {"failed_at_utc": base.utc(), "error_type": type(error).__name__,
                     "partial_attempt_preserved": True})
        except (OSError, ValueError) as receipt_error:
            error.add_note("Failure receipt unavailable: " + type(receipt_error).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--specification", required=True)
    parser.add_argument("--specification-sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--render-context", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    if args.render_context:
        sys.stdout.buffer.write(render_context(args.root, args.specification, args.specification_sha256))
        return
    result = deliver(args.root, args.specification, args.specification_sha256, write=args.write)
    print(encoded(result).decode("utf-8"), end="")


if __name__ == "__main__":
    main()

