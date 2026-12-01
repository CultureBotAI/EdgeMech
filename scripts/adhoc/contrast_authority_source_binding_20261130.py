"""One isolated original-source closure guard contrast, issues220/228/267.

2026-11-30. Pinned source/tests -> absent private mutant/pytest outputs.
Synthetic only. No retained input, source acquisition, native admission or SAVE.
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
        raise ValueError("Source/test bytes differ")
    guard = b'{item["sha256"] for item in binding["source_instances"]}'
    if original.count(guard) != 1:
        raise ValueError("Expected exactly one full-source exclusion guard")
    mutated = original.replace(guard, b'{item["sha256"] for item in binding["source_instances"] '
                               b'if item["role"] != "embedded_source_text"}')
    args.output.mkdir(mode=0o700)
    mutant = args.output / "source_binding_without_embedded_exclusion.py"
    with mutant.open("xb") as handle:
        handle.write(mutated)
        handle.flush()
        os.fsync(handle.fileno())
    if mutant.read_bytes() != mutated:
        raise ValueError("Mutant readback mismatch")
    import edgemech
    if Path(edgemech.__file__).resolve().parent != args.source.resolve().parent:
        raise ValueError("Imported package differs")
    name = "edgemech.authority_source_binding"
    spec = importlib.util.spec_from_file_location(name, mutant)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load isolated mutant")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    edgemech.authority_source_binding = module
    print(json.dumps({"scope": "OFFLINE_SYNTHETIC_SOURCE_CLOSURE_CONTRAST",
                      "source_sha256": digest(original), "tests_sha256": digest(tests),
                      "mutant_sha256": digest(mutated),
                      "mutation": "omit embedded bodies from copy-exclusion set only"}), flush=True)
    result = pytest.main([
        "-q", str(args.tests), "-k",
        "original_source_copy_is_rejected or changed_outer_wrapper_still_excludes_embedded_body "
        "or different_bytes_do_not_prove_independent_origin",
        "--basetemp", str(args.output / "pytest"), "-o", "cache_dir=" + str(args.output / "cache"),
    ])
    if args.source.read_bytes() != original or args.tests.read_bytes() != tests:
        raise ValueError("Source/test changed during isolated contrast")
    return result


if __name__ == "__main__":
    raise SystemExit(main())

