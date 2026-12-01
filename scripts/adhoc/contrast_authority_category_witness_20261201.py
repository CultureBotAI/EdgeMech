#!/usr/bin/env python3
"""Prepare one external fresh-process guard contrast; issues220/228/267.

Inputs are source/test bytes only. Preserve beforeimages, remove one named guard
in an isolated copy, and emit a manifest. Never execute a parser or test here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    before = path.lstat()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("Expected exact regular input")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read()
        after = os.fstat(fd)
    finally:
        os.close(fd)
    def identity(value):
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns
    if identity(before) != identity(after) or identity(after) != identity(path.lstat()):
        raise ValueError("Source changed")
    return raw


def exclusive(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    if read(path) != raw:
        raise ValueError("Readback differs")
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("copy", "scope", "model"), required=True)
    args = parser.parse_args()
    root, output = args.root.absolute(), args.output.absolute()
    for path in (root, output):
        if ".." in path.parts or any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError("Exact nonsymlink paths required")
    if output.is_relative_to(root) or os.path.lexists(output):
        raise ValueError("Absent external fixture required")
    tracked = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z", "src/edgemech"], text=True).split("\0")
    members = sorted({name for name in tracked if name} | {
        "src/edgemech/authority_category_witness_composition.py", "src/edgemech/occurrence_review_v3.py"})
    tests = ["test_" + name + ".py" for name in (
        "authority_witness_composition", "authority_role_definition_candidate", "authority_role_witness_composition",
        "authority_category_witness_composition", "occurrence_review", "occurrence_review_v2", "occurrence_review_v3")]
    members += ["tests/" + name for name in tests]
    originals = {name: read(root / name) for name in members}
    target = "src/edgemech/authority_category_witness_composition.py"
    controls = "test_exact_actual_category_and_endpoint_remain_distinct or test_context_without_endpoint_is_not_eligible"
    if args.mode == "copy":
        old = ('        for payload in (authority_raw, *prefix_map_bytes):\n'
               '            closure.reject_original_source_copy(\n'
               '                payload, packet_raw=packet_raw, packet_path=packet_path,\n'
               '                packet_sha256=packet_sha256, input_bytes=original_inputs)')
        new = "        pass  # synthetic original-copy guard removal"
        negative, expected = "test_valid_parsable_original_copy_still_refuses", 2
    elif args.mode == "scope":
        old = ('        require(item["axis"] in use["axes"] and rank[item["scope"]] <= rank[use["scope"]],\n'
               '                "Category qualification broadens authored scope")\n'
               '        require(item["support"] == use["support"],\n'
               '                "Category qualification changes authored support")')
        new = "        pass  # synthetic authored-use confinement removal"
        negative, expected = "test_exact_cannot_broaden_context_use_even_with_a_new_qualification_pin", 1
    else:
        target = "src/edgemech/occurrence_review_v3.py"
        old = ('            _require(all("supports" in roles for roles in cells),\n'
               '                     "CORRECT modeling lacks exact supporting field/dimension capabilities")')
        new = "            pass  # synthetic required exact-dimension guard removal"
        negative, expected = "test_category_cannot_replace_other_object_capabilities", 4
    source = originals[target].decode()
    if source.count(old) != 1:
        raise ValueError("Expected exact guard once")
    changed = source.replace(old, new, 1).encode()
    compile(changed, target, "exec")
    output.mkdir(parents=True)
    pins = {}
    for name, raw in originals.items():
        actual = changed if name == target else raw
        exclusive(output / name, actual)
        exclusive(output / "before" / name, raw)
        pins[name] = {"before_sha256": digest(raw), "actual_sha256": digest(actual), "bytes": len(actual)}
    for name, raw in originals.items():
        if read(root / name) != raw:
            raise ValueError("Source drift")
    result = {"mode": args.mode, "files": pins, "changed": target,
              "selection": controls + " or " + negative, "expected_negative_failures": expected,
              "expected_positive_controls": 3, "executed": False, "native_admission": False,
              "producer_sha256": digest(read(Path(__file__)))}
    exclusive(output / "MANIFEST.json", (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
