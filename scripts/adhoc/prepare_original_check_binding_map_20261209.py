"""Project retained original CHECK metadata, 2026-12-09; issues 220/228/267.

Inputs are pinned historical technical records, never scientific target bodies.
Outputs are exclusive private case/map records and truthful preparation receipts.
No current-state, operation, runtime-qualification or scientific grant is made.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "edgemech-original-check-binding-preparation/v1-candidate"
MAP_SCHEMA = "edgemech-original-occurrence-check/v2-candidate/binding-map"
PROFILE = "edgemech-occurrence-review/v4-inspection-role-union-nonpaper-applicability-candidate/v1"
LOCAL_PROFILE = "edgemech-occurrence-local-role-union-nonpaper-applicability-actions/v1-candidate"
CASES = ("first-01", "first-28", "first-30", "first-32", "first-43",
         "fresh-04", "fresh-05", "fresh-14", "fresh-32", "fresh-47")
SLOTS = ("reviewer-a", "reviewer-b")
PIN_KEYS = {"path", "sha256", "bytes"}
MAX_BYTES = 64 * 1024 * 1024
PAIR_COLUMNS = {"reviewer", "case_id", "review_id", "draft_directory", "draft_sha256",
                "yaml_bytes", "yaml_sha256", "markdown_bytes", "markdown_sha256"}
SAVE_COLUMNS = {"reviewer", "case_id", "acceptance_relative_to_N", "sha256", "bytes"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sha(value):
    require(type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value), "Invalid SHA256")
    return value


def closed(value, keys, label):
    require(type(value) is dict and set(value) == keys, "Closed " + label)
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      indent=2).encode() + b"\n"


def same(left, right):
    return canonical(left) == canonical(right)


def absolute(value):
    require(type(value) is str and Path(value).is_absolute()
            and str(Path(value)) == value and ".." not in Path(value).parts,
            "Canonical absolute path")
    return Path(value)


def relative(value):
    require(type(value) is str and value and "\\" not in value
            and "\n" not in value and "\x00" not in value, "Relative path")
    path = Path(value)
    require(not path.is_absolute() and str(path) == value
            and not any(p in {".", "..", ".git"} for p in path.parts), "Safe relative path")
    return path


def directories(path):
    for item in (path, *path.parents):
        require(stat.S_ISDIR(item.lstat().st_mode), "Direct directory ancestors")


def pin(value):
    closed(value, PIN_KEYS, "full pin")
    absolute(value["path"])
    sha(value["sha256"])
    require(type(value["bytes"]) is int and 0 <= value["bytes"] <= MAX_BYTES, "Bounded bytes")
    return value


def pin_projection(value):
    require(type(value) is dict and PIN_KEYS <= set(value), "Linked full pin")
    return pin({key: value[key] for key in PIN_KEYS})


def duplicate_keys(rows):
    value = {}
    for key, item in rows:
        require(key not in value, "Duplicate JSON key")
        value[key] = item
    return value


def reject_nonfinite(value):
    raise ValueError("Nonfinite JSON: " + value)


def json_object(raw):
    value = json.loads(raw, object_pairs_hook=duplicate_keys, parse_constant=reject_nonfinite)
    require(type(value) is dict, "JSON object")
    canonical(value)
    return value


def read_bytes(value):
    pin(value)
    path = absolute(value["path"])
    directories(path.parent)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
            and before.st_size == value["bytes"] and not before.st_mode & 0o022,
            "Owned regular metadata")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(descriptor)
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                info.st_ctime_ns, info.st_mode, info.st_uid)
    require(identity(before) == identity(opened) == identity(after) == identity(path.lstat())
            and len(raw) == value["bytes"] and digest(raw) == value["sha256"],
            "Stable pinned metadata")
    return raw


class Inputs:
    def __init__(self, root):
        self.root = absolute(root)
        directories(self.root)
        self.pins = {}

    def raw(self, value):
        value = pin_projection(value)
        require(Path(value["path"]).is_relative_to(self.root), "Metadata outside declared root")
        require(same(self.pins.setdefault(value["path"], value), value), "Rebound metadata")
        return read_bytes(value)

    def document(self, value):
        return json_object(self.raw(value))

    def recheck(self):
        for value in list(self.pins.values()):
            self.raw(value)


def linked(base, value, field="path"):
    return pin({"path": str(base / relative(value[field])),
                "sha256": value["sha256"], "bytes": value["bytes"]})


def rows(inputs, value, columns):
    reader = csv.DictReader(io.StringIO(inputs.raw(value).decode()), delimiter="\t")
    require(reader.fieldnames is not None and len(reader.fieldnames) == len(columns)
            and set(reader.fieldnames) == columns, "Closed mapping columns")
    result = {}
    for row in reader:
        require(set(row) == columns and all(type(v) is str and v for v in row.values()),
                "Complete mapping row")
        key = (row["reviewer"], row["case_id"])
        require(key not in result, "Duplicate mapping selection")
        result[key] = row
    require(set(result) == {(slot, case) for slot in ("A", "B") for case in CASES},
            "Exactly twenty mapping selections")
    return result


def owner_pin(root, state, relative_pin):
    closed(relative_pin, {"path", "sha256"}, "original relative pin")
    rel = str(relative(relative_pin["path"]))
    entry = state["files"][rel]
    require(entry["sha256"] == relative_pin["sha256"], "Historical source tuple mismatch")
    return pin({"path": str(root / rel), "sha256": entry["sha256"], "bytes": entry["bytes"]})


def pair_pin(root, state, value):
    value = pin_projection(value)
    rel = str(Path(value["path"]).relative_to(root))
    result = owner_pin(root, state, {"path": rel, "sha256": value["sha256"]})
    require(same(value, result), "Historical pair bytes mismatch")
    require(same(state["files"][rel], state["canonical_files"][rel]), "Historical canonical tuple")
    return result


def derive_case(inputs, slot, row, original, identity, pair_row, save_row):
    case_id = row["case_id"]
    root = absolute(original["root"])
    saved_pin = pin_projection(row["acceptances"]["save"] if slot == "reviewer-a"
                               else row["save_acceptance"])
    expected_save = linked(inputs.root, {"path": save_row["acceptance_relative_to_N"],
                                       "sha256": save_row["sha256"],
                                       "bytes": int(save_row["bytes"])})
    require(same(saved_pin, expected_save), "SAVE mapping differs")
    saved = inputs.document(saved_pin)
    require(saved["accepted"] is True and saved["actual_success"] is True
            and saved["root"] == str(root), "Accepted original SAVE identity")
    require(saved["scientific_approval"] is False and saved["native_admission"] is False
            and type(saved["calibration_credit"]) is int and saved["calibration_credit"] == 0
            and type(saved["production_credit"]) is int and saved["production_credit"] == 0,
            "Historical SAVE limits")
    state = inputs.document(saved["recorded_poststate"])
    require(state["root"] == str(root) and state["head"] == original["source_git_revision"],
            "Historical root and source head")
    binding = inputs.document(row["case_binding_saved"] if slot == "reviewer-a"
                              else row["binding_snapshot"])
    require(binding["case_id"] == case_id and binding["reviewer"]["slot"] == slot
            and identity["slot"] == slot
            and binding["reviewer"]["session_id"] == identity["session_id"],
            "Original case/reviewer binding")
    intent = inputs.document(saved["native_intent"])
    require(intent["action"] == "save" and intent["profile"] == LOCAL_PROFILE
            and intent["root"] == str(root), "Original SAVE intent")
    validation_pin = pin_projection(saved["validation_result"])
    validation = inputs.document(validation_pin)
    require(validation["profile"] == PROFILE and validation["scientific_approval"] is False
            and validation["native_profile_admitted"] is False
            and validation["protocol_admitted"] is False
            and type(validation["calibration_credit"]) is int and validation["calibration_credit"] == 0
            and type(validation["production_credit"]) is int and validation["production_credit"] == 0,
            "Retained validation profile and limits")
    review_sha = sha(row["canonical_review_sha256"])
    anchors_sha = sha(binding["anchors_sha256"])
    require(review_sha == binding["review_sha256"] == intent["review_sha256"]
            and anchors_sha == intent["expected_anchors_sha256"] == validation["trusted_anchors_sha256"],
            "Original canonical digests differ")
    sources = row["source_inputs"]
    require(type(sources) is dict and len(sources) == row[
        "source_count" if slot == "reviewer-a" else "source_inputs_count"], "Complete source count")
    source_pins = [owner_pin(root, state, {"path": rel, "sha256": value})
                   for rel, value in sorted(sources.items())]
    protocol = closed(validation["protocol_document"], {"path", "sha256"}, "Original protocol")
    owner_pin(root, state, protocol)
    require(sources[protocol["path"]] == protocol["sha256"], "Original protocol source union")
    require(type(validation["protocol_id"]) is str and validation["protocol_id"], "Protocol ID")
    review_id = pair_row["review_id"]
    require(relative(review_id).name == review_id, "Original review ID")
    artifact = inputs.document(row["artifact_metadata"])
    require(artifact["repository"] == "CultureBotAI/EdgeMech"
            and artifact["review_id"] == review_id
            and artifact["git_revision"] == state["head"], "Original authored Review identity")
    require(same(artifact["source_inputs"], sources), "Original artifact source union")
    actual_key = "review" if slot == "reviewer-a" else "review.json"
    require(artifact["actual_canonical_sha256"][actual_key] == review_sha,
            "Original artifact canonical Review digest")
    if slot == "reviewer-a" and case_id != "fresh-47":
        require(artifact["source_git_revision"] == state["head"], "Original Review source revision")
        require(artifact["canonical_hashes"]["review"] == review_sha,
                "Original artifact declared Review digest")
    pairs = {}
    for field, filename, prefix in (("yaml", "review.yaml", "yaml"),
                                    ("markdown", "review.md", "markdown")):
        current = pair_pin(root, state, saved["persisted_pair"][filename])
        require(current["path"] == str(root / "reviews/structured" / review_id / filename)
                and current["sha256"] == pair_row[prefix + "_sha256"]
                and current["bytes"] == int(pair_row[prefix + "_bytes"]), "Accepted pair mapping")
        prior = row["persisted_pair"][filename]
        prior = prior["target"] if slot == "reviewer-a" else prior["original"]
        require(same(current, pin_projection(prior)), "Complete lifecycle pair mismatch")
        pairs[field] = current
    require(binding["review"]["sha256"] == pair_row["draft_sha256"], "Original draft identity")
    result = {"reviewer": slot, "case_id": case_id, "review_id": review_id,
              "repository": artifact["repository"], "source_git_revision": artifact["git_revision"],
              "review_sha256": review_sha, "anchors_sha256": anchors_sha,
              "runtime_sha256": sha(intent["expected_runtime_sha256"]),
              "protocol": protocol, "protocol_id": validation["protocol_id"],
              "source_inputs": source_pins, "accepted_validation": validation_pin,
              "save_acceptance": saved_pin, **pairs}
    for field in ("review", "anchors", "packet", "proofs"):
        result[field] = owner_pin(root, state, binding[field])
    require(sources[binding["packet"]["path"]] == binding["packet"]["sha256"]
            and sources[binding["proofs"]["path"]] == binding["proofs"]["sha256"],
            "Original packet/proof source union")
    return result


def derive(request, inputs):
    closed(request, {"schema", "metadata_root", "scope", "roots"}, "preparation request")
    require(request["schema"] == SCHEMA and request["metadata_root"] == str(inputs.root),
            "Preparation schema/root")
    roots = closed(request["roots"], set(SLOTS), "two original roots")
    for original in roots.values():
        closed(original, {"root", "installed_root", "source_git_revision"}, "root binding")
        root = absolute(original["root"])
        absolute(original["installed_root"])
        head = original["source_git_revision"]
        require(type(head) is str and len(head) == 40
                and all(c in "0123456789abcdef" for c in head), "Source Git head")
        require(not root.is_relative_to(inputs.root) and not inputs.root.is_relative_to(root),
                "Metadata and original roots disjoint")
    require(roots[SLOTS[0]]["root"] != roots[SLOTS[1]]["root"], "Distinct originals")
    scope = inputs.document(request["scope"])
    require(scope["schema"] == "original-twenty-canonical-persistence-receipt-scope/v1"
            and scope["status"] == "PASS_FINITE_ORIGINAL20_SAVE_READBACK_COVERAGE_SEPARATE_CHECK_BATCH_UNKNOWN",
            "Exact finite retained scope")
    scope_parent = Path(request["scope"]["path"]).parent
    pairs_map = rows(inputs, linked(scope_parent, scope["current_pair_mapping"]), PAIR_COLUMNS)
    saves_map = rows(inputs, linked(scope_parent, scope["save_acceptance_mapping"]), SAVE_COLUMNS)
    result = {}
    for letter, slot in zip(("A", "B"), SLOTS, strict=True):
        require(scope["original_roots"][letter] == roots[slot]["root"], "Scope original root")
        whole = inputs.document(linked(inputs.root, scope["lifecycle_maps"][letter],
                                       "path_relative_to_N"))
        require(type(whole["cases"]) is list and len(whole["cases"]) == 10, "Ten lifecycle cases")
        by_id = {}
        for row in whole["cases"]:
            require(row["case_id"] in CASES and row["case_id"] not in by_id, "Unique closed case")
            by_id[row["case_id"]] = row
        require(set(by_id) == set(CASES), "Complete original cases")
        for case_id in CASES:
            result[(slot, case_id)] = derive_case(inputs, slot, by_id[case_id], roots[slot],
                                                  whole["stable_identity"],
                                                  pairs_map[(letter, case_id)],
                                                  saves_map[(letter, case_id)])
    inputs.recheck()
    return result


def utc():
    return datetime.now(timezone.utc).isoformat()


def flush_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def exclusive(path, value):
    raw = canonical(value)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    flush_directory(path.parent)
    result = {"path": str(path), "sha256": digest(raw), "bytes": len(raw)}
    require(read_bytes(result) == raw, "Output readback")
    return result


def produce(request_pin, implementation_sha256, output):
    request_pin = pin(request_pin)
    request = json_object(read_bytes(request_pin))
    inputs = Inputs(request["metadata_root"])
    inputs.document(request_pin)
    source = Path(__file__).absolute()
    source_pin = {"path": str(source), "sha256": sha(implementation_sha256),
                  "bytes": source.lstat().st_size}
    read_bytes(source_pin)
    cases = derive(request, inputs)
    output = absolute(str(output))
    require(output.is_relative_to(inputs.root) and output != inputs.root, "Private output confinement")
    directories(output.parent)
    require(not any(Path(value["path"]).is_relative_to(output) for value in inputs.pins.values()),
            "Output cannot contain inputs")
    os.mkdir(output, 0o700)
    flush_directory(output.parent)
    try:
        exclusive(output / "INTENT.json",
                  {"schema": SCHEMA + "/intent", "started_at_utc": utc(),
                   "request": request_pin, "implementation": source_pin,
                   "current_owner_state": None, "native_CHECK": 0, "native_SAVE": 0})
        outputs, entries = [], []
        for (slot, case_id), case in cases.items():
            created = exclusive(output / (slot + "-" + case_id + ".json"), case)
            outputs.append(created)
            entries.append({"selection": [slot, case_id], "case": created})
        mapping = exclusive(output / "binding-map.json",
                            {"schema": MAP_SCHEMA, "profile": PROFILE,
                             "roots": request["roots"], "entries": entries})
        outputs.append(mapping)
        inputs.recheck()
        read_bytes(source_pin)
        completion = {"schema": SCHEMA + "/completion", "finished_at_utc": utc(),
                      "status": "PREPARED_HISTORICAL_METADATA_NOT_ISSUED", "request": request_pin,
                      "implementation": source_pin, "inputs": list(inputs.pins.values()),
                      "outputs": outputs, "case_count": len(cases), "binding_map": mapping,
                      "current_owner_state": None, "binding_map_acceptance": None,
                      "runtime_qualification": None, "native_CHECK": 0, "native_SAVE": 0,
                      "scientific_approval": False, "native_admission": False,
                      "calibration_credit": 0, "production_credit": 0}
        return exclusive(output / "COMPLETION.json", completion)
    except BaseException as error:
        try:
            exclusive(output / "FAILURE.json",
                      {"schema": SCHEMA + "/failure", "failed_at_utc": utc(),
                       "error_type": type(error).__name__, "error": str(error),
                       "partial_outputs_preserved": True, "native_CHECK": 0, "native_SAVE": 0})
        except BaseException:
            pass
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--bytes", type=int, required=True)
    parser.add_argument("--implementation-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = produce({"path": args.request, "sha256": args.sha256, "bytes": args.bytes},
                     args.implementation_sha256, args.output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
