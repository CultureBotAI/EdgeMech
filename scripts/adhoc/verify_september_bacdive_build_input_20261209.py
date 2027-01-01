"""Reopen the September BacDive input guards and admitted merge, 2026-12-09 (#345).

Read original KG archive receipts, Git blobs and the established one-strain case.
Write a private JSON receipt. Full mode additionally hashes both output member pairs.
"""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once
from replay_bacdive_shape_pilot_20261209 import FINAL, FP, RAW, RELEASE, require, sha
from replay_bacdive_shape_pilot_20261209 import verify as verify_control

BUILD = Path("data/issue1224-quarantine-20260929.xjuS9H/production-rebuild")
TRANSFORM = "attempt-5cenu5jq"
MERGE = "merge-attempt-9faxocfp"
HEAD = "1408e7099d039026d7611c240938d8e177753406"
RAW_NAME = "bacdive_strains.json"
RAW_BYTES = 784112058
CONTROL = "0b13751090eed32b8db116b859e061ae8000d59b01d1d2555b842a158ccc4214"
PINS = {
    "run_transform.py": "add632d024e47a69f2517223a864f97f2134e5e912bfd2c85dda2edb61573a67",
    f"{TRANSFORM}/run-receipt.json": "d9425ee4838156fbfcc43e53c446c0ce77fc6e64ef022a98ded6c0f7f6849c13",
    f"{TRANSFORM}/raw-before.json": "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a",
    f"{TRANSFORM}/raw-after.json": "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6",
    f"{TRANSFORM}/code-before.json": "1e35652ef8b9ebb036582b61e063677571a5eeaddb65fe65920b325732cd34c8",
    f"{TRANSFORM}/transform.log": "64c3e4c6a49ac1b5244b8e22a5a238adf812e961d03f5eb6c05f98b67ff4bd96",
    f"{TRANSFORM}/source-receipts/bacdive/source_finalization.json": FINAL,
    f"{TRANSFORM}/source-receipts/bacdive/source_fingerprint.json": FP,
    f"{MERGE}/run-receipt.json": "1d67f1061b9edb4cfca88c78e97402e36776e9ab46ec22240e90bf9d0e6bffc5",
    f"{MERGE}/source-admission.json": "28c76640ac793f69b33c389241bb4f1ecd80dd98c05e2f5de0a85e1b7ba34d77",
}
MODULES = {
    "kg_microbe.transform": "e11f9887b4c85e67f5e9ef9378fcf55c4e11ad6e36277df8e8db854c67550d65",
    "kg_microbe.transform_utils.bacdive.bacdive": "a29ccaf97fad660b51299d53a11b76e0f867ee9b91b8a7cdf5f45c616e7aaa4e",
}


def file_identity(path):
    with path.open("rb") as handle:
        checksum = hashlib.file_digest(handle, "sha256").hexdigest()
        return {"bytes": os.fstat(handle.fileno()).st_size, "sha256": checksum}


def transform_command(run):
    command, = [entry for entry in run["commands"] if entry["argv"][1:4] == ["run", "kg", "transform"]]
    return command


def input_guard(before, after, run, final):
    """Require scientific-map equality, exact filename/raw root, and successful selected command."""
    require(before["scientific"] == after["scientific"], "Scientific input maps changed")
    require(run["scientific_raw_and_code_unchanged"] is True, "Transform input guard failed")
    command = transform_command(run)
    argv = command["argv"]
    require(argv[1:4] == ["run", "kg", "transform"] and argv.count("-i") == argv.count("-o") == 1
            and argv[argv.index("-i") + 1] == "data/raw"
            and argv[argv.index("-o") + 1] == "data/transformed"
            and [argv[i + 1] for i, value in enumerate(argv) if value == "-s"].count("bacdive") == 1,
            "Command did not select the original BacDive input and output roots")
    require(command["exit_code"] == 0 and command["process_group_settled"] is True,
            "Unsettled or unsuccessful transform command")
    root = Path(command["cwd"])
    raw_root = root / "data/raw"
    require(Path(final["raw_input_directory"]) == raw_root and final["source"] == "bacdive",
            "Terminal producer has a different raw root or source")
    observed = before["scientific"][RAW_NAME]
    require(observed == {"bytes": RAW_BYTES, "resolved": str(raw_root / RAW_NAME), "sha256": RAW},
            "BacDive raw snapshot identity differs")
    return root


def check_admission(envelope, root, members):
    require(envelope["guards_unchanged"] is True, "Source admission guard failed")
    for when in ("admission_before", "admission_after"):
        identities = envelope[when]["identities"]
        for name, identity in members.items():
            where = root / "data/transformed/bacdive" / name
            require(identities[str(where)] == identity, f"Admission differs for {name}")


