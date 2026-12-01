#!/usr/bin/env python3
"""Prepare fresh-process synthetic RDF-context contrasts; issues220/228/267.

Purpose/date: bound the RO compatibility successor, 2026-12-01.
Inputs: owned source/tests, exact preserved predecessor and an absent private leaf.
Outputs: immutable source/test beforeimages, one selected mutant and test copies.
No execution, real source, canonical write, qualification or source modification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from contrast_authority_role_definition_20261201 import exclusive, read

PREDECESSOR_SHA = "9dc210ef9c235281c082f46dc06545b686fa2d0218cfd89d30ad2b2f25544df8"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--predecessor", type=Path, required=True)
    parser.add_argument("--mode", choices=("old", "duplicate", "collection", "binding"), required=True)
    args = parser.parse_args()
    root, output = args.root.absolute(), args.output.absolute()
    if ".." in root.parts or ".." in output.parts or not root.is_dir():
        raise ValueError("Expected owned exact root")
    if any(path.is_symlink() for path in (root, *root.parents, output, *output.parents)):
        raise ValueError("Symlink contrast path refused")
    if not output.is_relative_to(root / "scripts/adhoc/.temp") or os.path.lexists(output):
        raise ValueError("Expected absent private contrast leaf")
    module = root / "src/edgemech/authority_role_definition_candidate.py"
    tests = root / "tests/test_authority_role_rdf_context.py"
    base_tests = root / "tests/test_authority_role_definition_candidate.py"
    source, test_source, base_source = read(module), read(tests), read(base_tests)
    predecessor = read(args.predecessor)
    if sha(predecessor) != PREDECESSOR_SHA:
        raise ValueError("Frozen predecessor differs")
    positives = "original_http_control_is_unchanged or valid_unrelated_typed_swrl_variable_end_to_end or valid_ordered_collection_end_to_end"
    guards = {
        "duplicate": ('                require(entity not in named, "Duplicate named RDF entity")',
                      "duplicate_unrelated_urn_refuses", "1 fail,3 valid controls pass"),
        "collection": ("        collection_shape(node)",
                       "collection_shape_is_closed", "Malformed accepted shapes fail;3 valid controls pass"),
        "binding": ('    require(canonical(binding["definition_replay"]) == canonical(definition_replay), "Reviewed definition/context replay differs")',
                    "collection_drift_cannot_reuse_reviewed_binding or collection_omission_cannot_reuse_reviewed_binding",
                    "4 fail,3 valid controls pass"),
    }
    if args.mode == "old":
        mutant, selection, expected = predecessor, positives, "2 new-positive failures,1 original valid control passes"
    else:
        guard, negative, expected = guards[args.mode]
        if source.decode().count(guard) != 1:
            raise ValueError("Expected exact guard once")
        replacement = guard[:len(guard) - len(guard.lstrip())] + "pass  # SYNTHETIC guard removal"
        mutant = source.decode().replace(guard, replacement, 1).encode()
        selection = positives + " or " + negative
    import_line = "from edgemech import authority_role_definition_candidate as module"
    if base_source.decode().count(import_line) != 1 or test_source.decode().count(import_line) != 1:
        raise ValueError("Expected fixed candidate imports")
    replacement = ("import importlib.util\nimport sys\nfrom pathlib import Path\n"
                   "_spec = importlib.util.spec_from_file_location('edgemech.authority_role_rdf_mutant', "
                   "Path(__file__).with_name('mutant.py'))\n"
                   "module = importlib.util.module_from_spec(_spec)\n"
                   "sys.modules[_spec.name] = module\n_spec.loader.exec_module(module)")
    output.mkdir(parents=True)
    files = {
        "source.before.py": source, "tests.before.py": test_source,
        "base-tests.before.py": base_source, "predecessor.py": predecessor,
        "mutant.py": mutant,
        "test_authority_role_definition_candidate.py": base_source.decode().replace(import_line, replacement).encode(),
        "test_rdf_context_contrast.py": test_source.decode().replace(
            import_line, "from test_authority_role_definition_candidate import module").encode(),
    }
    pins = {}
    for name, raw in files.items():
        exclusive(output / name, raw)
        pins[name] = {"sha256": sha(raw), "bytes": len(raw)}
    for path, raw in ((module, source), (tests, test_source), (base_tests, base_source)):
        if read(path) != raw:
            raise ValueError("Original source drift")
    result = {"mode": args.mode, "selection": selection, "expected": expected, "files": pins,
              "source_unchanged": True, "executed": False, "native_admission": False,
              "producer_sha256": sha(read(Path(__file__)))}
    exclusive(output / "MANIFEST.json", (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

