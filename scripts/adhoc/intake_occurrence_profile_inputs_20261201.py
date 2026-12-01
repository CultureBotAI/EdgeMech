#!/usr/bin/env python3
"""Transport exact private occurrence inputs into an existing historical Git root.

Issues #220/#228/#267, 2026-12-01. Reuses the pinned maintained intake's bounded
file primitives and metadata lease. Scientific inputs and the three control
files stay disjoint; controls never enlarge scientific source closure. No source
parsing, qualification, native validation, SAVE, Git mutation or scientific
authorization. Partial copies and external attempt evidence are never retried.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
from pathlib import Path

from intake_authoring_navigation_20261130 import encoded, load

SCHEMA = "edgemech-occurrence-private-input-transport/v1"
PRIMITIVE_SHA256 = "473779993ab114e1279699fccaa9102c7fb1c203826f110b5de0cc37bff5ffa0"
FIELDS = {"schema", "owner", "source_root", "controls_root", "destination",
          "base_inventory", "scientific_inventory", "control_inputs"}
PIN_FIELDS = {"sha256", "bytes", "mode"}
BASE_FIELDS = PIN_FIELDS | {"git_mode", "git_blob"}
CONTROL_FIELDS = PIN_FIELDS | {"source_path", "path"}


def closed(m, value, fields, label):
    m.require(type(value) is dict and set(value) == fields, "Closed " + label + " differs")


def file_pin(m, value, fields=PIN_FIELDS):
    closed(m, value, fields, "file pin")
    m.require(type(value["sha256"]) is str and m.SHA.fullmatch(value["sha256"]),
              "Invalid file digest")
    m.require(type(value["bytes"]) is int and 0 <= value["bytes"] <= m.MAX_FILE_BYTES,
              "Invalid bounded file size")
    m.require(type(value["mode"]) is int and 0 <= value["mode"] <= 0o777,
              "Invalid file mode")


def private_path(m, value):
    path = m.relative(value)
    m.require(len(path.parts) >= 3 and path.parts[0] == ".temp",
              "Only named private .temp destinations are permitted")
    return path


def inventory(m, owned, reference, field):
    closed(m, reference, {"path", "sha256"}, "inventory reference")
    path = Path(reference["path"])
    m.require(path.is_absolute() and path.is_relative_to(owned), "Inventory outside owner")
    record = m.document(m.read_regular(m.confined(owned, str(path.relative_to(owned))),
                                      reference["sha256"]))
    rows = record[field]  # Two fixed schema fields; no arbitrary JSON path/transform.
    m.require(type(rows) is dict and rows, "Nonempty exact inventory required")
    return rows


def source_files(m, root):
    files = {}
    for path in root.rglob("*"):  # Deliberately includes ignored and hidden files.
        info = path.lstat()
        m.require(info.st_uid == os.getuid() and (stat.S_ISDIR(info.st_mode)
                  or stat.S_ISREG(info.st_mode)), "Nonregular source member")
        if stat.S_ISREG(info.st_mode):
            name = str(path.relative_to(root))
            raw = m.read_regular(m.confined(root, name))
            files[name] = {"sha256": m.digest(raw), "bytes": len(raw),
                           "mode": stat.S_IMODE(info.st_mode)}
    return files


def target_state(m, target, destination, base_files):
    m.require(m.git(target, "rev-parse", "--show-toplevel").decode().strip() == str(target),
              "Destination must be the exact Git top-level")
    inventory = m.checkout(target, destination["head"], destination["tree"])
    m.require(m.git(target, "branch", "--show-current").decode().strip()
              == destination["branch"], "Destination branch changed")
    m.require(not m.git(target, "diff", "--cached", "--binary"), "Destination index changed")
    m.require(set(inventory) == set(base_files), "Base inventory differs")
    for name, item in base_files.items():
        m.relative(name)
        file_pin(m, item, BASE_FIELDS)
        m.require(item["git_mode"] in {"100644", "100755"}
                  and type(item["git_blob"]) is str and m.COMMIT.fullmatch(item["git_blob"]),
                  "Invalid base Git binding")
        m.require(inventory[name] == {"kind": "blob", "git_mode": item["git_mode"],
                                      "git_blob": item["git_blob"]}, "Base Git object changed")
        path = m.confined(target, name)
        raw = m.read_regular(path, item["sha256"], item["bytes"])
        m.require(stat.S_IMODE(path.stat().st_mode) == item["mode"], "Base physical mode changed")
        m.require(bool(path.stat().st_mode & 0o111) == (item["git_mode"] == "100755"),
                  "Base executable mode differs")
        m.require(m.git(target, "cat-file", "blob", item["git_blob"]) == raw,
                  "Base committed bytes changed")
    expected = {name: {key: item[key] for key in PIN_FIELDS}
                for name, item in base_files.items() if name.startswith("reviews/structured/")}
    canonical = target / "reviews/structured"
    actual = ({"reviews/structured/" + name: item
               for name, item in source_files(m, canonical).items()}
              if os.path.lexists(canonical) else {})
    m.require(actual == expected, "Canonical membership or bytes changed")
    return {"head": destination["head"], "tree": destination["tree"],
            "branch": destination["branch"], "base_files": len(base_files),
            "canonical": expected}


def scoped_destinations(m, target, files, *, present):
    prefixes = {Path(*Path(name).parts[:2]) for name in files}
    expected_dirs = {str(parent) for name in files for parent in Path(name).parents
                     if str(parent) not in {".", ".temp"}}
    found, directories = {}, set()
    for prefix in sorted(prefixes):
        root = m.confined(target, str(prefix), missing=not present)
        if not os.path.lexists(root):
            continue
        for path in [root, *root.rglob("*")]:
            name, info = str(path.relative_to(target)), path.lstat()
            m.require(info.st_uid == os.getuid(), "Unowned private destination")
            if stat.S_ISDIR(info.st_mode):
                m.require(name in expected_dirs and stat.S_IMODE(info.st_mode) == 0o700,
                          "Unexpected private directory or mode")
                directories.add(name)
            else:
                m.require(stat.S_ISREG(info.st_mode) and present, "Existing or nonregular destination")
                m.require(name in files, "Unexpected private destination member")
                raw = m.read_regular(m.confined(target, name), files[name]["sha256"], files[name]["bytes"])
                found[name] = {"sha256": m.digest(raw), "bytes": len(raw),
                               "mode": stat.S_IMODE(info.st_mode)}
    if present:
        m.require(found == files and directories == expected_dirs, "Incomplete private destination")


def inspect(m, args, *, present=False):
    owned = m.directory(args.owned_root)
    raw = m.read_regular(m.confined(owned, str(args.manifest.relative_to(owned))), args.manifest_sha256)
    data = m.document(raw)
    closed(m, data, FIELDS, "transport manifest")
    m.require(data["schema"] == SCHEMA, "Wrong transport schema")
    closed(m, data["owner"], {"root", "head"}, "owner")
    m.require(data["owner"] == {"root": str(owned), "head": args.owner_head}, "Owner binding differs")
    owner = m.owner_state(owned, args.owner_head)
    source = m.directory(data["source_root"])
    controls = m.directory(data["controls_root"])
    destination = data["destination"]
    closed(m, destination, {"root", "head", "tree", "branch", "origin"}, "destination")
    target = m.directory(destination["root"])
    m.require(destination["origin"] == m.ORIGIN and type(destination["branch"]) is str
              and destination["branch"].startswith("campaign/"), "Wrong destination identity")
    roots = (source, controls, target)
    m.require(all(root != owned and root.is_relative_to(owned) for root in roots), "Unowned input root")
    m.require(source != target and not source.is_relative_to(target)
              and not target.is_relative_to(source), "Overlapping scientific/target roots")
    m.require(controls != target and not controls.is_relative_to(target)
              and not target.is_relative_to(controls), "Controls root overlaps target")
    m.directory(args.attempt_dir.parent)
    m.require(args.attempt_dir.is_absolute() and args.attempt_dir.is_relative_to(owned)
              and all(not args.attempt_dir.is_relative_to(root)
                      and not root.is_relative_to(args.attempt_dir) for root in (source, target)),
              "Attempt must be outside all input roots")
    if not present:
        m.require(not os.path.lexists(args.attempt_dir), "Attempt exists; preserve it")
    base_files = inventory(m, owned, data["base_inventory"], "files")
    state = target_state(m, target, destination, base_files)
    science = inventory(m, owned, data["scientific_inventory"], "files")
    files, payloads, total = {}, {}, 0
    for name, item in science.items():
        private_path(m, name)
        file_pin(m, item)
        m.require(item["mode"] == 0o600, "Scientific private mode must be0600")
        payloads[name] = m.read_regular(m.confined(source, name), item["sha256"], item["bytes"])
        files[name] = dict(item)
        total += len(payloads[name])
    m.require(source_files(m, source) == science, "Complete scientific donor differs")
    controls_map = data["control_inputs"]
    closed(m, controls_map, {"review", "anchors", "registration"}, "control inputs")
    parsed, control_sources = {}, {}
    for label, item in controls_map.items():
        file_pin(m, item, CONTROL_FIELDS)
        name = str(private_path(m, item["path"]))
        source_name = str(m.relative(item["source_path"]))
        control_path = m.confined(controls, source_name)
        m.require(not control_path.is_relative_to(source)
                  and not control_path.is_relative_to(args.attempt_dir)
                  and not args.attempt_dir.is_relative_to(control_path),
                  "Control source overlaps scientific donor or attempt")
        m.require(name not in files and source_name not in control_sources, "Duplicate or overlapping control")
        m.require(item["mode"] == 0o600, "Control private mode must be0600")
        control_sources[source_name] = {key: item[key] for key in PIN_FIELDS}
        payloads[name] = m.read_regular(control_path, item["sha256"], item["bytes"])
        files[name] = {key: item[key] for key in PIN_FIELDS}
        parsed[label] = m.document(payloads[name])
        total += len(payloads[name])
    m.require(total <= m.MAX_TOTAL_BYTES, "Total intake exceeds bounded size")
    m.require(not set(files) & set(base_files), "Private input overlaps tracked source")
    paths = [Path(name) for name in files]
    m.require(all(not a.is_relative_to(b) and not b.is_relative_to(a)
                  for i, a in enumerate(paths) for b in paths[i + 1:]), "Overlapping destination paths")
    review, anchors = parsed["review"], parsed["anchors"]
    declared = review["source"]["inputs"]
    m.require(type(declared) is list and len(declared) == len(science)
              and {row["path"]: row["sha256"] for row in declared}
              == anchors["source_inputs"] == {name: item["sha256"] for name, item in science.items()},
              "Scientific closure differs or includes controls")
    m.require(review["source"]["state"] == "working_tree"
              and review["source"]["git_revision"] == destination["head"], "Original source revision differs")
    canonical_review = json.dumps(review, sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=False, allow_nan=False).encode()
    m.require(anchors["review_sha256"] == m.digest(canonical_review), "Whole review anchor differs")
    scoped_destinations(m, target, files, present=present)
    return {"schema": SCHEMA, "manifest_sha256": args.manifest_sha256,
            "helper_sha256": m.digest(m.read_regular(Path(__file__))),
            "intake_module_sha256": args.intake_module_sha256, "owner": owner,
            "source_root": str(source), "controls_root": str(controls), "target_root": str(target),
            "target": state, "files": files, "scientific_inputs": sorted(science),
            "controls": {name: row["path"] for name, row in controls_map.items()},
            "total_bytes": total, "attempt_dir": str(args.attempt_dir),
            "scientific_authorization": False, "native_admission": False}, payloads


def execute(m, args):
    with m.bounded(120):
        before, payloads = inspect(m, args)
        expected = m.digest(encoded(before))
        if not args.apply:
            return {"plan": before, "plan_sha256": expected, "mutation": False}
        m.require(args.expected_plan_sha256 == expected, "Exact reviewed plan required")
        with m.metadata_lease(args.claw):
            current, payloads = inspect(m, args)
            m.require(current == before, "Owner or inputs changed before copy")
            args.attempt_dir.mkdir(mode=0o700)
            m.flush_directory(args.attempt_dir.parent)
            copied, attempting = [], None
            try:
                m.publish(args.attempt_dir / "INTENT.json", {"plan": before, "started_at_utc": m.utc()})
                target = Path(before["target_root"])
                for name, raw in payloads.items():
                    attempting = name
                    m.ensure_parents(target, m.relative(name).parent)
                    m.exclusive_bytes(m.confined(target, name, missing=True), raw, 0o600)
                    copied.append(name)
                after, _ = inspect(m, args, present=True)
                m.require(after == before, "Post-copy protections changed")
                result = {"status": "EXACT_PRIVATE_INPUTS_COPIED_NOT_NATIVE_VALIDATED",
                          "plan_sha256": expected, "files_copied": len(copied),
                          "scientific_inputs": len(before["scientific_inputs"]), "control_files": 3,
                          "finished_at_utc": m.utc(), "native_calls": 0, "canonical_save": False,
                          "native_admission": False, "scientific_authorization": False}
                m.publish(args.attempt_dir / "COMPLETION.json", result)
            except BaseException as error:
                try:
                    m.publish(args.attempt_dir / "FAILURE.json", {"error_type": type(error).__name__,
                              "attempting": attempting, "copied": copied, "observed_at_utc": m.utc(),
                              "partial_state_preserved": True, "retry_or_cleanup_authorized": False})
                except BaseException:
                    pass  # Retain pending files and outer supervisor evidence.
                raise
        return {**result, "metadata_context_released": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("owned-root", "manifest", "intake-module", "claw", "attempt-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("owner-head", "manifest-sha256", "intake-module-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-plan-sha256")
    args = parser.parse_args()
    if args.intake_module_sha256 != PRIMITIVE_SHA256:
        raise ValueError("Exact maintained intake primitive version required")
    os.umask(0o077)
    maintained = load(args.intake_module, args.intake_module_sha256, "pinned_occurrence_intake")
    print(encoded(execute(maintained, args)).decode(), end="")


if __name__ == "__main__":
    main()
