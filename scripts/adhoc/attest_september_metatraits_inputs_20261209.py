"""Trace the September MetaTraits input files into the frozen release (#333/#342, 2026-12-09).

Read historical run guards, source-admission and merge receipts, the retained species
summaries and the #406 release readback. Write a deterministic private JSON receipt.
"""

import argparse
import ast
import json
import os
import re
import stat
import subprocess
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once
from replay_bacdive_shape_pilot_20261209 import RELEASE, require, sha
from verify_september_bacdive_build_input_20261209 import (
    BUILD,
    HEAD,
    MERGE,
    MODULES,
    PINS,
    TRANSFORM,
    file_identity,
    transform_command,
)

RELEASE_READBACK = "e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff"
SOURCES = {
    "metatraits": ("ncbi", "METATRAITS_INPUT_FILES"),
    "metatraits_gtdb": ("gtdb", "METATRAITS_GTDB_INPUT_FILES"),
}
COUNT = re.compile(rb"  Counting items in (\S+)\.\.\.")
SPLIT = re.compile(rb"  Splitting (\d+) items into (\d+) chunks \(.*\)\.\.\.")


def read_json(path, digest):
    raw = path.read_bytes()
    require(sha(raw) == digest, f"Changed input: {path.name}")
    return json.loads(raw), {"bytes": len(raw), "sha256": digest}


def log_evidence(data, source, filename, row_counts):
    """Take evidence inside this producer's own start/done interval."""
    lines = data.split(b"\n")
    start = f"[transform] {source}: starting".encode()
    done = (f"[transform] {source}: done — nodes.tsv: {row_counts['nodes']:,} rows; "
            f"edges.tsv: {row_counts['edges']:,} rows").encode()
    require(lines.count(start) == lines.count(done) == 1, "Missing or repeated source log boundary")
    lo, hi = lines.index(start), lines.index(done)
    block = lines[lo + 1:hi]
    counting = [(i, COUNT.fullmatch(line)) for i, line in enumerate(block) if line.startswith(b"  Counting items in")]
    require(len(counting) == 1 and counting[0][1] and counting[0][1][1].decode() == filename,
            "Expected exactly one named species input in source log")
    i = counting[0][0]
    split = SPLIT.fullmatch(block[i + 1]) if i + 1 < len(block) else None
    require(split and int(split[1]) > 0 and int(split[2]) > 0, "Missing corresponding file split")
    require(any(b"Using parallel chunked processing (splitting 1 file" in s for s in block[:i])
            and b"  Merge complete." in block[i + 2:], "Missing single-file worker execution")
    return {"source_start_line": lo + 1, "count_line": lo + i + 2, "split_line": lo + i + 3,
            "source_done_line": hi + 1, "nonblank_input_items": int(split[1]), "chunks": int(split[2])}


def git_module(kg, root, run, code, module):
    rel = module.replace(".", "/") + ".py"
    blob = subprocess.check_output(["git", "-C", str(kg), "show", f"{HEAD}:{rel}"])
    digest = sha(blob)
    require(code[rel]["sha256"] == digest, f"Runtime code differs from Git blob: {rel}")
    original = {"path": str(root / rel), "sha256": digest}
    for moment in ("runtime_before", "runtime_after"):
        require(run[moment]["runtime"]["modules"][module] == original, f"Different {moment} {module}")
    return blob, digest


