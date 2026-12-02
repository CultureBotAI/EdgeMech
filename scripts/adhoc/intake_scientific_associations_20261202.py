#!/usr/bin/env python3
"""Plan/copy exact private associations beside unchanged committed runtime.

Issues220/228/267, 2026-12-02. Reuse the pinned473 file/lease primitives and
6620 complete base/canonical guards. No projection, freeze, native validation,
registration, scientific judgment, SAVE, Git mutation or implicit retry.
Trusted cooperating owned workspace; no hostile concurrent-owner guarantee.
"""
from __future__ import annotations

import argparse
import os
import stat
from pathlib import Path

from intake_authoring_navigation_20261130 import encoded, load

SCHEMA = "edgemech-private-scientific-association-intake/v1"
PRIMITIVE_SHA = "473779993ab114e1279699fccaa9102c7fb1c203826f110b5de0cc37bff5ffa0"
STATE_SHA = "6620a62c108924833e708ab130cce5cdff029ce5013001a5e17a9f0f0d160d31"
FIELDS = {"schema", "owner", "destination", "base_files", "associations",
          "donors", "private_modes", "expected", "attempt_dir"}
MAP_FIELDS = {"associations", "cases", "fixed_auto_paths", "historical_presentations_unchanged",
              "original349", "runtime_paths"}
RUNTIME = {"current_runtime_candidate", "additional_current_v4_runtime"}
DONOR = {"unchanged_historical_input": "historical",
         "exact_historical349_manifest_not_restamped": "historical",
         "reviewed_neutral_schema_asset_non_executable_placeholders": "neutral"}


def reference(m, h, owned, item):
    h.closed(m, item, {"path", "sha256"}, "external reference")
    path = Path(item["path"])
    m.require(path.is_absolute() and path.is_relative_to(owned), "Reference outside owner")
    path = m.confined(owned, str(path.relative_to(owned)))
    raw = m.read_regular(path, item["sha256"])
    return m.document(raw), {**item, "bytes": len(raw),
                            "mode": stat.S_IMODE(path.stat().st_mode)}


def separated(a, b):
    return not a.is_relative_to(b) and not b.is_relative_to(a)


def private_parents(m, target, name):
    path = m.confined(target, name, missing=True)
    for parent in path.parents:
        if parent == target:
            break
        if os.path.lexists(parent):
            info = parent.lstat()
            m.require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
                      and stat.S_IMODE(info.st_mode) == 0o700, "Private parent mode differs")
    return path


def base_state(m, h, target, destination, declared):
    m.require(type(declared) is dict and declared, "Complete base inventory required")
    observed = {}
    for name, row in declared.items():
        h.closed(m, row, {"sha256", "bytes", "git_mode", "git_blob"}, "committed base row")
        path = m.confined(target, name)
        observed[name] = {**row, "mode": stat.S_IMODE(path.lstat().st_mode)}
    state = h.target_state(m, target, destination, observed)
    index = m.git(target, "ls-files", "--stage", "-z")
    return {"state": state, "files": observed, "index_sha256": m.digest(index)}


