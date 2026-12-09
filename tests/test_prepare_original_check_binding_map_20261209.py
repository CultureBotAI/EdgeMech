"""Offline retained-metadata projection controls; issues 220/228/267."""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path

import pytest

SOURCE = Path(__file__).parents[1] / "scripts/adhoc/prepare_original_check_binding_map_20261209.py"
SPEC = importlib.util.spec_from_file_location("original_check_binding_data", SOURCE)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = MODULE.canonical(value) if not isinstance(value, bytes) else value
    path.write_bytes(raw)
    path.chmod(0o600)
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def tsv(columns, rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=columns, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


@pytest.fixture
def build(tmp_path):
    def make(change=None):
        metadata = tmp_path / "metadata"
        metadata.mkdir()
        roots, complete, pair_rows, save_rows = {}, {}, [], []
        mutations = change or {}
        saved_paths = {}
        for letter, slot in zip(("A", "B"), MODULE.SLOTS, strict=True):
            root = tmp_path / ("unopened-original-" + letter)
            roots[slot] = {"root": str(root), "installed_root": str(tmp_path / "unopened-installed"),
                           "source_git_revision": "a" * 40}
            identity = {"slot": slot, "session_id": "synthetic-session-" + letter}
            entries = []
            for case_id in MODULE.CASES:
                name = slot + "-" + case_id
                review_id = name + "-retained-review"
                paths = {"review": "worker/" + case_id + "/review.json",
                         "anchors": "worker/" + case_id + "/anchors.json",
                         "packet": "inputs/" + case_id + "/packet.json",
                         "proofs": "worker/" + case_id + "/proofs.json",
                         "protocol": "protocol.json"}
                files = {}
                for field, rel in paths.items():
                    raw = (name + "-" + field).encode()
                    files[rel] = {"sha256": sha(raw), "bytes": len(raw), "mode": 0o400}
                pair = {}
                for filename in ("review.yaml", "review.md"):
                    rel = "reviews/structured/" + review_id + "/" + filename
                    raw = (name + "-" + filename).encode()
                    files[rel] = {"sha256": sha(raw), "bytes": len(raw), "mode": 0o600}
                    pair[filename] = {"path": str(root / rel), "sha256": sha(raw), "bytes": len(raw)}
                state = {"root": str(root), "head": "a" * 40, "files": files,
                         "canonical_files": {k: v.copy() for k, v in files.items()
                                             if k.startswith("reviews/structured/")}}
                source_inputs = {paths[key]: files[paths[key]]["sha256"]
                                 for key in ("packet", "proofs", "protocol")}
                binding = {"case_id": case_id, "reviewer": identity.copy(),
                           "review_sha256": sha((name + "-canonical-review").encode()),
                           "anchors_sha256": sha((name + "-canonical-anchors").encode())}
                for field in ("review", "anchors", "packet", "proofs"):
                    binding[field] = {"path": paths[field], "sha256": files[paths[field]]["sha256"]}
                intent = {"action": "save", "profile": MODULE.LOCAL_PROFILE, "root": str(root),
                          "review_sha256": binding["review_sha256"],
                          "expected_anchors_sha256": binding["anchors_sha256"],
                          "expected_runtime_sha256": sha((name + "-original-runtime").encode())}
                validation = {"profile": MODULE.PROFILE, "scientific_approval": False,
                              "native_profile_admitted": False, "protocol_admitted": False,
                              "calibration_credit": 0, "production_credit": 0,
                              "trusted_anchors_sha256": binding["anchors_sha256"],
                              "protocol_document": {"path": paths["protocol"],
                                                    "sha256": files[paths["protocol"]]["sha256"]},
                              "protocol_id": "synthetic-protocol"}
                context = {"name": name, "state": state, "binding": binding,
                           "intent": intent, "validation": validation,
                           "source_inputs": source_inputs, "pair": pair}
                if name == "reviewer-a-first-43" and "case" in mutations:
                    mutations["case"](context)
                state_pin = put(metadata / name / "STATE.json", state)
                binding_pin = put(metadata / name / "BINDING.json", binding)
                intent_pin = put(metadata / name / "INTENT.json", intent)
                validation_pin = put(metadata / name / "VALIDATION.json", validation)
                saved = {"accepted": True, "actual_success": True, "root": str(root),
                         "scientific_approval": False, "native_admission": False,
                         "calibration_credit": 0, "production_credit": 0,
                         "recorded_poststate": state_pin, "native_intent": intent_pin,
                         "validation_result": validation_pin, "persisted_pair": pair}
                if name == "reviewer-a-first-43" and "save" in mutations:
                    mutations["save"](saved)
                saved_pin = put(metadata / name / "SAVE.json", saved)
                saved_paths[name] = saved_pin
                artifact = {"repository": "CultureBotAI/EdgeMech", "review_id": review_id,
                            "git_revision": "a" * 40, "source_inputs": source_inputs.copy(),
                            "actual_canonical_sha256": {
                                "review" if letter == "A" else "review.json": binding["review_sha256"]}}
                if letter == "A" and case_id != "fresh-47":
                    artifact["source_git_revision"] = "a" * 40
                    artifact["canonical_hashes"] = {"review": binding["review_sha256"]}
                if name == "reviewer-a-first-43" and "artifact" in mutations:
                    mutations["artifact"](artifact)
                artifact_pin = put(metadata / name / "ARTIFACT.json", artifact)
                row = {"case_id": case_id, "canonical_review_sha256": binding["review_sha256"],
                       "artifact_metadata": artifact_pin,
                       "source_inputs": source_inputs,
                       "persisted_pair": {filename: {
                           "target" if letter == "A" else "original": value}
                           for filename, value in pair.items()}}
                if letter == "A":
                    row.update({"case_binding_saved": {**binding_pin,
                                                      "proposed_target_relative": "kept/annotation"},
                                "acceptances": {"save": saved_pin}, "source_count": len(source_inputs)})
                else:
                    row.update({"binding_snapshot": binding_pin, "save_acceptance": saved_pin,
                                "source_inputs_count": len(source_inputs)})
                entries.append(row)
                pair_rows.append({"reviewer": letter, "case_id": case_id, "review_id": review_id,
                                  "draft_directory": "retained",
                                  "draft_sha256": binding["review"]["sha256"],
                                  "yaml_bytes": str(pair["review.yaml"]["bytes"]),
                                  "yaml_sha256": pair["review.yaml"]["sha256"],
                                  "markdown_bytes": str(pair["review.md"]["bytes"]),
                                  "markdown_sha256": pair["review.md"]["sha256"]})
                save_rows.append({"reviewer": letter, "case_id": case_id,
                                  "acceptance_relative_to_N": str(Path(saved_pin["path"]).relative_to(metadata)),
                                  "sha256": saved_pin["sha256"], "bytes": str(saved_pin["bytes"])})
            whole = {"stable_identity": identity, "cases": entries}
            if letter == "A" and "whole" in mutations:
                mutations["whole"](whole)
            complete[letter] = put(metadata / ("COMPLETE-" + letter + ".json"), whole)
        if "pairs" in mutations:
            mutations["pairs"](pair_rows)
        pair_pin = put(metadata / "PAIRS.tsv", tsv(sorted(MODULE.PAIR_COLUMNS), pair_rows))
        save_pin = put(metadata / "SAVES.tsv", tsv(sorted(MODULE.SAVE_COLUMNS), save_rows))
        scope = {"schema": "original-twenty-canonical-persistence-receipt-scope/v1",
                 "status": "PASS_FINITE_ORIGINAL20_SAVE_READBACK_COVERAGE_SEPARATE_CHECK_BATCH_UNKNOWN",
                 "original_roots": {letter: roots[slot]["root"] for letter, slot in
                                    zip(("A", "B"), MODULE.SLOTS, strict=True)},
                 "lifecycle_maps": {letter: {"path_relative_to_N": Path(value["path"]).name,
                                            "sha256": value["sha256"], "bytes": value["bytes"]}
                                    for letter, value in complete.items()},
                 "current_pair_mapping": {**pair_pin, "path": "PAIRS.tsv"},
                 "save_acceptance_mapping": {**save_pin, "path": "SAVES.tsv"}}
        scope_pin = put(metadata / "SCOPE.json", scope)
        request = {"schema": MODULE.SCHEMA, "metadata_root": str(metadata),
                   "scope": scope_pin, "roots": roots}
        request_pin = put(metadata / "REQUEST.json", request)
        return {"request": request, "pin": request_pin, "root": metadata,
                "output": metadata / "prepared", "saved": saved_paths, "roots": roots}
    return make


def derive(fixture):
    return MODULE.derive(fixture["request"], MODULE.Inputs(str(fixture["root"])))


def source_sha():
    return sha(SOURCE.read_bytes())


def test_complete_twenty_preserves_original_fields_without_target_reads(build):
    fixture = build()
    result = derive(fixture)
    assert len(result) == 20
    assert set(result) == {(slot, case) for slot in MODULE.SLOTS for case in MODULE.CASES}
    for (slot, case), value in result.items():
        name = slot + "-" + case
        assert value["review_sha256"] == sha((name + "-canonical-review").encode())
        assert value["anchors_sha256"] == sha((name + "-canonical-anchors").encode())
        assert value["runtime_sha256"] == sha((name + "-original-runtime").encode())
        assert value["review"]["sha256"] == sha((name + "-review").encode())
        assert value["review"]["sha256"] != value["review_sha256"]
        assert len(value["source_inputs"]) == 3
        assert value["reviewer"] == slot and value["case_id"] == case
        assert value["save_acceptance"] == fixture["saved"][name]
        assert value["yaml"]["path"].endswith(name + "-retained-review/review.yaml")
    assert result[("reviewer-a", "first-43")]["runtime_sha256"] != result[
        ("reviewer-b", "first-43")]["runtime_sha256"]
    assert all(not Path(value["root"]).exists() for value in fixture["roots"].values())


@pytest.mark.parametrize("mutation", [
    {"whole": lambda d: d["cases"].pop()},
    {"whole": lambda d: d["cases"].append(d["cases"][0])},
    {"whole": lambda d: d["cases"][0].update(case_id="unexpected")},
    {"whole": lambda d: d["cases"][1].update(case_id=d["cases"][0]["case_id"])},
    {"case": lambda d: d["binding"]["reviewer"].update(slot="reviewer-b")},
    {"case": lambda d: d["binding"].update(case_id="fresh-47")},
    {"case": lambda d: d["state"].update(root="/different-original")},
    {"save": lambda d: d.update(root="/different-original")},
    {"artifact": lambda d: d.update(repository="Different/Repository")},
    {"artifact": lambda d: d.update(git_revision="b" * 40)},
    {"artifact": lambda d: d.update(source_git_revision="b" * 40)},
    {"artifact": lambda d: d.update(review_id="cross-bound")},
    {"artifact": lambda d: d["actual_canonical_sha256"].update(review="f" * 64)},
    {"artifact": lambda d: d["canonical_hashes"].update(review="f" * 64)},
    {"pairs": lambda rows: rows[0].update(yaml_sha256="f" * 64)},
    {"pairs": lambda rows: rows.append(rows[0])},
])
def test_missing_extra_cross_bound_and_pair_mapping_refused(build, mutation):
    with pytest.raises((ValueError, KeyError)):
        derive(build(mutation))


def test_source_hash_mismatch_rejected(build):
    fixture = build({"case": lambda d: d["source_inputs"].update({"protocol.json": "f" * 64})})
    with pytest.raises(ValueError, match="source tuple"):
        derive(fixture)


def test_intent_canonical_digest_mismatch_rejected(build):
    fixture = build({"case": lambda d: d["intent"].update(review_sha256="f" * 64)})
    with pytest.raises(ValueError, match="canonical digests"):
        derive(fixture)


def test_pin_drift_rejected_before_any_output(build):
    fixture = build()
    path = Path(fixture["saved"]["reviewer-a-first-43"]["path"])
    path.write_bytes(path.read_bytes().replace(b'"accepted": true', b'"accepted": null'))
    with pytest.raises(ValueError, match="metadata"):
        derive(fixture)
    assert not fixture["output"].exists()

def test_symlink_and_fifo_metadata_refused(build):
    fixture = build()
    target = fixture["root"] / "fifo"
    os.mkfifo(target)
    fake = {"path": str(target), "sha256": sha(b""), "bytes": 0}
    with pytest.raises(ValueError, match="regular"):
        MODULE.read_bytes(fake)
    link = fixture["root"] / "request-link"
    link.symlink_to(fixture["pin"]["path"])
    with pytest.raises(ValueError, match="regular"):
        MODULE.read_bytes({**fixture["pin"], "path": str(link)})


def test_duplicate_json_keys_rejected(build):
    fixture = build()
    raw = b'{"metadata_root":"one","metadata_root":"two"}'
    request = put(fixture["root"] / "duplicate.json", raw)
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        MODULE.produce(request, source_sha(), fixture["output"])


def test_exclusive_output_and_readback(build):
    fixture = build()
    completion_pin = MODULE.produce(fixture["pin"], source_sha(), fixture["output"])
    completion = json.loads(MODULE.read_bytes(completion_pin))
    assert completion["case_count"] == 20
    assert completion["native_CHECK"] == completion["native_SAVE"] == 0
    assert completion["current_owner_state"] is None
    assert completion["binding_map_acceptance"] is None
    mapping = json.loads(MODULE.read_bytes(completion["binding_map"]))
    assert mapping["schema"] == MODULE.MAP_SCHEMA
    assert len(mapping["entries"]) == 20
    for entry in mapping["entries"]:
        value = json.loads(MODULE.read_bytes(entry["case"]))
        assert entry["selection"] == [value["reviewer"], value["case_id"]]
    before = {p.name: p.read_bytes() for p in fixture["output"].iterdir()}
    with pytest.raises(FileExistsError):
        MODULE.produce(fixture["pin"], source_sha(), fixture["output"])
    assert before == {p.name: p.read_bytes() for p in fixture["output"].iterdir()}


def test_partial_failure_preserved(build, monkeypatch):
    fixture = build()
    old = MODULE.exclusive
    def fail_second(path, value):
        if path.name == "reviewer-a-first-28.json":
            raise OSError("injected output failure")
        return old(path, value)
    monkeypatch.setattr(MODULE, "exclusive", fail_second)
    with pytest.raises(OSError, match="injected"):
        MODULE.produce(fixture["pin"], source_sha(), fixture["output"])
    assert (fixture["output"] / "reviewer-a-first-01.json").is_file()
    failure = json.loads((fixture["output"] / "FAILURE.json").read_bytes())
    assert failure["partial_outputs_preserved"] is True
    assert not (fixture["output"] / "COMPLETION.json").exists()


def test_wrong_producer_and_output_escape_refused(build):
    fixture = build()
    with pytest.raises(ValueError, match="Stable pinned"):
        MODULE.produce(fixture["pin"], "0" * 64, fixture["output"])
    with pytest.raises(ValueError, match="output confinement"):
        MODULE.produce(fixture["pin"], source_sha(), fixture["root"].parent / "outside")
    assert not fixture["output"].exists()
