#!/usr/bin/env python3
"""Prepare one offline v2 modeling-capability guard contrast; issues220/228/267.

Date:2026-12-01. Inputs: exact module/tests in owned root, absent private output.
Outputs: binary beforeimages, one guard mutant, derived tests and hash manifest.
No source acquisition, test execution, original edit or canonical/native action.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path


def read(path):
    before = path.lstat()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("Expected exact regular source")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            raw = handle.read(2 * 1024 * 1024 + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    current = path.lstat()
    keys = [(value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns) for value in (before, after, current)]
    if not keys[0] == keys[1] == keys[2] or not 0 < len(raw) <= 2 * 1024 * 1024:
        raise ValueError("Source changed or exceeds limit")
    return raw


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def exclusive(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    if read(path) != raw:
        raise ValueError("Contrast readback differs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root, output = args.root.absolute(), args.output.absolute()
    if ".." in root.parts or ".." in output.parts or not root.is_dir():
        raise ValueError("Expected exact owned root")
    if any(path.is_symlink() for path in (root, *root.parents, output, *output.parents)):
        raise ValueError("Symlink contrast path refused")
    if not output.is_relative_to(root / "scripts/adhoc/.temp"):
        raise ValueError("Private contrast output must stay under owned scripts/adhoc/.temp")
    module = root / "src/edgemech/occurrence_review_v2.py"
    tests = root / "tests/test_occurrence_review_v2.py"
    raw, test_raw = read(module), read(tests)
    guard = "            _model(assessment, dims, axis, category, proofs, witnesses)"
    if raw.decode().count(guard) != 1:
        raise ValueError("Expected exactly one native modeling boundary")
    mutant = raw.decode().replace(guard, "            pass  # MUTANT: field/dimension capability boundary omitted")
    import_line = "from edgemech import occurrence_review_v2 as module"
    if test_raw.decode().count(import_line) != 1:
        raise ValueError("Expected exact module import")
    replacement = (
        "import importlib.util\nimport sys\nfrom pathlib import Path\n"
        "_spec = importlib.util.spec_from_file_location('edgemech.occurrence_review_v2_mutant', "
        "Path(__file__).with_name('mutant.py'))\n"
        "module = importlib.util.module_from_spec(_spec)\n"
        "sys.modules[_spec.name] = module\n_spec.loader.exec_module(module)"
    )
    output.mkdir(parents=True)
    artifacts = {"module.before.py": raw, "tests.before.py": test_raw, "mutant.py": mutant.encode(),
                 "test_mutant.py": test_raw.decode().replace(import_line, replacement).encode()}
    pins = {}
    for name, value in artifacts.items():
        exclusive(output / name, value)
        pins[name] = {"bytes": len(value), "sha256": sha(value)}
    if read(module) != raw or read(tests) != test_raw:
        raise ValueError("Original source changed during contrast preparation")
    manifest = {"date": "2026-12-01", "scope": "Offline synthetic capability contrast only", "files": pins,
                "expected": "Four refusal tests fail DID NOT RAISE;two actual valid controls pass",
                "selection": "predicate_and_relation_capabilities_are_not_collapsed or dimension_cannot_hide_an_applicable_context_witness or opposing_exact_same_dimension_requires_unresolved or resolved_modeling_uses_each_original_field_and_dimension or mixed_actual_replay_counts_and_all_flags_are_honest",
                "producer_sha256": sha(read(Path(__file__))), "originals_unchanged": True}
    exclusive(output / "manifest.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    fd = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