def inspect(m, h, args, *, present=False):
    m.require(args.intake_module_sha256 == PRIMITIVE_SHA
              and args.state_module_sha256 == STATE_SHA, "Pinned primitive versions required")
    dependencies = {}
    for label, path, expected in (("primitive", args.intake_module, PRIMITIVE_SHA),
                                  ("state", args.state_module, STATE_SHA)):
        m.directory(path.parent)
        raw = m.read_regular(path, expected)
        dependencies[label] = {"path": str(path), "sha256": expected, "bytes": len(raw),
                               "mode": stat.S_IMODE(path.stat().st_mode)}
    owned = m.directory(args.owned_root)
    request_pin = {"path": str(args.request), "sha256": args.request_sha256}
    data, request = reference(m, h, owned, request_pin)
    h.closed(m, data, FIELDS, "association request")
    m.require(data["schema"] == SCHEMA, "Wrong association intake schema")
    h.closed(m, data["owner"], {"root", "head"}, "owner")
    m.require(data["owner"] == {"root": str(owned), "head": args.owner_head},
              "Owner binding differs")
    owner = m.owner_state(owned, args.owner_head)
    destination = data["destination"]
    h.closed(m, destination, {"root", "head", "tree", "branch", "origin"}, "destination")
    m.require(destination["origin"] == m.ORIGIN and type(destination["branch"]) is str
              and destination["branch"].startswith("campaign/"), "Destination identity differs")
    target = m.directory(destination["root"])
    m.require(target != owned and target.is_relative_to(owned), "Target outside owner")
    base = base_state(m, h, target, destination, data["base_files"])
    h.closed(m, data["donors"], {"historical", "neutral"}, "two private donors")
    roots, donor_states = {}, {}
    for label, item in data["donors"].items():
        h.closed(m, item, {"root", "head"}, "donor identity")
        root = m.directory(item["root"])
        m.require(root != owned and root.is_relative_to(owned) and separated(root, target),
                  "Donor overlaps target or escapes owner")
        m.require(m.git(root, "rev-parse", "--show-toplevel").decode().strip() == str(root),
                  "Exact donor Git root required")
        roots[label] = root
        donor_states[label] = {"root": str(root), **m.owner_state(root, item["head"])}
    m.require(separated(roots["historical"], roots["neutral"]), "Donor roots overlap")
    attempt = Path(data["attempt_dir"])
    m.require(attempt.is_absolute() and attempt != owned and attempt.is_relative_to(owned)
              and all(separated(attempt, root) for root in (target, *roots.values())),
              "Attempt must be outside input roots and inside owner")
    m.directory(attempt.parent)
    m.confined(owned, str(attempt.relative_to(owned)), missing=not present)
    if present:
        m.directory(attempt)
        m.require(stat.S_IMODE(attempt.stat().st_mode) == 0o700, "Attempt mode differs")
    else:
        m.require(not os.path.lexists(attempt), "Attempt exists; preserve it")
    associations, association_pin = reference(m, h, owned, data["associations"])
    h.closed(m, associations, MAP_FIELDS, "retained association map")
    rows = associations["associations"]
    m.require(type(rows) is list and 0 < len(rows) <= 1000, "Bounded associations required")
    modes = data["private_modes"]
    m.require(type(modes) is dict, "Explicit private modes required")
    runtime, files, payloads, sources, total = {}, {}, {}, {}, 0
    used_donors, seen = set(), set()
    for row in rows:
        m.require(type(row) is dict and set(row) in (
            {"destination_relative", "disposition", "source"},
            {"destination_relative", "disposition", "source", "candidate_row"},
            {"destination_relative", "disposition", "source", "candidate_row", "historical_row", "fixed_by_freeze"}),
            "Unexpected association row shape")
        name = str(m.relative(row["destination_relative"]))
        m.require(name not in seen, "Duplicate destination")
        seen.add(name)
        source = row["source"]
        h.file_pin(m, source, h.PIN_FIELDS | {"path"})
        source_path = Path(source["path"])
        m.require(source_path.is_absolute() and ".." not in source_path.parts,
                  "Absolute source observation required")
        if "candidate_row" in row:
            m.require(row["candidate_row"]["path"] == name
                      and row["candidate_row"]["sha256"] == source["sha256"],
                      "Candidate alias or digest differs")
        total += source["bytes"]
        m.require(total <= m.MAX_TOTAL_BYTES, "Association total exceeds bound")
        kind = row["disposition"]
        if kind in RUNTIME:
            m.require(name in data["base_files"] and all(
                data["base_files"][name][key] == source[key] for key in ("sha256", "bytes")),
                "Runtime is not the exact committed target member")
            runtime[name] = {key: source[key] for key in ("sha256", "bytes")}
            continue  # Historical runtime source path/mode is not a copy instruction.
        m.require(kind in DONOR, "Unknown association disposition")
        h.private_path(m, name)
        m.require(name not in data["base_files"], "Private input overlaps tracked member")
        mode = modes.get(name)
        m.require(type(mode) is int and mode in {0o400, 0o600}, "Explicit private0400/0600 required")
        label, root = DONOR[kind], roots[DONOR[kind]]
        used_donors.add(label)
        m.require(source_path.is_relative_to(root) and source_path != root,
                  "Source does not belong to bound donor")
        path = m.confined(root, str(source_path.relative_to(root)))
        raw = m.read_regular(path, source["sha256"], source["bytes"])
        m.require(stat.S_IMODE(path.stat().st_mode) == source["mode"], "Donor file mode changed")
        destination_path = private_parents(m, target, name)
        if not present:
            m.require(not os.path.lexists(destination_path), "Private destination exists")
        sources[name] = {"donor": label, **source}
        files[name] = {"sha256": source["sha256"], "bytes": source["bytes"], "mode": mode}
        payloads[name] = raw
    m.require(set(modes) == set(files) and used_donors == set(roots),
              "Private mode/donor partition differs")
    paths = [Path(name) for name in seen]
    m.require(all(separated(a, b) for i, a in enumerate(paths) for b in paths[i + 1:]),
              "Destination file paths overlap")
    expected = data["expected"]
    h.closed(m, expected, {"runtime_files", "private_files", "total_bytes"}, "expected totals")
    m.require(all(type(value) is int and value > 0 for value in expected.values())
              and expected == {"runtime_files": len(runtime), "private_files": len(files),
                               "total_bytes": total}, "Exact association totals differ")
    h.scoped_destinations(m, target, files, present=present)
    return {"schema": SCHEMA, "request": request, "associations": association_pin,
            "helper_sha256": m.digest(m.read_regular(Path(__file__))),
            "dependencies": dependencies,
            "owner": owner, "destination": destination, "base_before": base,
            "donors": donor_states, "runtime": runtime, "sources": sources,
            "files": files, "expected": expected, "attempt_dir": str(attempt),
            "native_calls": 0, "canonical_save": False, "scientific_authorization": False}, payloads