def configured_inputs(blob, name):
    matches = [n for n in ast.parse(blob).body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    require(len(matches) == 1, "Missing or repeated producer input definition")
    return ast.literal_eval(matches[0].value)


def rank_evidence(kg, original, guarded, prefix, configured):
    files = {}
    for rank in ("species", "genus", "family"):
        name = f"{prefix}_{rank}_summary.jsonl.gz"
        entry = guarded[name]
        require(entry["resolved"] == str(original / name), f"Different archived raw path: {name}")
        in_producer = name in configured
        require(in_producer == (rank == "species"), f"Unexpected configured input: {name}")
        files[rank] = {"name": name, "bytes": entry["bytes"], "sha256": entry["sha256"],
                       "extent": "logged_species_input" if in_producer else "raw_snapshot_only"}
        if in_producer:
            require(file_identity(kg / "data/raw" / name) == {k: entry[k] for k in ("sha256", "bytes")},
                    f"Retained species summary differs from the build guard: {name}")
    return files


def verified_producer(kg, archive, root, run, code, envelope, guarded, log, source):
    prefix, setting = SOURCES[source]
    module = f"kg_microbe.transform_utils.{source}.{source}"
    blob, module_sha = git_module(kg, root, run, code, module)
    configured = configured_inputs(blob, setting)
    discovered = sorted(n for n in configured if n in guarded)
    species_name = f"{prefix}_species_summary.jsonl.gz"
    require(discovered == [species_name], "Different guarded set of configured raw files")
    ranks = rank_evidence(kg, root / "data/raw", guarded, prefix, configured)
    members = {}
    for name in ("source_finalization.json", "source_fingerprint.json"):
        terminal = run["actual_producer_receipts"][source][name]
        path = root / "data/transformed" / source / name
        require(terminal["resolved"] == str(path), f"Wrong terminal source {source}/{name}")
        doc, identity = read_json(archive / TRANSFORM / "source-receipts" / source / name, terminal["sha256"])
        require(identity["bytes"] == terminal["bytes"], "Changed terminal receipt size")
        if name == "source_finalization.json":
            final = doc
        members[name] = identity
    require(final["source"] == source and final["raw_input_directory"] == str(root / "data/raw"),
            "Source finalizer or raw directory differs")
    members.update({name: final["members"][name] for name in ("edges.tsv", "nodes.tsv")})
    for name, member in members.items():
        full = str(root / "data/transformed" / source / name)
        for when in ("admission_before", "admission_after"):
            require(envelope[when]["identities"][full] == member, f"Different merge admission: {source}/{name}")
    rows = final["summaries"]["rows"]
    return {"rank_files": ranks, "configured_names": configured, "runtime_module_sha256": module_sha,
            "log": log_evidence(log, source, species_name, rows), "producer_row_counts": rows, "members": members}


def verify(kg, previous, phase):
    archive = kg / BUILD
    def guarded_json(name):
        return read_json(archive / name, PINS[name])

    run_rel, env_rel = f"{TRANSFORM}/run-receipt.json", f"{MERGE}/source-admission.json"
    run, run_id = guarded_json(run_rel)
    merge, merge_id = guarded_json(f"{MERGE}/run-receipt.json")
    envelope, env_id = guarded_json(env_rel)
    before, before_id = guarded_json(f"{TRANSFORM}/raw-before.json")
    after, after_id = guarded_json(f"{TRANSFORM}/raw-after.json")
    require(before["scientific"] == after["scientific"] and run["scientific_raw_and_code_unchanged"] is True,
            "Original raw snapshots differ or historical scientific guard failed")
    code, code_id = guarded_json(f"{TRANSFORM}/code-before.json")
    cmd = transform_command(run)
    root, argv = Path(cmd["cwd"]), cmd["argv"]
    selected = [argv[i + 1] for i, token in enumerate(argv) if token == "-s"]
    require(argv.count("-i") == argv.count("-o") == 1 and argv[argv.index("-i") + 1] == "data/raw"
            and argv[argv.index("-o") + 1] == "data/transformed" and all(selected.count(s) == 1 for s in SOURCES)
            and cmd["exit_code"] == 0 and cmd["process_group_settled"] is True, "Different transform command")
    harness = file_identity(archive / "run_transform.py")
    log = (archive / TRANSFORM / "transform.log").read_bytes()
    require(run["harness"]["sha256"] == harness["sha256"] == PINS["run_transform.py"]
            and sha(log) == PINS[f"{TRANSFORM}/transform.log"] == cmd["log"]["sha256"],
            "Build harness or transform log differs")
    require(run["expected_head"] == merge["expected_head"] == HEAD and envelope["guards_unchanged"] is True
            and merge["terminal_guards_passed"] is True, "Invalid merge guard or revision")
    for entry, location, identity in (
        (merge["transform_execution_receipt"], run_rel, run_id),
        (envelope["transform_execution_receipt"], run_rel, run_id),
        (merge["source_admission_envelope"], env_rel, env_id),
    ):
        historical_path = str(root / BUILD / location)
        require(entry["resolved"] == historical_path and all(entry[k] == v for k, v in identity.items()),
                "Different merge input")
    manifest, manifest_id = read_json(kg / "data/merged/20260929/manifest.json", RELEASE)
    old, _ = read_json(previous, RELEASE_READBACK)
    release_members = {s: manifest["members"][s] for s in ("merged-kg_nodes.tsv", "merged-kg_edges.tsv")}
    require(merge["candidate"]["manifest_identity"] == manifest_id and merge["candidate"]["manifest"] == manifest
            and old["release_manifest_sha256"] == RELEASE and old["release_members"] == release_members
            and old["full_retained_member_pairs_rehashed"] is True and old["phase"] == "full",
            "Different September final merged archive or previous on-disk readback")
    _, dispatcher = git_module(kg, root, run, code, "kg_microbe.transform")
    require(dispatcher == MODULES["kg_microbe.transform"], "Different historical dispatcher")
    producers = {s: verified_producer(kg, archive, root, run, code, envelope, before["scientific"], log, s)
                 for s in (("metatraits",) if phase == "canary" else SOURCES)}
    return {"schema": "edgemech-metatraits-build-inputs/1", "phase": phase, "git_revision": HEAD,
            "producers": producers, "release_members": release_members, "release_manifest_sha256": RELEASE,
            "separate_full_release_readback_sha256": RELEASE_READBACK,
            "historical_guards": {"raw_before": before_id, "raw_after": after_id, "code_before": code_id,
                                  "transform_run": run_id, "source_admission": env_id, "merge_run": merge_id,
                                  "harness_sha256": harness["sha256"], "log_sha256": cmd["log"]["sha256"]},
            "start_utc": cmd["started_utc"], "completion_utc": cmd["completed_utc"],
            "os_file_open_trace": False, "raw_sidecar_digests_signed_by_run_receipt": False,
            "individual_row_attributions": 0, "scientific_review_credit": 0, "production_credit": 0}


def verify_private_output(path, expected):
    """Check bytes, permissions and the identity still named by the private output path."""
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as saved:
        original = os.fstat(saved.fileno())
        require(stat.S_ISREG(original.st_mode) and stat.S_IMODE(original.st_mode) == 0o600,
                "Private output must be a regular file with mode 0600")
        require(saved.read() == expected, "Private output bytes differ")
        current = path.lstat()
        require(os.path.samestat(original, current) and original.st_mode == current.st_mode,
                "Private output changed during readback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("kg", "previous-release-readback", "output"):
        parser.add_argument("--" + opt, type=Path, required=True)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    args = parser.parse_args()
    data = encoded(verify(args.kg, args.previous_release_readback, args.phase))
    save_once(args.output, data)
    verify_private_output(args.output, data)
    print(sha(data))


if __name__ == "__main__":
    main()
