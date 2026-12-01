#!/usr/bin/env python3
"""Preserve one fresh-process scope/axis guard contrast; issues220/228/267.

Date:2026-12-01. Inputs: exact composition module/tests and a new private output
under the owned repository scripts/adhoc/.temp. Outputs: beforeimages, one guard
mutant, derived tests and hash manifest. Never runs tests or reads science inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    before = path.lstat()
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(descriptor)
        if (not stat.S_ISREG(opened.st_mode)
                or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino)):
            raise ValueError("Expected exact regular source")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            raw = handle.read(2 * 1024 * 1024 + 1)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("Source changed while reading")
    current = path.lstat()
    if ((current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
            != (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            or not 0 < len(raw) <= 2 * 1024 * 1024):
        raise ValueError("Source identity/size differs")
    return raw


def exclusive(path, raw):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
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
        raise ValueError("Require exact existing owned root")
    if any(path.is_symlink() for path in (root, *root.parents, output, *output.parents)):
        raise ValueError("Symlink contrast paths are unsupported")
    if not output.is_relative_to(root / "scripts/adhoc/.temp"):
        raise ValueError("Private contrast must remain under owned scripts/adhoc/.temp")
    module = root / "src/edgemech/authority_witness_composition.py"
    tests = root / "tests/test_authority_witness_composition.py"
    source, test_source = read(module), read(tests)
    guard = '    _check_coverage_boundaries(prepared["candidate_replay"], checked)'
    if source.decode().count(guard) != 1:
        raise ValueError("Expected exactly one composition coverage guard")
    mutant = source.decode().replace(guard, "    # MUTANT: proof scope/axis confinement omitted")
    old_import = "from edgemech import authority_witness_composition as comp"
    if test_source.decode().count(old_import) != 1:
        raise ValueError("Expected exactly one composition import")
    replacement = (
        "import importlib.util\n"
        "_spec = importlib.util.spec_from_file_location("
        "'edgemech.authority_witness_composition_mutant', "
        "Path(__file__).with_name('mutant.py'))\n"
        "comp = importlib.util.module_from_spec(_spec)\n"
        "sys.modules[_spec.name] = comp\n"
        "_spec.loader.exec_module(comp)"
    )
    output.mkdir(parents=True)
    artifacts = {"source.before.py": source, "tests.before.py": test_source,
                 "mutant.py": mutant.encode(),
                 "test_mutant.py": test_source.decode().replace(old_import, replacement).encode()}
    pins = {}
    for name, raw in artifacts.items():
        exclusive(output / name, raw)
        pins[name] = {"bytes": len(raw), "sha256": digest(raw)}
    if read(module) != source or read(tests) != test_source:
        raise ValueError("Original source changed during contrast preparation")
    manifest = {
        "purpose": "Offline fresh-process guard contrast; no scientific proof or live mutation",
        "date": "2026-12-01", "files": pins,
        "expected": "3 confinement refusals fail;6 unchanged positive role/context controls pass",
        "pytest_selection": ("exact_qualification_cannot_broaden_partial_candidate or "
                             "qualification_cannot_add_undeclared_axis or "
                             "valid_fact_roles or valid_context_controls"),
        "original_source_unchanged": True, "producer_sha256": digest(read(Path(__file__))),
    }
    exclusive(output / "manifest.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    descriptor = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
