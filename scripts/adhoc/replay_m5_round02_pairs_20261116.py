#!/usr/bin/env python3
"""Inventory/replay the fixed twenty canonical pairs without authoring ratings.

Config: package_sha256, manifest, runtime_git_revision, reviewers keyed a/b with
root, matrix and canonical_identity; entries has reviewer/case_id/input/proofs/
review for every original case (null paths retain missing outputs). Python is
optional per reviewer and defaults to its root/.venv/bin/python.
round_id defaults to the historical round02 identifier; later rounds must supply
their exact frozen manifest/matrix identifier. The transport schema name remains
v1 for compatibility; receipts also record the selected scientific round.
Run canary for one saved fresh-47, inspect check-canary, then batch with the same
config and canary directory. All outputs are exclusive private metadata/receipts;
input reviews, matrices, proofs and sources are read-only. No scientific pass.
For failed rounds, input-canary/input-batch replay authored drafts through the
production validate command. This separate path never satisfies canonical gates.

Evidence adaptation is mechanical: an exact proof input path+SHA must name a
frozen manifest file. Its declared source IDs are intersected with the initial
axis's evidence IDs. A valid explicit manifest_evidence_id or matching canonical
ID selects that identity; otherwise exactly one candidate is required. Multiple
quotation proofs may map to one source. Ambiguous or unmapped links fail parity,
without invalidating a separately successful production pair replay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import calibration_round_20261116 as rounds
from kg_microbe_reviews import load_document

SCHEMA = "edgemech-round02-canonical-replay/v1"
DEFAULT_ROUND = "m5-calibration-20261116-round02"
ROOT = Path(__file__).absolute().parents[2]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def write(path, value=None, raw=None):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = encoded(value) if raw is None else raw
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    require(path.read_bytes() == data, "Persisted replay artifact differs")
    return {"path": str(path.absolute()), "sha256": sha(data)}


def pin(root, relative):
    path = rounds.safe(root, relative)
    raw = path.read_bytes()
    return raw, {"root": str(root), "path": relative, "sha256": sha(raw), "bytes": len(raw)}


def command(root, argv, out):
    """Fixed argv only; raw command output remains private, metadata contains hashes."""
    result = subprocess.run(argv, cwd=root, capture_output=True, check=False,
                            env={**os.environ, "PYTHONPATH": str(root / "src"),
                                 "PYTHONDONTWRITEBYTECODE": "1"})
    stdout = write(out / "stdout.log", raw=result.stdout)
    stderr = write(out / "stderr.log", raw=result.stderr)
    receipt = {"argv": argv, "cwd": str(root), "exit_code": result.returncode,
               "stdout": stdout, "stderr": stderr}
    receipt_pin = write(out / "command.json", receipt)
    return {**receipt, "receipt": receipt_pin}, result.stdout


def expected_entries(config):
    _, cohort = rounds.baseline(ROOT)
    cases = {c["case_id"]: c for c in cohort["cases"]}
    require(set(config["reviewers"]) == {"reviewer-a", "reviewer-b"}, "Two expected reviewers required")
    entries = config["entries"]
    keys = [(e["reviewer"], e["case_id"]) for e in entries]
    expected = {(r, c) for r in config["reviewers"] for c in cases}
    require(len(keys) == 20 and len(set(keys)) == 20 and set(keys) == expected,
            "Exactly twenty original reviewer/case entries required, including missing/failed outputs")
    require(all(set(e) >= {"reviewer", "case_id", "input", "proofs", "review"} for e in entries),
            "Each expected entry must declare input/proofs/review, using null for missing paths")
    roots = [str(Path(r["root"]).resolve()) for r in config["reviewers"].values()]
    require(len(set(roots)) == 2, "Reviewers must retain separate original clone roots")
    require(len({r.get("canonical_identity") for r in config["reviewers"].values()}) == 2,
            "Expected canonical reviewer identities must be distinct")
    return cases, sorted(entries, key=lambda e: (e["reviewer"], e["case_id"]))


def duplicates(config, entries):
    """Do not remove duplicates from the twenty-unit denominator; flag each collision."""
    by_path = {}
    for e in entries:
        if e["review"]:
            root = Path(config["reviewers"][e["reviewer"]]["root"]).resolve()
            path = (root / e["review"]).resolve()
            by_path.setdefault(str(path), []).append((e["reviewer"], e["case_id"]))
    return {key for keys in by_path.values() if len(keys) > 1 for key in keys}


def verify_frozen_inputs(root, manifest):
    """Replay coordinator-side hashes before executing any code from the clone."""
    paths = [item["path"] for item in manifest["files"]]
    require(len(paths) == len(set(paths)), "Repeated frozen input path")
    for item in manifest["files"]:
        _, actual = pin(root, item["path"])
        require(actual["sha256"] == item["sha256"], "Frozen clone input changed before execution")
    return len(paths)


def context(config, rid, out):
    settings = config["reviewers"][rid]
    root = Path(settings["root"]).absolute()
    require(root.resolve() == root and root.is_dir(), "Original clone root must be canonical")
    python = settings.get("python", str(root / ".venv/bin/python"))
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip()
    require(revision == config["runtime_git_revision"], "Original clone runtime revision differs")
    raw, manifest_pin = pin(root, config["manifest"])
    require(manifest_pin["sha256"] == config["package_sha256"], "Scientific package hash differs")
    manifest = json.loads(raw)
    frozen_input_count = verify_frozen_inputs(root, manifest)
    check, _ = command(root, [python, "-B", "scripts/adhoc/calibration_round_20261116.py", "verify",
                             "--manifest", config["manifest"]], out / "manifest-check")
    require(check["exit_code"] == 0, "Original clone manifest replay failed")
    for item in manifest["files"]:
        if item.get("role") == "proof_adapter":
            require(sha((ROOT / item["path"]).read_bytes()) == item["sha256"],
                    "Coordinator proof adapter differs from frozen runtime")
    helper = "scripts/adhoc/calibration_round_20261116.py"
    helper_pin = next(p for p in manifest["files"] if p["path"] == helper)
    require(sha((ROOT / helper).read_bytes()) == helper_pin["sha256"],
            "Coordinator matrix validator differs from frozen clone validator")
    matrix, labels = rounds.sealed_matrix(root, config["manifest"], settings["matrix"])
    require(matrix["reviewer"]["id"] == rid, "Sealed reviewer identity differs")
    expected_round = config.get("round_id", DEFAULT_ROUND)
    rounds.text(expected_round, "expected scientific round")
    require(matrix["round_id"] == manifest["round_id"] == expected_round, "Wrong scientific round")
    require(settings.get("canonical_identity"), "Expected canonical reviewer identity missing")
    matrix_raw, matrix_pin = pin(root, settings["matrix"])
    receipt_raw, receipt_pin = pin(root, settings["matrix"] + ".receipt.json")
    receipt = json.loads(receipt_raw)
    meta = {"reviewer": rid, "round_id": expected_round, "manifest": manifest_pin, "matrix": matrix_pin,
            "matrix_receipt": receipt_pin, "original_seal_time": receipt["saved_at"],
            "runtime_git_revision": revision, "matrix_sha256": sha(matrix_raw),
            "frozen_inputs_verified_before_clone_execution": frozen_input_count,
            "manifest_command": check, "status": "passed"}
    write(out / "context.json", meta)
    return {"root": root, "python": python, "matrix": matrix, "labels": labels,
            "manifest": manifest, "meta": meta, "settings": settings}


def evidence_mapping(evidence_ids, sidecar, manifest, initial_ids):
    files = {(p["path"], p["sha256"]): set(p.get("evidence_ids", []))
             for p in manifest.get("files", [])}
    proofs = {}
    for proof in sidecar.get("proofs", []):
        proofs.setdefault(proof.get("evidence_id"), []).append(proof)
    mapped, failures = set(), []
    for eid in evidence_ids:
        candidates = proofs.get(eid, [])
        if len(candidates) != 1:
            failures.append("missing_or_duplicate_proof")
            continue
        proof = candidates[0]
        raw_pin = proof.get("input", {})
        source_ids = files.get((raw_pin.get("path"), raw_pin.get("sha256")), set())
        choices = source_ids & set(initial_ids)
        explicit = proof.get("manifest_evidence_id")
        if explicit is not None:
            if explicit not in choices:
                failures.append("explicit_source_id_unbound")
                continue
            mapped.add(explicit)
        elif eid in choices:
            mapped.add(eid)
        elif len(choices) == 1:
            mapped.update(choices)
        else:
            failures.append("ambiguous_source_ids" if choices else "unmapped_source_input")
    return mapped, failures


def assessment_parity(authored, saved, matrix_case, sidecar, manifest=None):
    errors = []
    if authored != saved:
        errors.append("authored_saved_document")
    for field in ("assessments", "targets", "completion", "verdict", "review_id", "reviewer",
                  "evidence", "checks", "findings", "actions"):
        if authored.get(field) != saved.get(field):
            errors.append("authored_saved_" + field)
    matrix_axes = {a["axis"]: a for a in matrix_case["assessments"]}
    seen = set()
    for assessment in saved.get("assessments", []):
        dimensions = {d["name"]: d["value"] for d in assessment.get("dimensions", [])}
        axis = dimensions.get("axis")
        if axis not in matrix_axes or axis in seen:
            errors.append("canonical_axis_missing_unknown_or_duplicate")
            continue
        seen.add(axis)
        initial = matrix_axes[axis]
        for name in ("category", "scope"):
            if dimensions.get(name) != initial[name]:
                errors.append("matrix_" + axis + "_" + name)
        for name, value in initial["dimensions"].items():
            if dimensions.get(name) != value:
                label = name if name in rounds.DETAILS[axis] else "extra_" + sha(name.encode())
                errors.append("matrix_" + axis + "_dimension_" + label)
        mapped, mapping_errors = evidence_mapping(assessment.get("evidence_ids", []), sidecar,
                                                  manifest or {}, initial["evidence_ids"])
        errors.extend("matrix_" + axis + "_evidence_" + error for error in mapping_errors)
        if mapped != set(initial["evidence_ids"]):
            errors.append("matrix_" + axis + "_evidence_bindings")
        if assessment.get("assertion_basis", "independent") != initial.get("assertion_basis", "independent"):
            errors.append("matrix_" + axis + "_assertion_basis")
        current_report, initial_report = assessment.get("report_witnesses"), initial.get("report_witnesses")
        if (current_report is None) != (initial_report is None):
            errors.append("matrix_" + axis + "_report_witnesses")
        elif current_report is not None and initial_report is not None:
            if current_report.get("scope") != initial_report.get("scope"):
                errors.append("matrix_" + axis + "_report_scope")
            for group in ("source_instance_evidence_ids", "identity_evidence_ids", "definition_evidence_ids"):
                group_mapped, group_errors = evidence_mapping(current_report.get(group, []), sidecar,
                                                               manifest or {}, initial_report.get(group, []))
                if group_errors or group_mapped != set(initial_report.get(group, [])):
                    errors.append("matrix_" + axis + "_report_" + group)
    if seen != set(rounds.CATEGORIES):
        errors.append("canonical_six_axes_incomplete")
    return errors


def rationale_diagnostics(saved, matrix_case):
    """Text differences are evidence for adjudication, never automatic semantic verdicts."""
    canonical = {}
    for item in saved.get("assessments", []):
        dims = {d["name"]: d["value"] for d in item.get("dimensions", [])}
        canonical[dims.get("axis")] = item.get("summary")
    result = []
    for initial in matrix_case["assessments"]:
        axis = initial["axis"]
        rationale, summary_text = initial.get("rationale"), canonical.get(axis)
        available = isinstance(rationale, str) and isinstance(summary_text, str)
        result.append({"axis": axis,
                       "matrix_rationale_sha256": sha(rationale.encode()) if isinstance(rationale, str) else None,
                       "canonical_summary_sha256": sha(summary_text.encode()) if isinstance(summary_text, str) else None,
                       "literal_text_equal": rationale == summary_text if available else None,
                       "semantic_equivalence": "not_assessed_by_replay"})
    return result


def proof_inventory(root, authored, saved, sidecar, canonical_passed):
    """Union every known cited/provided proof; absent sidecars never shrink coverage."""
    evidence_ids = {e["evidence_id"] for review in (authored, saved) if review
                    for e in review.get("evidence", [])}
    by_id = {}
    for proof in (sidecar or {}).get("proofs", []):
        by_id.setdefault(proof.get("evidence_id"), []).append(proof)
    ids = evidence_ids | set(by_id)
    rows, input_pins = [], []
    for eid in sorted(ids, key=str):
        entries = by_id.get(eid, [])
        row = {"evidence_id_sha256": sha(str(eid).encode()), "cited": eid in evidence_ids,
               "proof_count": len(entries), "proof_sha256": sha(encoded(entries)),
               "status": "missing_proof" if not entries else "duplicate_proof" if len(entries) > 1
               else "pending_canonical_check"}
        if len(entries) == 1:
            try:
                raw, raw_pin = pin(root, entries[0]["input"]["path"])
                input_pins.append(raw_pin)
                row["raw_input"] = raw_pin
                row["status"] = ("raw_hash_mismatch" if sha(raw) != entries[0]["input"]["sha256"] else
                                 "passed" if canonical_passed else "canonical_check_failed_or_unavailable")
            except (OSError, ValueError, KeyError, TypeError):
                row["status"] = "raw_input_missing_or_invalid"
        rows.append(row)
    return rows, input_pins, (authored is None and saved is None) or sidecar is None



def isolated_proofs(root, authored, sidecar, packet_path, out):
    """Replay every original proof independently; never validate a modified review.

    The production evidence replay function receives a labeled, in-memory
    one-proof projection solely to prevent an earlier failure hiding later
    evidence. Whole-document validation, aggregate budgets and canonical saves
    remain separate. No projection is persisted as a review or used for scoring.
    """
    sys.path.insert(0, str(ROOT / "src"))
    from edgemech.occurrence_packet import validate_packet
    from edgemech.occurrence_review import _replay_evidence
    from edgemech.pins import check_contracts

    check_contracts()
    packet = load_document(pin(root, packet_path)[0])
    validate_packet(packet, root=root)
    inputs = {item["path"]: item["sha256"] for item in authored["source"]["inputs"]}
    evidence, proofs = {}, {}
    for item in authored["evidence"]:
        evidence.setdefault(item["evidence_id"], []).append(item)
    for item in sidecar["proofs"]:
        proofs.setdefault(item["evidence_id"], []).append(item)
    results = {}
    for eid in sorted(evidence.keys() | proofs.keys()):
        row = {"evidence_id_sha256": sha(eid.encode()), "status": "failed",
               "evidence_entries": len(evidence.get(eid, [])), "proof_entries": len(proofs.get(eid, []))}
        try:
            require(row["evidence_entries"] == row["proof_entries"] == 1,
                    "Every isolated proof needs exactly one original evidence item and proof")
            projected_review = {**authored, "evidence": evidence[eid]}
            projected_sidecar = {**sidecar, "proofs": proofs[eid]}
            replay = _replay_evidence(root, projected_review, packet_path, packet, projected_sidecar, inputs)
            require(set(replay) == {eid}, "Isolated replay omitted its expected proof")
            row["status"] = "passed"
        except Exception as error:
            private = write(out / (sha(eid.encode()) + "-error.json"), {
                "error_type": type(error).__name__, "message": str(error)})
            row["failure"] = private
        results[row["evidence_id_sha256"]] = row
    receipt = {"scope": "Isolated production evidence replay only; original whole-input validation and canonical persistence remain separate",
               "rows": list(results.values()), "expected": len(results),
               "passed": sum(r["status"] == "passed" for r in results.values())}
    return results, write(out / "receipt.json", receipt)


def unit(config, spec, ctx, original, out, path_duplicate=False, input_mode=False):
    root = ctx["root"]
    result = {"reviewer": spec["reviewer"], "case_id": spec["case_id"],
              "occurrence_id": original["occurrence_id"], "status": "failed", "errors": [],
              "canonical_pair_replayed": False, "proofs": [], "input_pins": [],
              "unknown_proof_denominator": True,
              "unit_scope": "Local pair checks; cross-pair review-ID uniqueness is checked in final receipt"}
    if path_duplicate:
        result["errors"].append("duplicate_canonical_path")
    documents = {}
    for field in ("input", "proofs", "review"):
        relative = spec[field]
        if relative is None:
            result["errors"].append("missing_" + field + "_path")
            documents[field] = None
            continue
        try:
            raw, entry_pin = pin(root, relative)
            result["input_pins"].append(entry_pin)
            documents[field] = load_document(raw) if field in {"input", "review"} else json.loads(raw)
        except (OSError, ValueError, KeyError, TypeError):
            documents[field] = None
            result["errors"].append("missing_or_invalid_" + field)
    authored, sidecar, saved = (documents[k] for k in ("input", "proofs", "review"))
    packet_path = next(c["packet_path"] for c in ctx["manifest"]["cases"] if c["case_id"] == spec["case_id"])
    _, packet_pin = pin(root, packet_path)
    result["input_pins"].append(packet_pin)
    if saved is not None:
        result["review_id_sha256"] = sha(str(saved.get("review_id")).encode())
        expected = ctx["matrix"]["reviewer"]
        if (saved.get("reviewer", {}).get("identity") != ctx["settings"]["canonical_identity"] or
                saved.get("reviewer", {}).get("model") != expected["model"]):
            result["errors"].append("canonical_reviewer_identity_or_model")
        if sidecar and "identity" in sidecar and any(
            sidecar["identity"].get(k) != expected[k] for k in ("id", "model", "session_id")
        ):
            result["errors"].append("proof_reviewer_session_identity")
        markdown = str(Path(spec["review"]).with_name("review.md"))
        try:
            raw, markdown_pin = pin(root, markdown)
            require(bool(raw), "Empty canonical Markdown")
            result["input_pins"].append(markdown_pin)
        except (OSError, ValueError):
            result["errors"].append("missing_or_empty_markdown")
    if not input_mode and sidecar is not None and spec["review"] and spec["proofs"]:
        check, stdout = command(root, [ctx["python"], "-B", "-m", "edgemech.occurrence_review", "check",
                                       "--review", spec["review"], "--packet", packet_path,
                                       "--proofs", spec["proofs"]], out / "canonical-check")
        result["canonical_command"] = check
        if check["exit_code"] == 0:
            checked = json.loads(stdout)
            result["canonical_pair_replayed"] = checked["occurrence_id"] == original["occurrence_id"]
            result["verified_evidence"] = checked["verified_evidence"]
            result["verified_quotes"] = checked["verified_quotes"]
        if not result["canonical_pair_replayed"]:
            result["errors"].append("canonical_production_check_failed")
    if authored is not None and saved is not None and sidecar is not None:
        matrix_case = next(c for c in ctx["matrix"]["cases"] if c["case_id"] == spec["case_id"])
        parity_errors = assessment_parity(authored, saved, matrix_case, sidecar, ctx["manifest"])
        result["adaptation_parity"] = {"status": "failed" if parity_errors else "passed",
                                       "errors": parity_errors,
                                       "scope": "Exact canonical input/save and matrix category/scope/details/source-ID binding; matrix rationale paraphrase needs adjudication"}
        result["rationale_diagnostics"] = rationale_diagnostics(saved, matrix_case)
        result["authored_saved_document_equal"] = authored == saved
        result["errors"].extend(parity_errors)
    else:
        result["errors"].append("authored_saved_matrix_parity_unavailable")
        result["adaptation_parity"] = {"status": "unavailable"}
    input_passed = False
    if input_mode and authored is not None and sidecar is not None:
        result["review_id_sha256"] = sha(str(authored.get("review_id")).encode())
        expected = ctx["matrix"]["reviewer"]
        if (authored.get("reviewer", {}).get("identity") != ctx["settings"]["canonical_identity"] or
                authored.get("reviewer", {}).get("model") != expected["model"]):
            result["errors"].append("authored_reviewer_identity_or_model")
        check, stdout = command(root, [ctx["python"], "-B", "-m", "edgemech.occurrence_review", "validate",
                                       "--review", spec["input"], "--packet", packet_path,
                                       "--proofs", spec["proofs"]], out / "input-validation")
        result["input_validation_command"] = check
        if check["exit_code"] == 0:
            checked = json.loads(stdout)
            input_passed = checked["occurrence_id"] == original["occurrence_id"]
            result["verified_evidence"] = checked["verified_evidence"]
            result["verified_quotes"] = checked["verified_quotes"]
        result["input_validation_passed"] = input_passed
        if not input_passed:
            result["errors"].append("authored_input_production_validation_failed")
        matrix_case = next(c for c in ctx["matrix"]["cases"] if c["case_id"] == spec["case_id"])
        errors = assessment_parity(authored, authored, matrix_case, sidecar, ctx["manifest"])
        result["draft_matrix_adaptation"] = {"status": "failed" if errors else "passed", "errors": errors,
                                             "scope": "Authored draft only; no saved-byte parity asserted"}
        result["rationale_diagnostics"] = rationale_diagnostics(authored, matrix_case)
        result["errors"].extend(errors)
    proofs, raw_pins, unknown = proof_inventory(root, authored, saved, sidecar,
                                              input_passed if input_mode else result["canonical_pair_replayed"])
    if input_mode and authored is not None and sidecar is not None:
        try:
            isolated, receipt = isolated_proofs(root, authored, sidecar, packet_path, out / "isolated-proofs")
            result["isolated_proof_receipt"] = receipt
            for row in proofs:
                isolated_row = isolated[row["evidence_id_sha256"]]
                row["whole_input_validation_passed"] = input_passed
                row["isolated_proof_replay"] = isolated_row
                if isolated_row["status"] == "passed" and row["status"] in {
                        "passed", "canonical_check_failed_or_unavailable"}:
                    row["status"] = "passed_isolated_proof"
                else:
                    row["status"] = "failed_isolated_proof"
        except Exception as error:
            result["isolated_proof_failure"] = write(out / "isolated-proof-prerequisite-error.json", {
                "error_type": type(error).__name__, "message": str(error)})
            for row in proofs:
                row["status"] = "isolated_proof_prerequisite_failed"

    result["proofs"], result["unknown_proof_denominator"] = proofs, unknown
    result["input_pins"].extend(raw_pins)
    if unknown or any(p["status"] not in {"passed", "passed_isolated_proof"} for p in proofs):
        result["errors"].append("proof_integrity_incomplete")
    if not result["errors"] and result["canonical_pair_replayed"]:
        result["status"] = "passed"
    write(out / "unit.json", result)
    return result


def summary(rows, mode):
    ids = {}
    for row in rows:
        if row.get("review_id_sha256"):
            ids.setdefault(row["review_id_sha256"], []).append(row)
    for group in ids.values():
        if len(group) > 1:
            for row in group:
                row["errors"].append("duplicate_review_id")
                row["status"] = "failed"
    proof_rows = [p for r in rows for p in r["proofs"]]
    return {"expected_pairs": 20 if mode in {"batch", "input-batch"} else 1, "entries_retained": len(rows),
            "canonical_pairs_replayed": sum(r["canonical_pair_replayed"] for r in rows),
            "all_parity_and_integrity_passed_pairs": sum(r["status"] == "passed" for r in rows),
            "known_expected_proof_items": len(proof_rows),
            "provided_proof_declarations": sum(p["proof_count"] for p in proof_rows),
            "passed_proof_items": sum(p["status"] in {"passed", "passed_isolated_proof"} for p in proof_rows),
            "authored_inputs_production_validated": sum(r.get("input_validation_passed", False) for r in rows),
            "canonical_persistence_gate_passed": len(rows) == 20 and all(r["canonical_pair_replayed"] for r in rows),
            "entries_with_unknown_proof_denominator": sum(r["unknown_proof_denominator"] for r in rows),
            "entries_with_nonidentical_matrix_rationale": sum(
                any(d["literal_text_equal"] is not True for d in r.get("rationale_diagnostics", []))
                for r in rows),
            "technical_integrity_complete": len(rows) == (20 if mode in {"batch", "input-batch"} else 1)
            and all(r["status"] == "passed" for r in rows),
            "scientific_calibration_pass": False}


def check_canary(directory, config, input_mode=False):
    receipt = json.loads((directory / "receipt.json").read_text())
    require(receipt["mode"] == ("input-canary" if input_mode else "canary") and receipt["helper_sha256"] == sha(Path(__file__).read_bytes())
            and receipt["config_sha256"] == sha(encoded(config)), "Canary runtime/configuration changed")
    require(len(receipt["rows"]) == 1 and receipt["rows"][0]["case_id"] == "fresh-47",
            "Canary must retain exactly one fresh-47 unit")
    if input_mode:
        require(receipt["rows"][0].get("input_validation_passed") and
                not receipt["rows"][0]["unknown_proof_denominator"] and
                all(p["status"] == "passed_isolated_proof" for p in receipt["rows"][0]["proofs"]),
                "Input canary did not replay all authored evidence")
    else:
        require(receipt["summary"]["technical_integrity_complete"], "Canary did not verify one fresh-47 pair")
    require(not directory.is_symlink() and not any(p.is_symlink() for p in directory.rglob("*")),
            "Canary artifact path became a symlink")
    expected_artifacts = {item["path"] for item in receipt["artifact_pins"]}
    actual_artifacts = {str(path.absolute()) for path in directory.rglob("*") if path.is_file()
                        and path != directory / "receipt.json"}
    require(actual_artifacts == expected_artifacts, "Canary persisted artifact inventory changed")
    for artifact in receipt["artifact_pins"]:
        require(sha(Path(artifact["path"]).read_bytes()) == artifact["sha256"],
                "Canary persisted command/unit artifact changed")
    check = receipt["rows"][0].get("input_validation_command" if input_mode else "canonical_command")
    require(check and check["exit_code"] == 0, "Canary lacks successful production check")
    checked = json.loads(Path(check["stdout"]["path"]).read_bytes())
    require(checked["occurrence_id"] == receipt["rows"][0]["occurrence_id"],
            "Canary production receipt occurrence differs")
    for item in receipt["rows"][0]["input_pins"]:
        _, current = pin(Path(item["root"]), item["path"])
        require(current == item, "Canary original input changed")
    for context_meta in receipt["contexts"].values():
        for key in ("manifest", "matrix", "matrix_receipt"):
            item = context_meta[key]
            _, current = pin(Path(item["root"]), item["path"])
            require(current == item, "Canary seal or manifest changed")
    return receipt


def run(config, output, mode, reviewer="reviewer-a", canary=None):
    cases, entries = expected_entries(config)
    require(not output.exists() and ".temp" in output.absolute().parts, "Use a new private output directory")
    require(not any(p.is_symlink() for p in (output, *output.absolute().parents)),
            "Output path must not traverse a symlink")
    input_mode = mode in {"input-canary", "input-batch"}
    if mode in {"batch", "input-batch"}:
        require(canary is not None, "Batch requires the inspected persisted canary")
        check_canary(canary, config, input_mode=input_mode)
    else:
        entries = [e for e in entries if e["case_id"] == "fresh-47" and e["reviewer"] == reviewer]
        require(len(entries) == 1, "Exactly one fresh-47 canary required")
    output.mkdir(mode=0o700, parents=True)
    contexts, context_errors, rows = {}, {}, []
    for rid in sorted({e["reviewer"] for e in entries}):
        try:
            contexts[rid] = context(config, rid, output / rid / "context")
        except Exception as error:
            private = write(output / rid / "context-error.json", {
                "error_type": type(error).__name__, "message": str(error)})
            context_errors[rid] = private
    duplicate_paths = duplicates(config, entries)
    for spec in entries:
        out = output / spec["reviewer"] / spec["case_id"]
        try:
            require(spec["reviewer"] in contexts, "Original manifest/matrix prerequisite failed")
            row = unit(config, spec, contexts[spec["reviewer"]], cases[spec["case_id"]], out,
                       (spec["reviewer"], spec["case_id"]) in duplicate_paths, input_mode=input_mode)
        except Exception as error:
            private = write(out / "error.json", {"error_type": type(error).__name__, "message": str(error)})
            row = {"reviewer": spec["reviewer"], "case_id": spec["case_id"], "status": "failed",
                   "occurrence_id": cases[spec["case_id"]]["occurrence_id"],
                   "canonical_pair_replayed": False, "errors": ["unit_or_prerequisite_failed"],
                   "private_failure_receipt": private, "proofs": [], "input_pins": [],
                   "unknown_proof_denominator": True}
        rows.append(row)
    totals = summary(rows, mode)
    if len(contexts) == 2 and len({c["matrix"]["reviewer"]["session_id"] for c in contexts.values()}) != 2:
        totals["technical_integrity_complete"] = False
        totals["reviewer_session_error"] = "two_labels_share_session"
    for row in rows:
        for item in row["input_pins"]:
            try:
                _, current = pin(Path(item["root"]), item["path"])
                require(current == item, "Read-only input changed during replay")
            except (OSError, ValueError):
                row["errors"].append("input_changed_during_replay")
                row["status"] = "failed"
                totals["technical_integrity_complete"] = False
    totals["all_parity_and_integrity_passed_pairs"] = sum(r["status"] == "passed" for r in rows)
    artifacts = [{"path": str(path.absolute()), "sha256": sha(path.read_bytes())}
                 for path in sorted(output.rglob("*")) if path.is_file()]
    receipt = {"schema": SCHEMA, "mode": mode, "round_id": config.get("round_id", DEFAULT_ROUND),
               "helper_sha256": sha(Path(__file__).read_bytes()),
               "artifact_pins": artifacts,
               "config_sha256": sha(encoded(config)), "package_sha256": config["package_sha256"],
               "contexts": {rid: ctx["meta"] for rid, ctx in contexts.items()},
               "context_errors": context_errors, "rows": rows, "summary": totals,
               "scope": "Technical pair/proof/parity replay only; no new ratings or semantic approval."}
    write(output / "receipt.json", receipt)
    return receipt


# Fixed-profile v4 successor, 2026-12-01, issues220/228/267.
# Legacy functions and schemas above remain unchanged.
V4_CONFIG = "edgemech-v4-original-pair-config/v1"
V4_RECEIPT = "edgemech-v4-original-pair-replay/v1"
V4_HELPER = "scripts/adhoc/replay_m5_round02_pairs_20261116.py"

# Prospective fixed-profile integration, 2026-12-01, issues 220/228/267.
# Expected raw config/action pins originate with the separately reviewed caller.
# This consumer does not issue authority, select evidence, SAVE or score reviews.


def _v4_external(value):
    """Read an externally pinned absolute record through the existing Reader."""
    import seal_m5_round03_initial_20261116 as initial

    initial.binding.closed(value, {"path", "sha256"}, "external record pin")
    path = Path(value["path"])
    require(path.is_absolute() and ".." not in path.parts
            and str(path.resolve()) == value["path"], "Exact external path required")
    reader = initial.binding.Reader(path.parent)
    raw = reader.raw({"path": path.name, "sha256": value["sha256"]})
    return raw


def _v4_config(root, config_pin):
    import seal_m5_round03_initial_20261116 as initial

    reader = initial.binding.Reader(root)
    config = initial.binding.closed(reader.json(config_pin), {
        "schema", "review_profile", "manifest", "selector", "consumer_sha256",
        "reviewers", "entries",
    }, "v4 pair configuration")
    require(config["schema"] == V4_CONFIG
            and config["review_profile"] == initial.binding.local.adapter.PROFILE,
            "Unknown v4 pair profile")
    initial.binding.local._hash(config["consumer_sha256"])
    require(config["consumer_sha256"] == sha(Path(__file__).read_bytes()),
            "Pair consumer differs from external config")
    initial.binding.pin(config["selector"])
    manifest = reader.json(config["manifest"])
    rounds.verify(reader.root, config["manifest"]["path"])
    frozen = {item["path"]: item for item in manifest["files"]}
    require(V4_HELPER in frozen
            and frozen[V4_HELPER]["sha256"] == config["consumer_sha256"],
            "Pair consumer is not frozen")
    cases = {item["case_id"]: item for item in manifest["cases"]}
    require(len(cases) == len(manifest["cases"]) == 10 and "fresh-47" in cases,
            "Original complete ten cases including fresh-47 required")
    initial.binding.closed(config["reviewers"], {"reviewer-a", "reviewer-b"},
                           "original pair reviewers")
    roots = []
    for settings in config["reviewers"].values():
        initial.binding.closed(settings, {"root", "python", "seal"}, "original pair reviewer")
        original_root = Path(settings["root"])
        require(original_root.is_absolute() and ".." not in original_root.parts
                and str(original_root.resolve()) == settings["root"] and original_root.is_dir(),
                "Exact original root required")
        require(settings["python"] == sys.executable, "Use the pinned current interpreter")
        initial.binding.pin(settings["seal"])
        roots.append(original_root)
    require(not roots[0].is_relative_to(roots[1]) and not roots[1].is_relative_to(roots[0]),
            "Original roots overlap")
    entries = config["entries"]
    require(type(entries) is list, "Pair entries must be a list")
    expected = {(slot, cid) for slot in config["reviewers"] for cid in cases}
    keys = []
    for entry in entries:
        initial.binding.closed(entry, {"reviewer", "case_id", "review", "markdown", "check_binding"},
                               "original v4 pair")
        keys.append((entry["reviewer"], entry["case_id"]))
        for key in ("review", "markdown"):
            if entry[key] is not None:
                initial.binding.pin(entry[key])
        if entry["check_binding"] is not None:
            control = initial.binding.closed(entry["check_binding"], {
                "registration", "expected_registration_sha256",
                "expected_anchors_sha256", "expected_runtime_sha256",
            }, "check-only action controls")
            initial.binding.pin(control["registration"])
            for key in ("expected_registration_sha256", "expected_anchors_sha256",
                        "expected_runtime_sha256"):
                initial.binding.local._hash(control[key])
    require(len(keys) == len(set(keys)) == 20 and set(keys) == expected,
            "Exactly twenty original pair slots required")
    reader.recheck()
    return reader, config, manifest, cases


def _v4_context(config, slot, manifest):
    """Replay the maintained original seal once; retain its complete input union."""
    import seal_m5_round03_initial_20261116 as initial

    settings = config["reviewers"][slot]
    root = Path(settings["root"])
    reader = initial.binding.Reader(root)
    require(reader.json(config["manifest"]) == manifest, "Original manifest differs")
    for item in manifest["files"]:
        reader.raw({key: item[key] for key in ("path", "sha256")})
    frozen = {item["path"]: item for item in manifest["files"]}
    for path, source in ((V4_HELPER, Path(__file__)),
                         (initial.HELPER, Path(initial.__file__)),
                         (initial.binding.HELPER, Path(initial.binding.__file__)),
                         ("src/edgemech/occurrence_profile.py", Path(initial.binding.local.__file__))):
        require(path in frozen and frozen[path]["sha256"] == sha(source.read_bytes()),
                "Loaded consumer is not the frozen original implementation")
    document = reader.json(settings["seal"])
    require(document["manifest"] == config["manifest"]
            and document["selector"] == config["selector"]
            and document["reviewer_slot"] == slot
            and document["review_profile"] == config["review_profile"],
            "Original seal selector/profile/slot differs")
    checked = initial.check_v4(root, seal_pin=settings["seal"])
    require(checked["status"] == "V4_INITIAL_SEAL_CHECKED_NOT_ADMITTED"
            and checked["cases"] == 10 and checked["authored_axes"] == 60
            and checked["native_admission"] is False and checked["scientific_approval"] is False
            and checked["calibration_credit"] == checked["production_credit"] == 0,
            "Unexpected original complete-ten check")
    actual, matrix, receipt_pin = initial._v4_outputs(root, settings["seal"])
    require(actual == document and checked["receipt"] == receipt_pin
            and checked["matrix"] == document["matrix"], "Original seal changed")
    reader.json(document["matrix"])
    reader.json(receipt_pin)
    for item in document["inputs"]:
        reader.raw(item)
    return {"root": root, "reader": reader, "document": document, "matrix": matrix,
            "checked": checked, "receipt": receipt_pin, "settings": settings}


def _v4_command(root, argv, out):
    """One fixed check CLI, existing installed shared, actual private streams."""
    import kg_microbe_governance

    target = Path(kg_microbe_governance.__file__).resolve().parent.parent
    env = {**os.environ, "PYTHONPATH": str(root / "src") + os.pathsep + str(target),
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1",
           "UV_OFFLINE": "1", "UV_PYTHON_DOWNLOADS": "never"}
    try:
        result = subprocess.run(argv, cwd=root, capture_output=True, check=False,
                                env=env, timeout=300)
        code, stdout, stderr, timed_out = result.returncode, result.stdout, result.stderr, False
    except subprocess.TimeoutExpired as error:
        code, stdout, stderr, timed_out = 124, error.stdout or b"", error.stderr or b"", True
    record = {"argv": argv, "cwd": str(root), "exit_code": code, "timed_out": timed_out,
              "stdout": write(out / "stdout.log", raw=stdout),
              "stderr": write(out / "stderr.log", raw=stderr)}
    record["receipt"] = write(out / "command.json", record)
    return record, stdout


def _v4_unit(config, entry, ctx, case, out):
    import seal_m5_round03_initial_20261116 as initial

    reader, root = ctx["reader"], ctx["root"]
    require(all(entry[key] is not None for key in ("review", "markdown", "check_binding")),
            "Missing original canonical pair or check controls")
    review_path = entry["review"]["path"]
    require(Path(review_path).name == "review.yaml"
            and entry["markdown"]["path"] == str(Path(review_path).with_name("review.md")),
            "Declared Markdown is not the canonical YAML sibling")
    saved = load_document(reader.raw(entry["review"]))
    reader.raw(entry["markdown"])
    matched = [item for item in ctx["document"]["validations"]
               if item["case_id"] == entry["case_id"]]
    require(len(matched) == 1, "Missing original sealed case")
    original = matched[0]
    late = reader.json(original["case_binding"])
    authored = reader.json(late["review"])
    require(initial.binding.digest(saved) == initial.binding.digest(authored),
            "Canonical whole review differs from sealed authorship")
    anchors = reader.json(late["anchors"])
    control = entry["check_binding"]
    registration = reader.json(control["registration"])
    require(registration["actions"] == ["check"] and registration["storage_authorization"] is None,
            "Pair replay requires separate check-only authorization")
    require(control["expected_anchors_sha256"] == late["anchors_sha256"],
            "Check controls change the original whole anchors")
    runtime_sha = initial.binding.digest(initial.binding.runtime_manifest()["local_actions"])
    require(control["expected_runtime_sha256"] == runtime_sha, "Check runtime differs")
    initial.binding.local._authorize(
        "check", root, authored, anchors, registration, control["expected_registration_sha256"],
        control["expected_anchors_sha256"], control["expected_runtime_sha256"])
    initial._v4_recheck(root, ctx["document"])
    reader.recheck()
    attempt = out / "check-attempt"
    argv = [ctx["settings"]["python"], "-B", "-m", "edgemech.occurrence_profile", "check",
            "--root", str(root), "--review", review_path, "--packet", late["packet"]["path"],
            "--proofs", late["proofs"]["path"], "--anchors", late["anchors"]["path"],
            "--registration", control["registration"]["path"], "--attempt-dir", str(attempt),
            "--expected-anchors-sha256", control["expected_anchors_sha256"],
            "--expected-registration-sha256", control["expected_registration_sha256"],
            "--expected-runtime-sha256", control["expected_runtime_sha256"]]
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt, stdout = _v4_command(root, argv, out / "command")
    require(receipt["exit_code"] == 0 and not receipt["timed_out"], "Actual canonical check failed")
    final = json.loads(stdout, object_pairs_hook=rounds.unique_object)
    require(final["profile"] == initial.binding.local.PROFILE
            and final["status"] == "LOCAL_ACTION_COMPLETED_NOT_ADMITTED"
            and final["action"] == "check" and final["review"] == review_path
            and final["v4_validation_calls_attempted"] == 1
            and final["shared_save_calls_attempted"] == 0 and final["postchecks"] == "MATCH"
            and final["native_admission"] is False and final["scientific_approval"] is False
            and type(final["calibration_credit"]) is int and final["calibration_credit"] == 0
            and type(final["production_credit"]) is int and final["production_credit"] == 0,
            "Unexpected actual check response")
    action_reader = initial.binding.Reader(attempt)
    nested_pin = initial.binding.closed(final["validation_result"], {"path", "sha256", "bytes"},
                                        "actual validation result pin")
    require(nested_pin["path"] == "VALIDATION-RESULT.json"
            and type(nested_pin["bytes"]) is int, "Unexpected result path/size")
    raw = action_reader.raw({key: nested_pin[key] for key in ("path", "sha256")})
    require(len(raw) == nested_pin["bytes"], "Actual result size differs")
    nested = json.loads(raw, object_pairs_hook=rounds.unique_object)
    initial.binding.local._result_limits(nested)
    require(nested["occurrence_id"] == case["occurrence_id"]
            and initial.binding.digest(nested)
            == initial.binding.digest(original["result"]["validation"]),
            "Actual canonical validation differs from original sealed result")
    final_raw = rounds.input_bytes(attempt, "FINAL.json")
    final_pin = {"path": "FINAL.json", "sha256": sha(final_raw)}
    require(initial.binding.digest(action_reader.json(final_pin)) == initial.binding.digest(final),
            "Persisted action summary differs")
    mapping = original["result"]["evidence_mapping"]
    require(set(mapping) == {item["evidence_id"] for item in saved["evidence"]},
            "Incomplete sealed evidence mapping")
    sidecar = reader.json(late["proofs"])
    proofs_by_id = {item["evidence_id"]: item for item in sidecar["proofs"]}
    require(len(proofs_by_id) == len(sidecar["proofs"]), "Repeated proof declaration")
    proofs, contexts = [], []
    for eid, item in mapping.items():
        if item["representation"] == "proof":
            require(item["proof_verified"] is True and eid in proofs_by_id,
                    "Invalid sealed proof mapping")
            proofs.append({"evidence_id_sha256": sha(eid.encode()), "proof_count": 1,
                           "status": "passed", "kind": proofs_by_id[eid]["kind"],
                           "mapping": item})
        else:
            require(item["representation"] == "inspection_context"
                    and item["proof_verified"] is False and item["eligibility"] == "none"
                    and eid in nested["inspection_context"] and eid not in proofs_by_id,
                    "Context gained proof eligibility")
            contexts.append({"evidence_id_sha256": sha(eid.encode()), "mapping": item,
                             "proof_credit": 0, "quote_credit": 0, "capability_credit": 0})
    require(len(proofs) == nested["verified_evidence"]
            and len(contexts) == nested["inspected_context_entries"],
            "Typed proof/context counts differ")
    projected = initial._v4_project(saved, mapping, case)
    require(projected == next(item for item in ctx["matrix"]["cases"]
                              if item["case_id"] == entry["case_id"]), "Canonical matrix parity differs")
    action_reader.recheck()
    reader.recheck()
    initial.binding.local._authorize(
        "check", root, authored, anchors, registration, control["expected_registration_sha256"],
        control["expected_anchors_sha256"], control["expected_runtime_sha256"])
    return {"reviewer": entry["reviewer"], "case_id": entry["case_id"],
            "occurrence_id": case["occurrence_id"], "status": "passed", "errors": [],
            "review_id_sha256": sha(saved["review_id"].encode()), "canonical_pair_replayed": True,
            "canonical_command": receipt, "action_summary": final,
            "actual_validation": {"path": str(attempt / nested_pin["path"]),
                                  "sha256": nested_pin["sha256"]},
            "authored_saved_document_equal": True, "adaptation_parity": {"status": "passed"},
            "proofs": proofs, "inspection_context": contexts, "unknown_proof_denominator": False,
            "verified_evidence": nested["verified_evidence"], "verified_quotes": nested["verified_quotes"],
            "canonical_pair": {"review": entry["review"], "markdown": entry["markdown"]}}


def _v4_artifacts(output):
    result = []
    for path in sorted(output.rglob("*")):
        require(not path.is_symlink() and (path.is_dir() or path.is_file()),
                "Nonregular attempt artifact")
        if path.is_file() and path != output / "receipt.json":
            result.append({"path": str(path.relative_to(output)),
                           "sha256": sha(rounds.input_bytes(output, str(path.relative_to(output))))})
    return result


def check_v4_canary(root, *, config_pin, canary_pin):
    import seal_m5_round03_initial_20261116 as initial

    config_reader, config, _, _ = _v4_config(root, config_pin)
    receipt = json.loads(_v4_external(canary_pin), object_pairs_hook=rounds.unique_object)
    directory = Path(canary_pin["path"]).parent
    require(Path(canary_pin["path"]).name == "receipt.json"
            and receipt["schema"] == V4_RECEIPT and receipt["mode"] == "canary"
            and receipt["config"] == config_pin
            and receipt["consumer_sha256"] == config["consumer_sha256"]
            and len(receipt["rows"]) == 1 and receipt["rows"][0]["case_id"] == "fresh-47"
            and receipt["summary"]["technical_integrity_complete"] is True
            and receipt["rows"][0]["canonical_pair_replayed"] is True,
            "Actual v4 original-pair canary required")
    require(_v4_artifacts(directory) == receipt["artifact_pins"], "Canary artifacts changed")
    require(set(receipt["contexts"]) == set(config["reviewers"])
            and receipt["context_errors"] == {}
            and receipt["native_admission"] is False and receipt["scientific_approval"] is False
            and receipt["calibration_credit"] == receipt["production_credit"] == 0,
            "Canary complete original contexts required")
    documents = {}
    for slot, ctx in receipt["contexts"].items():
        require(ctx["root"] == config["reviewers"][slot]["root"]
                and ctx["seal"] == config["reviewers"][slot]["seal"],
                "Canary original root/seal differs")
        reader = initial.binding.Reader(Path(ctx["root"]))
        doc = reader.json(ctx["seal"])
        require(doc["selector"] == config["selector"] and doc["manifest"] == config["manifest"]
                and doc["matrix"] == ctx["matrix"] and doc["saved_at"] == ctx["original_saved_at"],
                "Canary original seal binding changed")
        for item in ctx["inputs"]:
            reader.raw(item)
        initial._v4_recheck(reader.root, doc)
        reader.recheck()
        documents[slot] = doc
    row = receipt["rows"][0]
    selected = next(item for item in config["entries"]
                    if item["reviewer"] == row["reviewer"] and item["case_id"] == "fresh-47")
    require(row["status"] == "passed" and row["errors"] == []
            and row["canonical_pair"] == {key: selected[key] for key in ("review", "markdown")},
            "Canary selected original pair differs")
    command = row["canonical_command"]
    require(command["exit_code"] == 0 and command["timed_out"] is False
            and json.loads(_v4_external(command["receipt"]), object_pairs_hook=rounds.unique_object)
            == {key: value for key, value in command.items() if key != "receipt"},
            "Canary actual command receipt differs")
    final = json.loads(_v4_external(command["stdout"]), object_pairs_hook=rounds.unique_object)
    attempt = directory / row["reviewer"] / "fresh-47/check-attempt"
    nested_raw = _v4_external(row["actual_validation"])
    nested = json.loads(nested_raw, object_pairs_hook=rounds.unique_object)
    initial.binding.local._result_limits(nested)
    require(row["actual_validation"]["path"] == str(attempt / "VALIDATION-RESULT.json")
            and final == row["action_summary"]
            and final == json.loads(rounds.input_bytes(attempt, "FINAL.json"),
                                    object_pairs_hook=rounds.unique_object)
            and final["validation_result"] == {
                "path": "VALIDATION-RESULT.json", "sha256": sha(nested_raw), "bytes": len(nested_raw)}
            and final["action"] == "check" and final["shared_save_calls_attempted"] == 0,
            "Canary actual nested check result differs")
    original = next(item for item in documents[row["reviewer"]]["validations"]
                    if item["case_id"] == "fresh-47")
    require(initial.binding.digest(nested) == initial.binding.digest(original["result"]["validation"])
            and nested["occurrence_id"] == row["occurrence_id"],
            "Canary actual validation differs from original seal")
    config_reader.recheck()
    return receipt


def run_v4(root, *, config_pin, output, mode, reviewer="reviewer-a", canary_pin=None):
    """Read-only twenty-original-pair replay; no trust issuance, SAVE or scoring."""
    import seal_m5_round03_initial_20261116 as initial

    reader, config, manifest, cases = _v4_config(root, config_pin)
    require(mode in {"canary", "batch"} and reviewer in config["reviewers"], "Unknown v4 mode")
    output = Path(output)
    require(output.is_absolute() and ".." not in output.parts and ".temp" in output.parts
            and not output.exists()
            and not any(p.is_symlink() for p in (output, *output.parents)),
            "Use one absent exact private output")
    for settings in config["reviewers"].values():
        require(not output.is_relative_to(Path(settings["root"])),
                "Attempt output must be outside both original roots")
    if mode == "batch":
        require(canary_pin is not None, "Batch requires actual pinned v4 canary")
        check_v4_canary(root, config_pin=config_pin, canary_pin=canary_pin)
    else:
        require(canary_pin is None, "Canary cannot consume another canary")
    entries = sorted(config["entries"], key=lambda item: (item["reviewer"], item["case_id"]))
    if mode == "canary":
        entries = [item for item in entries
                   if item["reviewer"] == reviewer and item["case_id"] == "fresh-47"]
    output.mkdir(mode=0o700, parents=True)
    write(output / "config.json", raw=reader.raw(config_pin))
    contexts, errors, rows = {}, {}, []
    for slot in ("reviewer-a", "reviewer-b"):
        try:
            contexts[slot] = _v4_context(config, slot, manifest)
        except Exception as error:
            errors[slot] = write(output / slot / "context-error.json",
                                 {"error_type": type(error).__name__, "message": str(error)})
    if len(contexts) == 2:
        for field in ("id", "session_id"):
            if len({ctx["document"]["reviewer"][field] for ctx in contexts.values()}) != 2:
                errors["identity_" + field] = write(output / ("identity-" + field + ".json"),
                                                   {"error": "Repeated bound reviewer " + field})
    by_path = {}
    for entry in config["entries"]:
        if entry["review"] is not None:
            key = (config["reviewers"][entry["reviewer"]]["root"], entry["review"]["path"])
            by_path.setdefault(key, []).append((entry["reviewer"], entry["case_id"]))
    duplicated = {key for group in by_path.values() if len(group) > 1 for key in group}
    for entry in entries:
        out = output / entry["reviewer"] / entry["case_id"]
        try:
            require(not errors and entry["reviewer"] in contexts, "Original contexts unavailable")
            require((entry["reviewer"], entry["case_id"]) not in duplicated, "Repeated canonical path")
            row = _v4_unit(config, entry, contexts[entry["reviewer"]], cases[entry["case_id"]], out)
        except Exception as error:
            failure = write(out / "error.json", {"error_type": type(error).__name__, "message": str(error)})
            row = {"reviewer": entry["reviewer"], "case_id": entry["case_id"],
                   "occurrence_id": cases[entry["case_id"]]["occurrence_id"], "status": "failed",
                   "errors": ["v4_pair_or_context_failed"], "private_failure_receipt": failure,
                   "canonical_pair_replayed": False, "proofs": [], "inspection_context": [],
                   "unknown_proof_denominator": True}
        rows.append(row)
    for slot, ctx in contexts.items():
        try:
            initial._v4_recheck(ctx["root"], ctx["document"])
            ctx["reader"].recheck()
        except Exception as error:
            errors["post_" + slot] = write(output / slot / "post-error.json",
                                           {"error_type": type(error).__name__, "message": str(error)})
    try:
        reader.recheck()
        require(sha(Path(__file__).read_bytes()) == config["consumer_sha256"], "Pair source changed")
    except Exception as error:
        errors["post_config"] = write(output / "post-config-error.json",
                                      {"error_type": type(error).__name__, "message": str(error)})
    if errors:
        for row in rows:
            row["status"] = "failed"
            row["errors"].append("complete_context_or_postcheck_failed")
    totals = summary(rows, mode)
    totals.update(inspected_context_entries=sum(len(r["inspection_context"]) for r in rows),
                  context_proof_credit=0, context_quote_credit=0, context_capability_credit=0)
    record = {"schema": V4_RECEIPT, "mode": mode, "config": config_pin,
              "consumer_sha256": config["consumer_sha256"], "review_profile": config["review_profile"],
              "manifest": config["manifest"], "selector": config["selector"],
              "rows": rows, "summary": totals, "context_errors": errors,
              "contexts": {slot: {"root": str(ctx["root"]), "seal": config["reviewers"][slot]["seal"],
                                  "matrix": ctx["document"]["matrix"], "receipt": ctx["receipt"],
                                  "original_saved_at": ctx["document"]["saved_at"],
                                  "inputs": [{"path": p, "sha256": h}
                                             for p, h in sorted(ctx["reader"].pins.items())]}
                           for slot, ctx in contexts.items()},
              "native_admission": False, "scientific_approval": False,
              "calibration_credit": 0, "production_credit": 0}
    record["artifact_pins"] = _v4_artifacts(output)
    write(output / "receipt.json", record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("canary", "check-canary", "batch", "input-canary", "check-input-canary", "input-batch", "v4-canary", "v4-check-canary", "v4-batch"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--canary", type=Path)
    parser.add_argument("--reviewer", choices=("reviewer-a", "reviewer-b"), default="reviewer-a")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--config-sha256")
    parser.add_argument("--canary-sha256")
    args = parser.parse_args()
    if args.mode.startswith("v4-"):
        require(args.config_sha256 is not None, "External raw config SHA256 required")
        config_path = args.config if not args.config.is_absolute() else args.config.relative_to(args.root)
        config_pin = {"path": str(config_path), "sha256": args.config_sha256}
        canary_pin = ({"path": str(args.canary.absolute() / "receipt.json"),
                       "sha256": args.canary_sha256} if args.canary is not None else None)
        if args.mode == "v4-check-canary":
            require(canary_pin is not None, "Explicit canary pin required")
            result = check_v4_canary(args.root, config_pin=config_pin, canary_pin=canary_pin)
        else:
            require(args.output is not None, "External attempt output required")
            result = run_v4(args.root, config_pin=config_pin, output=args.output,
                            mode=args.mode.removeprefix("v4-"), reviewer=args.reviewer,
                            canary_pin=canary_pin)
        print(json.dumps(result["summary"], sort_keys=True))
        return 0 if result["summary"]["technical_integrity_complete"] else 1
    config = json.loads(args.config.read_text())
    if args.mode in {"check-canary", "check-input-canary"}:
        result = check_canary(args.canary, config, input_mode=args.mode == "check-input-canary")
    else:
        require(args.output is not None, "Output directory required")
        result = run(config, args.output, args.mode, args.reviewer, args.canary)
    print(json.dumps(result["summary"], sort_keys=True))
    return 0 if result["summary"]["technical_integrity_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
