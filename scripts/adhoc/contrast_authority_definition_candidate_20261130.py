"""Preserve/run one offline195 required-context guard-removal contrast.

Purpose/date: issues220/228/267, 2026-11-30. Inputs: pinned candidate source/tests
and an absent private output path. Outputs: preserved mutant and synthetic pytest
streams through the maintained audit. No real-source replay or native operation.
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
    original, tests = args.source.read_bytes(), args.tests.read_bytes()
    if digest(original) != args.source_sha256 or digest(tests) != args.tests_sha256:
        raise ValueError("Candidate source/test pin mismatch")
    guard = (b'    require(binding._json_equal(replay, registration["expected_replay"]),\n'
             b'            "Definition field or independently derived required context differs")\n')
    if original.count(guard) != 1:
        raise ValueError("Expected exactly one195 complete-replay equality guard")
    mutated = original.replace(guard, b"    # Isolated negative control: required context comparison omitted.\n")
    args.output.mkdir(mode=0o700)
    mutant = args.output / "authority_definition_candidate_guard_removed.py"
    with mutant.open("xb") as handle:
        handle.write(mutated)
        handle.flush()
        os.fsync(handle.fileno())
    if mutant.read_bytes() != mutated:
        raise ValueError("Mutant readback mismatch")
    import edgemech
    if Path(edgemech.__file__).resolve().parent != args.source.resolve().parent:
        raise ValueError("Imported package differs from candidate root")
    for name, expected in {
        "authority_fact_candidate.py": "8304d96fa0fbe68a53e5f4d1ae33bd1f4829c99f52b0bb086770d5674e97bbe6",
        "authority_proof_candidate.py": "1ccfb310812b0c30682c7e6832f8fbcf4bc46cc94b375c2263b25208e8199f85",
    }.items():
        if digest((args.source.parent / name).read_bytes()) != expected:
            raise ValueError("Frozen predecessor drifted")
    name = "edgemech.authority_definition_candidate"
    spec = importlib.util.spec_from_file_location(name, mutant)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load isolated mutant")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    edgemech.authority_definition_candidate = module
    print(json.dumps({"scope": "OFFLINE_SYNTHETIC_CONTEXT_CONTRAST",
                      "mutation": "omit computed-field/required-context equality only",
                      "source_sha256": digest(original), "tests_sha256": digest(tests),
                      "mutant_sha256": digest(mutated)}), flush=True)
    result = pytest.main([
        "-q", str(args.tests), "-k",
        "required_context_omission_is_refused or modifier_omission_is_not_an_equivalent_definition or valid_role_bound_definition_keeps_all_admission_limits",
        "--basetemp", str(args.output / "pytest"), "-o", "cache_dir=" + str(args.output / "cache"),
    ])
    if args.source.read_bytes() != original or args.tests.read_bytes() != tests:
        raise ValueError("Working source/tests changed during isolated contrast")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
