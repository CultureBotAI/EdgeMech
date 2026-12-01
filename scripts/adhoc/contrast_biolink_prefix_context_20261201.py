#!/usr/bin/env python3
"""Prepare isolated synthetic prefix-context contrasts; issues220/228/267.

Read exact owned candidate/predecessor bytes, preserve sources and tests, then
write one absent external fixture. No retained authority replay or admission.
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
    parser.add_argument("--mode", choices=("old", "pin", "map", "order", "used", "unique", "first-wins", "local"), required=True)
    args = parser.parse_args()
    root, predecessor, output = args.root.absolute(), args.predecessor.absolute(), args.output.absolute()
    for path in (root, predecessor, output):
        if ".." in path.parts or any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError("Exact nonsymlink paths required")
    if output.is_relative_to(root) or output.is_relative_to(predecessor) or os.path.lexists(output):
        raise ValueError("Absent external contrast fixture required")
    modules = ("authority_fact_candidate.py", "authority_proof_candidate.py", "authority_definition_candidate.py")
    old_pins = {
        modules[0]: "f19a5897d5f05bca888029a428e1dad3010c3016cf415c58cdbec0069085e780",
        modules[1]: "1ccfb310812b0c30682c7e6832f8fbcf4bc46cc94b375c2263b25208e8199f85",
        modules[2]: "773489a3a3f7f21bd2b606d9bfb05a27a2e24a3e2acb55f3ac270d45bc739530",
    }
    sources = {name: read(root / "src/edgemech" / name) for name in modules}
    old = {name: read(predecessor / "src/edgemech" / name) for name in modules}
    if any(sha(old[name]) != pin for name, pin in old_pins.items()):
        raise ValueError("Exact predecessor differs")
    tests = {name: read(root / "tests" / name) for name in
             ("test_authority_fact_candidate.py", "test_authority_definition_candidate.py")}
    controls = "prefix210_known_unrelated_duplicates_remain_valid or canonical_slot_identity_valid_control"
    mutations = {
        "pin": (
            '    require(type(expected_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha256)\n'
            '            and hashlib.sha256(manifest_raw).hexdigest() == expected_sha256,\n'
            '            "Independent prefix-context pin differs")',
            "    pass  # synthetic independent-pin guard removal",
            "prefix210_independent_context_hash_required", "1 DID-NOT-RAISE;2 valid controls"),
        "map": (
            '                and hashlib.sha256(payload).hexdigest() == item["sha256"], "Complete raw map digest differs")',
            '                , "Complete raw map digest differs")  # synthetic raw-map hash guard removal',
            "prefix210_exact_tuple_and_raw_payloads and changed", "1 DID-NOT-RAISE;2 valid controls"),
        "order": (
            '    require(type(model.get("default_curi_maps")) is list and model["default_curi_maps"] == names,\n'
            '            "Declared map order differs from pinned context")',
            "    pass  # synthetic order guard removal",
            "prefix210_ordered_complete_map_pins and reverse", "1 DID-NOT-RAISE;2 valid controls"),
        "used": (
            '            require(IRI.fullmatch(entry["namespace"]), "Used external namespace is outside HTTP(S) contract")',
            "            pass  # synthetic used-namespace guard removal",
            "prefix210_unrelated_record_unknown_or_unsupported_namespace_refused and UCSC", "1 DID-NOT-RAISE;2 valid controls"),
        "unique": (
            '    return _one(candidates, "Biolink entity")',
            "    return candidates[0]  # synthetic selected uniqueness removal",
            "prefix210_requested_alias_collision_still_refused", "1 DID-NOT-RAISE;2 valid controls"),
        "first-wins": (
            '            elif key.lower() in effective:',
            "            elif False:  # synthetic first-wins guard removal",
            "prefix210_positive_full_accounting_and_first_map_wins", "1 precedence assertion failure;2 valid controls"),
        "local": (
            '        effective[key.lower()] = {"prefix": key, "namespace": value, "origin": "source_local"}',
            '        if key.lower() not in effective:  # synthetic missing local override\n'
            '            effective[key.lower()] = {"prefix": key, "namespace": value, "origin": "source_local"}',
            "prefix210_local_override_is_explicit_and_case_insensitive", "1 override assertion failure;2 valid controls"),
    }
    chosen = dict(sources)
    if args.mode == "old":
        chosen = dict(old)
        selection = "prefix210_positive_full_accounting_and_first_map_wins or prefix210_definition_matches_fact_context_and_preserves_extent or canonical_slot_identity_valid_control"
        expected = "2 absent-new-interface failures;1 unchanged old slot control"
    else:
        guard, replacement, negative, expected = mutations[args.mode]
        text = sources[modules[0]].decode()
        if text.count(guard) != 1:
            raise ValueError("Expected exact guard once")
        chosen[modules[0]] = text.replace(guard, replacement, 1).encode()
        selection = controls + " or (" + negative + ")"
    output.mkdir(parents=True)
    files = {"edgemech/__init__.py": b'"""Isolated synthetic contrast fixture; no real sources."""\n'}
    files.update({"edgemech/" + name: raw for name, raw in chosen.items()})
    files.update({"source.before/" + name: raw for name, raw in sources.items()})
    files.update({"old/" + name: raw for name, raw in old.items()})
    files.update({"tests.before/" + name: raw for name, raw in tests.items()})
    files.update(tests)
    pins = {}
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

