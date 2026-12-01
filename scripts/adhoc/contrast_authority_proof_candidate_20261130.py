"""Preserve and run one offline source-instance guard-removal contrast.

Purpose/date: issues220/228/267, 2026-11-30. Inputs: exact source/test hashes and
an absent private output directory. Outputs: exact isolated mutant bytes and
pytest streams through the maintained audit. No actual sources/native operations.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--tests", type=Path, required=True)
    parser.add_argument("--tests-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    original = args.source.read_bytes()
    tests = args.tests.read_bytes()
    if digest(original) != args.source_sha256 or digest(tests) != args.tests_sha256:
        raise ValueError("Source/test bytes differ from supplied pins")
    target = (b'    _require(source["sha256"] not in {item["sha256"] for item in packet_binding["source_instances"]},\n'
              b'             "Copied source-instance bytes are not independent authority")\n')
    if original.count(target) != 1:
        raise ValueError("Expected exactly one source-instance exclusion guard")
    mutated = original.replace(target, b"    # Isolated negative control: source-instance exclusion omitted.\n")
    args.output.mkdir(mode=0o700)
    mutant = args.output / "authority_proof_candidate_guard_removed.py"
    with mutant.open("xb") as handle:
        handle.write(mutated)
        handle.flush()
        os.fsync(handle.fileno())
    if mutant.read_bytes() != mutated:
        raise ValueError("Mutant readback mismatch")
    import edgemech
    if Path(edgemech.__file__).resolve().parent != args.source.resolve().parent:
        raise ValueError("Imported package differs from candidate source root")
    replayer = args.source.parent / "authority_fact_candidate.py"
    if digest(replayer.read_bytes()) != "8304d96fa0fbe68a53e5f4d1ae33bd1f4829c99f52b0bb086770d5674e97bbe6":
        raise ValueError("Copied fact replayer drifted")
    name = "edgemech.authority_proof_candidate"
    spec = importlib.util.spec_from_file_location(name, mutant)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load isolated mutant")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    edgemech.authority_proof_candidate = module
    print(json.dumps({
        "scope": "OFFLINE_SYNTHETIC_GUARD_CONTRAST",
        "mutation": "omit source-instance hash exclusion only",
        "source_sha256": digest(original), "tests_sha256": digest(tests),
        "mutant_sha256": digest(mutated),
    }), flush=True)
    result = pytest.main([
        "-q", str(args.tests),
        "-k", "original_source_copy_cannot_become_authority_under_new_wrapper or role_bound_candidate_preserves_scope_and_never_admits_proof",
        "--basetemp", str(args.output / "pytest"),
        "-o", "cache_dir=" + str(args.output / "cache"),
    ])
    if args.source.read_bytes() != original or args.tests.read_bytes() != tests:
        raise ValueError("Working source/tests changed during isolated contrast")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
