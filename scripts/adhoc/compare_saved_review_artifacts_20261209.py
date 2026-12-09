#!/usr/bin/env python3
"""Compare pinned saved Review representations and a declared owner-state extension.

Date: 2026-12-09. Issues: 228 (maintained source provenance), 220, 267.
Inputs: one private JSON request with exact file pins, expected pair paths/counts.
Output: one exclusively created private comparison receipt; inputs are read-only.
This prospective helper replaces future inline YAML/JSON and owner-state comparisons.
Historical inline commands/results remain separate evidence and are not replayed.
No native validator, scientific assessment, inventory, SAVE or eligibility decision.
Uses the project's pinned PyYAML; no repository/runtime adapter imports.

CLI: --request PATH --request-sha256 HEX --request-bytes N
     --source-sha256 HEX --output PATH
Request schema: saved-review-artifact-comparison/v1, with inputs (review, metadata,
yaml, markdown, before_state, completion, post_guard), expected_pair (yaml,
markdown), expected_source_count, and expected_counts (before/after maps with
files, canonical_files, index, installed_files). Each input pin is path/sha256/bytes.
All paths are supplied privately. Output parents must already exist.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

import yaml

LIMIT = 8 * 1024 * 1024
INPUTS = ("review", "metadata", "yaml", "markdown", "before_state", "completion", "post_guard")
COUNTS = ("files", "canonical_files", "index", "installed_files")


class ComparisonError(ValueError):
    """A bounded comparison or input condition did not hold."""


def require(condition, message):
    if not condition:
        raise ComparisonError(message)


def closed(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), "closed " + label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def json_value(value, depth=0):
    require(depth <= 128, "bounded JSON depth")
    if type(value) is dict:
        require(all(type(key) is str for key in value), "string mapping keys")
        for item in value.values():
            json_value(item, depth + 1)
    elif type(value) is list:
        for item in value:
            json_value(item, depth + 1)
    elif type(value) is float:
        require(math.isfinite(value), "finite JSON number")
    else:
        require(type(value) in (str, int, bool, type(None)), "JSON-compatible scalar")


def decode(raw):
    value = json.loads(raw, object_pairs_hook=unique,
                       parse_constant=lambda _: (_ for _ in ()).throw(
                           ComparisonError("nonfinite JSON constant")))
    json_value(value)
    return value


class ReviewLoader(yaml.SafeLoader):
    """Safe YAML with no aliases, duplicate keys or non-JSON values."""

    def compose_node(self, parent, index):
        require(not self.check_event(yaml.AliasEvent), "YAML aliases are not accepted")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        require(isinstance(node, yaml.MappingNode), "YAML mapping")
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            require(type(key) is str and key not in result, "unique string YAML keys")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def decode_yaml(raw):
    value = yaml.load(raw, Loader=ReviewLoader)
    json_value(value)
    require(type(value) is dict, "Review YAML mapping")
    return value


def same(left, right):
    # jq equality keeps booleans distinct from numbers but equates 1 with 1.0.
    if type(left) in (int, float) and type(right) in (int, float):
        return left == right
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return left.keys() == right.keys() and all(same(left[k], right[k]) for k in left)
    if type(left) is list:
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right


def direct_path(value):
    require(type(value) is str and "\x00" not in value, "path string")
    path = Path(value)
    require(path.is_absolute() and ".." not in path.parts, "absolute direct path")
    for parent in path.parents:
        mode = parent.lstat().st_mode
        require(stat.S_ISDIR(mode) and not stat.S_ISLNK(mode), "direct parent directory")
    return path


def identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mode, info.st_uid,
            info.st_mtime_ns, info.st_ctime_ns)


def read_regular(path, limit=LIMIT):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid(),
                "owned regular input")
        require(0 < before.st_size <= limit, "bounded nonempty input")
        raw = os.pread(fd, before.st_size, 0)
        after = os.fstat(fd)
        require(identity(before) == identity(after) == identity(path.lstat()),
                "unchanged input identity")
        require(len(raw) == before.st_size and os.pread(fd, len(raw), 0) == raw,
                "complete stable input bytes")
        return raw, stat.S_IMODE(before.st_mode)
    finally:
        os.close(fd)


def pinned(row, limit=LIMIT):
    closed(row, ("path", "sha256", "bytes"), "file pin")
    require(type(row["bytes"]) is int and 0 < row["bytes"] <= limit, "bounded pin size")
    require(type(row["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]),
            "SHA256 pin")
    path = direct_path(row["path"])
    raw, mode = read_regular(path, limit)
    require(len(raw) == row["bytes"] and sha(raw) == row["sha256"], "exact input pin")
    return raw, mode


def compare_records(review, metadata, saved_yaml, markdown, source_count):
    require(type(review) is dict and type(metadata) is dict, "original record mappings")
    require(type(source_count) is int and source_count > 0, "positive source count")
    blocks = re.findall(r"^```yaml\n(.*?)\n```[ \t]*$", markdown.decode(),
                        flags=re.MULTILINE | re.DOTALL)
    require(len(blocks) == 1 and markdown.count(b"```yaml\n") == 1,
            "exactly one Markdown YAML block")
    representations = (decode_yaml(saved_yaml), decode_yaml(blocks[0]))
    require("assessments" in review and type(review["assessments"]) in (list, dict)
            and len(review["assessments"]) == 6, "six original assessments")
    require(type(review.get("source")) is dict
            and type(review["source"].get("inputs")) is list
            and len(review["source"]["inputs"]) == source_count, "original source count")
    require(same(review["source"], metadata.get("source")), "original source metadata")
    for value in representations:
        require(same(value, review), "whole persisted Review differs")
        require(same(value.get("assessments"), review["assessments"]), "assessments differ")
        require(same(value.get("source"), metadata["source"]), "source tuples differ")
    return {"yaml_whole_review_equal": True, "markdown_whole_review_equal": True,
            "all_six_assessments_equal": True, "all_source_tuples_equal": True}


def compare_states(before, completion, guard, pair_paths, counts):
    closed(pair_paths, ("yaml", "markdown"), "pair paths")
    paths = [pair_paths["yaml"], pair_paths["markdown"]]
    for path in paths:
        require(type(path) is str and path and not Path(path).is_absolute()
                and ".." not in Path(path).parts, "relative pair path")
    require(paths[0] != paths[1] and Path(paths[0]).name == "review.yaml"
            and Path(paths[1]).name == "review.md"
            and Path(paths[0]).parent == Path(paths[1]).parent, "one declared canonical pair")
    require(type(before) is dict and type(completion) is dict and type(guard) is dict,
            "saved owner-state mappings")
    pair = completion.get("pair")
    closed(pair, paths, "exact two-file pair")
    for row in pair.values():
        closed(row, ("sha256", "bytes", "mode"), "pair tuple")
        require(type(row["bytes"]) is int and row["bytes"] > 0
                and type(row["mode"]) is int and row["mode"] == 0o644,
                "positive regular canonical pair tuple")
        require(type(row["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]),
                "pair digest")
    for field in COUNTS:
        require(type(before.get(field)) is dict, "complete prior owner map")
    require(not (set(paths) & set(before["files"]))
            and not (set(paths) & set(before["canonical_files"])), "pair must be new")
    expected = {**before, "files": {**before["files"], **pair},
                "canonical_files": {**before["canonical_files"], **pair}}
    after = completion.get("recorded_poststate")
    require(same(after, expected), "exact whole-state extension")
    closed(counts, ("before", "after"), "expected counts")
    observed = {}
    for label, state in (("before", before), ("after", after)):
        closed(counts[label], COUNTS, "expected count fields")
        require(all(type(v) is int and v >= 0 for v in counts[label].values()),
                "integer expected counts")
        observed[label] = {key: len(state[key]) for key in COUNTS}
        require(observed[label] == counts[label], "exact saved counts")
    old, new = completion.get("before"), completion.get("after")
    require(type(old) is dict and type(new) is dict
            and type(old.get("protected")) is dict and bool(old["protected"])
            and same(old["protected"], new.get("protected")), "protected roots unchanged")
    require(type(old.get("raw_index")) is str
            and re.fullmatch(r"[0-9a-f]{64}", old["raw_index"])
            and old["raw_index"] == new.get("raw_index"), "raw index unchanged")
    require(same(guard.get("before"), old) and same(guard.get("after"), new)
            and same(guard.get("recorded_poststate"), after)
            and same(guard.get("observed_pair"), pair)
            and guard.get("originals_preserved") is True, "exact saved post-guard")
    return pair, {"whole_state_extension_equal": True, "prior_files_preserved": True,
                  "protected_roots_equal": True, "raw_index_equal": True,
                  "saved_post_guard_equal": True, "counts": observed}


def compare(request):
    closed(request, ("schema", "inputs", "expected_pair", "expected_source_count",
                     "expected_counts"), "request")
    require(request["schema"] == "saved-review-artifact-comparison/v1", "request schema")
    closed(request["inputs"], INPUTS, "inputs")
    paths = [row.get("path") for row in request["inputs"].values() if type(row) is dict]
    require(len(paths) == len(INPUTS) and len(set(paths)) == len(paths), "unique input paths")
    loaded = {key: pinned(row) for key, row in request["inputs"].items()}
    require(loaded["yaml"][1] == loaded["markdown"][1] == 0o644, "canonical pair mode0644")
    values = {key: decode(loaded[key][0])
              for key in ("review", "metadata", "before_state", "completion", "post_guard")}
    record_checks = compare_records(values["review"], values["metadata"], loaded["yaml"][0],
                                     loaded["markdown"][0], request["expected_source_count"])
    pair, state_checks = compare_states(values["before_state"], values["completion"],
                                       values["post_guard"], request["expected_pair"],
                                       request["expected_counts"])
    for key in ("yaml", "markdown"):
        row = pair[request["expected_pair"][key]]
        root = values["before_state"].get("root")
        require(type(root) is str and Path(root).is_absolute() and ".." not in Path(root).parts,
                "saved owner root")
        require(request["inputs"][key]["path"] ==
                str(Path(root) / request["expected_pair"][key]), "exact owner-relative pair path")
        require(row == {"sha256": sha(loaded[key][0]), "bytes": len(loaded[key][0]),
                        "mode": loaded[key][1]}, "declared pair equals pinned saved bytes")
    # Recheck only named pins, never discover or traverse a target tree.
    for key, row in request["inputs"].items():
        require(pinned(row) == loaded[key], "input changed during comparison")
    return {"schema": "saved-review-artifact-comparison-result/v1",
            "status": "SAVED_REPRESENTATIONS_AND_OWNER_EXTENSION_EQUAL",
            "owner_root": values["before_state"]["root"],
            "inputs": request["inputs"], "record_checks": record_checks,
            "state_checks": state_checks, "native_calls": 0, "target_writes": 0,
            "scientific_approval": False, "protocol_admission": False,
            "calibration_credit": 0, "production_credit": 0}


def publish(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    saved, mode = read_regular(path)
    require(saved == raw and mode == 0o400, "exact exclusive comparison output")
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True)
    parser.add_argument("--request-sha256", required=True)
    parser.add_argument("--request-bytes", type=int, required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    output = direct_path(args.output)
    require(not os.path.lexists(output), "output already occupied")
    source_path = direct_path(str(Path(__file__).absolute()))
    source_raw, _ = read_regular(source_path)
    require(sha(source_raw) == args.source_sha256, "exact executing source")
    request_pin = {"path": args.request, "sha256": args.request_sha256,
                   "bytes": args.request_bytes}
    request_raw, _ = pinned(request_pin, 65536)
    request = decode(request_raw)
    require(output != source_path and str(output) != args.request, "distinct output")
    result = compare(request)
    owner_root = Path(result["owner_root"])
    require(output != owner_root and owner_root not in output.parents,
            "comparison output outside recorded owner root")
    require(pinned(request_pin, 65536)[0] == request_raw, "request unchanged")
    require(read_regular(source_path)[0] == source_raw, "executing source unchanged")
    result.update(request=request_pin,
                  source={"path": str(source_path), "sha256": sha(source_raw),
                          "bytes": len(source_raw)})
    output_pin = publish(output, encode(result))
    print(json.dumps({"output": output_pin, "status": result["status"]}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ComparisonError, OSError, ValueError, TypeError, KeyError,
            RecursionError, yaml.YAMLError) as exc:
        raise SystemExit("comparison refused: " + str(exc)) from exc