def verify(kg, scope, catalog, phase):
    folder = kg / BUILD
    docs, archived = {}, {}
    for relative, expected in PINS.items():
        path = folder / relative
        if path.suffix == ".json":
            content = path.read_bytes()
            identity = {"bytes": len(content), "sha256": sha(content)}
            require(identity["sha256"] == expected, f"Changed archived file {relative}")
            docs[relative] = json.loads(content)
        else:
            identity = file_identity(path)
            require(identity["sha256"] == expected, f"Changed archived file {relative}")
        archived[relative] = identity

    run_rel = f"{TRANSFORM}/run-receipt.json"
    env_rel = f"{MERGE}/source-admission.json"
    run, envelope, merge = docs[run_rel], docs[env_rel], docs[f"{MERGE}/run-receipt.json"]
    final = docs[f"{TRANSFORM}/source-receipts/bacdive/source_finalization.json"]
    root = input_guard(docs[f"{TRANSFORM}/raw-before.json"], docs[f"{TRANSFORM}/raw-after.json"], run, final)
    require(run["expected_head"] == merge["expected_head"] == HEAD, "Different build revision")
    require(run["harness"]["sha256"] == PINS["run_transform.py"], "Unexpected build harness")
    cmd = transform_command(run)
    require(cmd["log"]["sha256"] == PINS[f"{TRANSFORM}/transform.log"], "Different transform log")
    code = docs[f"{TRANSFORM}/code-before.json"]
    for module, expected in MODULES.items():
        relative = module.replace(".", "/") + ".py"
        blob = subprocess.check_output(["git", "-C", str(kg), "show", f"{HEAD}:{relative}"])
        require(sha(blob) == expected and code[relative]["sha256"] == expected, "Git/runtime code mismatch")
        for moment in ("runtime_before", "runtime_after"):
            actual = run[moment]["runtime"]["modules"][module]
            require(actual == {"sha256": expected, "path": str(root / relative)}, "Different runtime module")
    for entry, authority in ((merge["transform_execution_receipt"], run_rel),
                             (envelope["transform_execution_receipt"], run_rel),
                             (merge["source_admission_envelope"], env_rel)):
        require(entry["resolved"] == str(root / BUILD / authority)
                and all(entry[k] == v for k, v in archived[authority].items()), "Different merge input receipt")
    require(merge["terminal_guards_passed"] is True, "Merge guard failed")
    members = dict(final["members"])
    for name in ("source_finalization.json", "source_fingerprint.json"):
        pinned = archived[f"{TRANSFORM}/source-receipts/bacdive/{name}"]
        original = run["actual_producer_receipts"]["bacdive"][name]
        require(original["resolved"] == str(root / "data/transformed/bacdive" / name)
                and all(original[k] == v for k, v in pinned.items()), "Transform terminal output differs")
        members[name] = pinned
    check_admission(envelope, root, members)

    merged = kg / "data/merged/20260929"
    manifest_bytes = (merged / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    require(sha(manifest_bytes) == RELEASE and merge["candidate"]["manifest"] == manifest
            and merge["candidate"]["manifest_identity"] == {"sha256": RELEASE, "bytes": len(manifest_bytes)},
            "Different merged release")
    control = verify_control(kg, scope, catalog)
    require(sha(encoded(control)) == CONTROL, "Established control failed exact replay")
    require((kg / "data/raw" / RAW_NAME).stat().st_size == RAW_BYTES, "Retained raw file size differs")
    if phase == "full":
        for name in ("nodes.tsv", "edges.tsv"):
            require(file_identity(kg / "data/transformed/bacdive" / name) == members[name],
                    f"Retained producer bytes differ for {name}")
            release_name = "merged-kg_" + name
            release_id = file_identity(merged / release_name)
            require(all(manifest["members"][release_name][k] == v for k, v in release_id.items()),
                    f"Retained release bytes differ for {release_name}")
    return {
        "schema": "edgemech-historical-bacdive-input/1", "phase": phase,
        "archived_inputs": archived, "git_revision": HEAD, "runtime_module_sha256": MODULES,
        "command_started_utc": cmd["started_utc"], "command_completed_utc": cmd["completed_utc"],
        "scientific_before_after_maps_equal": True,
        "raw_file": {"name": RAW_NAME, "bytes": RAW_BYTES, "sha256": RAW},
        "raw_guard_sidecar_digests_embedded_in_transform_receipt": False,
        "operating_system_file_open_event_attested": False,
        "admitted_bacdive_members": members, "release_manifest_sha256": RELEASE,
        "full_retained_member_pairs_rehashed": phase == "full",
        "release_members": {k: manifest["members"][k] for k in ("merged-kg_nodes.tsv", "merged-kg_edges.tsv")},
        "control": {k: control[k] for k in ("ordinal", "producer_ordinal", "release_row_sha256", "producer_row_sha256",
                                            "raw_bacdive_id", "raw_field_pointer")},
        "control_replay_sha256": CONTROL, "scientific_review_credit": 0, "production_review_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "scope", "catalog", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    result = encoded(verify(args.kg, args.scope, args.catalog, args.phase))
    save_once(args.output, result)
    require(args.output.read_bytes() == result, "Persisted provenance receipt differs")
    print(sha(result))


if __name__ == "__main__":
    main()
