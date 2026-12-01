#!/usr/bin/env python3
"""Prepare fresh-process Biolink identity contrasts; issues220/228/267.

Inputs: owned source/tests, exact preserved predecessor files, absent private leaf.
Outputs: source/test beforeimages and isolated synthetic mutant test package.
No real source, API qualification, acquisition, canonical write or source edit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    before = path.lstat()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("Expected regular retained input")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read()
        after = os.fstat(fd)
    finally:
        os.close(fd)
    def identity(value):
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns
    if identity(before) != identity(after) or identity(after) != identity(path.lstat()):
        raise ValueError("Input changed")
    return raw


def exclusive(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    if read(path) != raw:
        raise ValueError("Output differs")
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--predecessor", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("old", "namespace", "precedence", "unique", "selector", "name", "slot-order"), required=True)
    args = parser.parse_args()
    root, output = args.root.absolute(), args.output.absolute()
    for path in (root, output, args.predecessor.absolute()):
        if ".." in path.parts or any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError("Exact nonsymlink paths required")
    if not output.is_relative_to(root / "scripts/adhoc/.temp") or os.path.lexists(output):
        raise ValueError("Expected absent private contrast output")
    modules = ("authority_fact_candidate.py", "authority_proof_candidate.py",
               "authority_definition_candidate.py")
    old_pins = {
        modules[0]: "8304d96fa0fbe68a53e5f4d1ae33bd1f4829c99f52b0bb086770d5674e97bbe6",
        modules[1]: "1ccfb310812b0c30682c7e6832f8fbcf4bc46cc94b375c2263b25208e8199f85",
        modules[2]: "37cc83fad8648f9782f9861a99ef7e216b97fdc559ca7bfd638942e9975de837",
    }
    sources = {name: read(root / "src/edgemech" / name) for name in modules}
    old = {name: read(args.predecessor / "src/edgemech" / name) for name in modules}
    if any(sha(old[name]) != pin for name, pin in old_pins.items()):
        raise ValueError("Exact predecessor differs")
    tests = {name: read(root / "tests" / name) for name in
             ("test_authority_fact_candidate.py", "test_authority_definition_candidate.py")}
    controls = ("canonical_class_identity_preserves_original_pascalcase or "
                "canonical_slot_identity_valid_control or "
                "canonical_class_definition_uses_original_identity_and_full_parent_context")
    guards = {
        "namespace": (modules[0],
                      '    require(prefixes["biolink"] == "https://w3id.org/biolink/vocab/",\n'
                      '            "Original Biolink namespace must not be rebound")',
                      "original_biolink_prefix_cannot_be_rebound", "4 failures;3 valid controls"),
        "precedence": (modules[0], "            if explicit in record:",
                       "explicit_uri_suppresses_generated_fallback", "4 failures;3 valid controls"),
        "unique": (modules[0], '    return _one(candidates, "Biolink entity")',
                   "normalized_class_identity_collision_refuses or normalized_slot_identity_collision_refuses or canonical_uri_alias_collision_refuses",
                   "11 failures;3 valid controls"),
        "selector": (modules[2],
                     '    require((collection, key) == (resolved_collection, resolved_key),\n'
                     '            "Biolink selector must retain exact uniquely resolved entity")',
                     "definition_selector_must_equal_resolved_pair_even_when_description_identical",
                     "2 failures;3 valid controls"),
        "name": (modules[0], '            require("name" not in record or record["name"] == key,\n'
                 '                    "Explicit entity name differs from mapping key")',
                 "explicit_name_disagreement_refuses", "6 failures;3 valid controls"),
    }
    chosen = dict(sources)
    if args.mode == "old":
        chosen = dict(old)
        selection = controls
        expected = "2 new-class failures;1 unchanged slot control"
    elif args.mode == "slot-order":
        guard = '                    token = re.sub(r"\\s+", "_", key.strip()).replace(",", "").replace("-", "_")'
        previous = '                    token = re.sub(r"\\s+", "_", name).replace("-", "_")'
        text = sources[modules[0]].decode()
        if text.count(guard) != 1:
            raise ValueError("Expected corrected slot formatter once")
        chosen[modules[0]] = text.replace(guard, previous, 1).encode()
        if sha(chosen[modules[0]]) != "b1ee3f471bdb8b6a60715f2037d0207c6799b3dfe31288bbcc3677519ac5525b":
            raise ValueError("Slot-order contrast must equal exact preserved predecessor")
        selection = controls + " or slot_comma_boundary"
        expected = "3 predecessor failures;3 valid controls"
    else:
        name, guard, negative, expected = guards[args.mode]
        text = sources[name].decode()
        if text.count(guard) != 1:
            raise ValueError("Expected exact guard once")
        replacement = {
            "precedence": "            if False:  # synthetic precedence removal",
            "unique": "    return candidates[0]  # synthetic uniqueness removal",
        }.get(args.mode, guard[:len(guard) - len(guard.lstrip())] + "pass  # synthetic guard removal")
        chosen[name] = text.replace(guard, replacement, 1).encode()
        selection = controls + " or " + negative
    output.mkdir(parents=True)
    pins = {}
    files = {"edgemech/__init__.py": b""}
    files.update({"edgemech/" + name: raw for name, raw in chosen.items()})
    files.update({"source.before/" + name: raw for name, raw in sources.items()})
    files.update({"old/" + name: raw for name, raw in old.items()})
    files.update({"tests.before/" + name: raw for name, raw in tests.items()})
    files.update(tests)
    for name, raw in files.items():
        exclusive(output / name, raw)
        pins[name] = {"sha256": sha(raw), "bytes": len(raw)}
    for name, raw in sources.items():
        if read(root / "src/edgemech" / name) != raw:
            raise ValueError("Source drift")
    for name, raw in tests.items():
        if read(root / "tests" / name) != raw:
            raise ValueError("Test drift")
    result = {"mode": args.mode, "files": pins, "selection": selection, "expected": expected,
              "producer_sha256": sha(read(Path(__file__))), "executed": False,
              "real_source_replay": False, "native_admission": False}
    exclusive(output / "MANIFEST.json", (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