def execute(m, h, args):
    with m.bounded(120):
        before, payloads = inspect(m, h, args)
        digest = m.digest(encoded(before))
        if not args.apply:
            return {"plan": before, "plan_sha256": digest, "mutation": False}
        m.require(type(args.expected_plan_sha256) is str
                  and args.expected_plan_sha256 == digest, "Exact reviewed plan required")
        with m.metadata_lease(args.claw):
            current, payloads = inspect(m, h, args)
            m.require(current == before, "Owner or inputs changed before copy")
            attempt = Path(before["attempt_dir"])
            attempt.mkdir(mode=0o700)
            copied, attempting = [], None
            try:
                m.flush_directory(attempt.parent)
                m.publish(attempt / "INTENT.json", {"plan": before, "started_at_utc": m.utc()})
                target = Path(before["destination"]["root"])
                for name, raw in payloads.items():
                    attempting = name
                    m.ensure_parents(target, m.relative(name).parent)
                    m.exclusive_bytes(m.confined(target, name, missing=True), raw,
                                      before["files"][name]["mode"])
                    copied.append(name)
                after, _ = inspect(m, h, args, present=True)
                m.require(after == before, "Post-copy protections changed")
                result = {"status": "EXACT_ASSOCIATIONS_COPIED_NOT_FROZEN_OR_ADMITTED",
                          "plan_sha256": digest, "verified_runtime_files": len(before["runtime"]),
                          "files_copied": len(copied), "finished_at_utc": m.utc(),
                          "native_calls": 0, "canonical_save": False, "native_admission": False,
                          "scientific_authorization": False}
                m.publish(attempt / "COMPLETION.json", result)
            except BaseException as error:
                try:
                    m.publish(attempt / "FAILURE.json", {
                        "error_type": type(error).__name__, "attempting": attempting,
                        "copied": copied, "observed_at_utc": m.utc(),
                        "partial_state_preserved": True, "retry_or_cleanup_authorized": False})
                except BaseException:
                    pass  # Keep partial/pending files and outer supervision evidence.
                raise
        return {**result, "metadata_context_released": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("owned-root", "request", "intake-module", "state-module", "claw"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("owner-head", "request-sha256", "intake-module-sha256", "state-module-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-plan-sha256")
    args = parser.parse_args()
    if args.intake_module_sha256 != PRIMITIVE_SHA or args.state_module_sha256 != STATE_SHA:
        raise ValueError("Exact maintained dependency pins required")
    os.umask(0o077)
    m = load(args.intake_module, PRIMITIVE_SHA, "association_primitive")
    h = load(args.state_module, STATE_SHA, "association_state")
    print(encoded(execute(m, h, args)).decode(), end="")


if __name__ == "__main__":
    main()
