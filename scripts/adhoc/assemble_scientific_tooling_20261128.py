#!/usr/bin/env python3
"""Compile concrete final tooling without executing science (#220/#228, 2026-11-28).

Inputs: exact typed phase/original manifests, actual final draft/proof bindings,
twenty original slots, audit/accounting, and later inspected existing canaries.
Outputs: exclusive private final-authored/citation configurations, then a native
finalizer configuration. No ratings, thresholds, scoring, agents or live SAVE.
Historical bytes are never refreshed, amended or replayed as new executions.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
from pathlib import Path

import assemble_scientific_phase_20261128 as phase
import finalize_m5_calibration_20261116 as finalizer

ROOT = Path(__file__).resolve().parents[2]
HELPER = "scripts/adhoc/assemble_scientific_tooling_20261128.py"
SCHEMA = "edgemech-final-tooling-build/v1"
BIND_SCHEMA = "edgemech-final-tooling-bind/v1"
PIN_INPUTS = {"phase_manifest", "phase_plan", "reviewer_config", "reviewer_a", "reviewer_b",
              "audit", "accounting", "citation_report"}


def require(condition, message):
    phase.rounds.require(condition, message)


def same_root(root):
    root = phase.invocation.absolute(str(root))
    require(root == ROOT == finalizer.ROOT == finalizer.pairs.ROOT,
            "Run the compiler in its explicitly bound source root")
    return root


def source(root, path, expected, keys, schema):
    binding = phase.pin(root, path)
    require(binding["sha256"] == expected, "Specification changed")
    value = phase.document(root, path)
    require(isinstance(value, dict) and set(value) == keys and value["schema"] == schema,
            "Invalid tooling specification")
    return binding, value


def destination(root, value, round_id, prefix, *, fresh=True):
    path = phase.relative(value)
    require(len(path.parts) == 3 and path.parts[:2] == (".temp", round_id)
            and re.fullmatch(prefix + r"-[a-z0-9-]{1,64}", path.name),
            "Exclusive package-specific private output required")
    target = phase.rounds.safe(root, str(path), exists=False)
    require(not target.exists() if fresh else target.is_dir(),
            "Output exists; preserve the attempt" if fresh else "Prepared output missing")
    return target


def reserve(target):
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    phase.rounds.safe(ROOT, str(target.relative_to(ROOT)), exists=False)
    target.mkdir(mode=0o700)
    phase.flush(target.parent)


def absolute_pin(root, value):
    phase.bound(root, value)
    return {"path": str(root / value["path"]), "sha256": value["sha256"]}


def check_pins(root, pins):
    for value in pins:
        require(phase.pin(root, value["path"]) == value, "Tooling input drifted")


def prepare_plan(root, path, expected, *, existing=False):
    root = same_root(root)
    spec_pin, spec = source(root, path, expected,
                            {"schema", "output", "final_authored"} | PIN_INPUTS, SCHEMA)
    docs = {key: phase.bound(root, spec[key]) for key in PIN_INPUTS}
    plan, _, _ = phase.invocation.checked_plan(root, spec["phase_manifest"]["path"],
                                               spec["phase_plan"]["path"])
    require(plan["phase"] == "evidence_adjudication", "Typed adjudication phase required")
    initial_pin = plan["adjudication"]["initial_manifest"]
    original = phase.bound(root, initial_pin)
    actual = phase.runtime(root)
    require(actual["git_head"] == plan["adjudication"]["runtime_git_head"],
            "Complete tooling must use the original runtime commit")
    frozen = {item["path"]: item for item in original["files"]}
    toolchain = (finalizer, finalizer.accounting, finalizer.citations,
                 finalizer.pairs, finalizer.initial, phase)
    paths = [str(Path(module.__file__).resolve().relative_to(root)) for module in toolchain]
    for item in [HELPER, *paths]:
        require(item in frozen and frozen[item]["role"] == "proof_adapter"
                and frozen[item]["sha256"] == phase.pin(root, item)["sha256"],
                "Final toolchain must be pinned before the original scientific freeze")
    prefix = str(destination(root, spec["output"], original["round_id"], "tooling",
                             fresh=not existing).relative_to(root))
    pins = [spec_pin, initial_pin, *[spec[key] for key in sorted(PIN_INPUTS)]]
    base = docs["reviewer_config"]
    require(base.get("round_id") == original["round_id"] and base.get("manifest") == initial_pin["path"]
            and base.get("package_sha256") == initial_pin["sha256"]
            and base.get("runtime_git_revision") == actual["git_head"],
            "Reviewer configuration must name the original scientific manifest/runtime")
    _, entries = finalizer.pairs.expected_entries(base)
    seals = {}
    for index, rid in enumerate(("reviewer-a", "reviewer-b")):
        entry = plan["adjudication"]["reviewers"][index]
        invocation = phase.bound(root, entry["invocation"])
        settings = base["reviewers"][rid]
        require(entry["reviewer"]["id"] == rid
                and settings["root"] == invocation["session"]["workdir"]
                and settings["matrix"] == entry["matrix"]["path"]
                and settings["canonical_identity"] == rid,
                "Original reviewer configuration was rebound")
        key = "reviewer_a" if index == 0 else "reviewer_b"
        require(spec[key]["sha256"] == entry["matrix"]["sha256"], "Original matrix mirror changed")
        receipt_path = spec[key]["path"] + ".receipt.json"
        receipt = phase.document(root, receipt_path)
        original_receipt = phase.bound(root, entry["receipt"])
        require(all(receipt.get(field) == original_receipt[field]
                    for field in ("matrix_sha256", "package_sha256", "reviewer")),
                "Matrix mirror receipt changed original scientific bindings")
        pins.append(phase.pin(root, receipt_path))
        seals[rid] = {"root": settings["root"], "seal": entry["seal"]}
    authored = spec["final_authored"]
    require(isinstance(authored, dict) and set(authored) == {"reviewer", "canonical_identity", "cases"}
            and isinstance(authored["cases"], list), "Exact final authored configuration required")
    config = {"reviewer": authored["reviewer"], "canonical_identity": authored["canonical_identity"],
              "cases": []}
    for entry in authored["cases"]:
        require(isinstance(entry, dict) and set(entry) == {"case_id", "review", "proofs"},
                "Exact final draft/proof pins required")
        for field in ("review", "proofs"):
            phase.bound(root, entry[field])
            pins.append(entry[field])
        config["cases"].append({"case_id": entry["case_id"],
                                "review": entry["review"]["path"], "proofs": entry["proofs"]["path"]})
    require(len(config["cases"]) == len({c["case_id"] for c in config["cases"]}) == 10
            and {c["case_id"] for c in config["cases"]} == {c["case_id"] for c in original["cases"]},
            "Exactly ten original final-draft slots required")
    require(docs["audit"].get("round_id") == docs["accounting"].get("round_id")
            == docs["citation_report"].get("round_id") == original["round_id"], "Final round differs")
    require(docs["audit"].get("package_sha256") == docs["citation_report"].get("package_sha256")
            == initial_pin["sha256"], "Final audit/citations must use the original scientific manifest")
    finalizer.citations.expected_rows(docs["audit"], docs["citation_report"], original)
    citation_config = {"round_id": original["round_id"], **{
        key: absolute_pin(root, spec[input_key]) for key, input_key in (
            ("reviewer_config", "reviewer_config"), ("final_audit", "audit"),
            ("citation_report", "citation_report"))}}
    native = {"manifest": initial_pin, "comparison": plan["adjudication"]["comparison"],
              "initial_seals": seals, **{key: spec[key] for key in (
                  "reviewer_a", "reviewer_b", "audit", "accounting", "reviewer_config")}}
    pins.append(native["comparison"])
    check_pins(root, pins)
    return {"specification": spec_pin, "output": prefix, "round_id": original["round_id"],
            "runtime": actual, "pins": pins, "native_config_base": native,
            "final_authored": config, "citation_config": citation_config,
            "original_slot_count": len(entries), "planned_at_utc": phase.utc()}


def validate_configs(root, native):
    documents = {key: phase.bound(root, native[key]) for key in finalizer.PIN_KEYS}
    finalizer.verify_config_bindings(native, documents)
    validated = finalizer.final_authored(native, documents)
    finalizer.bind_final_citation_drafts(documents, validated)
    return validated


def prepare(root, path, expected, *, write=False):
    root = same_root(root)
    planned = prepare_plan(root, path, expected)
    if not write:
        return planned
    require(phase.runtime(root) == planned["runtime"], "Runtime drifted")
    check_pins(root, planned["pins"])
    prefix = planned["output"]
    reserve(root / prefix)
    phase.persist(root, prefix + "/build-plan.json", planned)
    authored = phase.persist(root, prefix + "/final-authored-config.json", planned["final_authored"])
    citation = phase.persist(root, prefix + "/citation-config.json", planned["citation_config"])
    native = {**planned["native_config_base"], "final_authored": authored, "citation_config": citation}
    validated = validate_configs(root, native)
    check_pins(root, [*planned["pins"], *validated["inputs"]])
    require(phase.runtime(root) == planned["runtime"], "Runtime drifted")
    result = {"schema": SCHEMA, "status": "CONFIGURATIONS_PREPARED_AWAITING_INSPECTED_CANARIES",
              "finished_at_utc": phase.utc(), "round_id": planned["round_id"],
              "specification": planned["specification"], "runtime": planned["runtime"],
              "pins": [*planned["pins"], *validated["inputs"], authored, citation],
              "native_config_base": native, "final_draft_validation": validated,
              "initial_pair_slots": 20, "separate_final_drafts": 10,
              "canonical_pairs_verified": False, "accounting_reevaluated": False,
              "scientific_authorization": False, "live_saves": 0, "scoring_runs": 0}
    phase.persist(root, prefix + "/preparation-receipt.json", result)
    return result


def canary(root, value):
    require(isinstance(value, dict) and set(value) == {"directory", "receipt_sha256"},
            "Exact inspected canary directory/receipt binding required")
    directory = phase.invocation.absolute(value["directory"])
    require(directory.is_relative_to(root / ".temp") and directory.is_dir(),
            "Canary must remain in this private source root")
    for count, path in enumerate(directory.rglob("*"), 1):
        require(count <= 20000, "Canary inventory exceeds bounded input scope")
        require(not path.is_symlink(), "Canary member symlink refused")
        if not path.is_dir():
            phase.raw(root, str(path.relative_to(root)))
    receipt = phase.pin(root, str((directory / "receipt.json").relative_to(root)))
    require(receipt["sha256"] == value["receipt_sha256"], "Inspected canary changed")
    return directory, receipt


def canary_dependencies(root, directory, reviewer_config, *, pair):
    """Preflight native-checker reads without interpreting a receipt as approval."""
    receipt = phase.document(root, str((directory / "receipt.json").relative_to(root)))
    roots = {root, *(phase.invocation.absolute(value["root"])
                     for value in reviewer_config["reviewers"].values())}

    def absolute(path, within=None):
        target = phase.invocation.absolute(path)
        choices = {within} if within is not None else roots
        matched = [base for base in choices if target != base and target.is_relative_to(base)]
        require(matched, "Canary dependency escapes its declared roots")
        base = max(matched, key=lambda value: len(value.parts))
        phase.raw(base, str(target.relative_to(base)))

    def rooted(value):
        base = phase.invocation.absolute(value["root"])
        require(base in roots, "Canary input names an undeclared clone")
        phase.raw(base, value["path"])

    for value in receipt["artifact_pins"]:
        absolute(value["path"], directory)
    if pair:
        for row in receipt["rows"]:
            absolute(row["canonical_command"]["stdout"]["path"], directory)
            for value in row["input_pins"]:
                rooted(value)
        for context in receipt["contexts"].values():
            for name in ("manifest", "matrix", "matrix_receipt"):
                rooted(context[name])
    else:
        for value in receipt["input_pins"]:
            absolute(value["path"])


def bind_finalizer(root, path, expected, *, write=False):
    root = same_root(root)
    spec_pin, spec = source(root, path, expected, {"schema", "prepared", "inspection",
                           "pair_canary", "citation_canaries", "output"}, BIND_SCHEMA)
    prepared = phase.bound(root, spec["prepared"])
    require(prepared.get("schema") == SCHEMA
            and prepared.get("status") == "CONFIGURATIONS_PREPARED_AWAITING_INSPECTED_CANARIES",
            "Complete tooling preparation receipt required")
    require(phase.runtime(root) == prepared["runtime"], "Prepared runtime changed")
    check_pins(root, prepared["pins"])
    planned = prepare_plan(root, prepared["specification"]["path"],
                           prepared["specification"]["sha256"], existing=True)
    authored = phase.pin(root, planned["output"] + "/final-authored-config.json")
    citation = phase.pin(root, planned["output"] + "/citation-config.json")
    require(phase.bound(root, authored) == planned["final_authored"]
            and phase.bound(root, citation) == planned["citation_config"],
            "Prepared configurations differ from original specification replay")
    native = {**planned["native_config_base"], "final_authored": authored, "citation_config": citation}
    validated = validate_configs(root, native)
    require(prepared["native_config_base"] == native
            and prepared["final_draft_validation"] == validated
            and prepared["pins"] == [*planned["pins"], *validated["inputs"], authored, citation]
            and prepared["runtime"] == planned["runtime"],
            "Preparation marker differs from complete native replay")
    native = copy.deepcopy(native)
    inspection = phase.bound(root, spec["inspection"])
    require(isinstance(inspection, dict) and inspection.get("schema") == "edgemech-tooling-inspection/v1"
            and inspection.get("prepared") == spec["prepared"]
            and inspection.get("pair_canary") == spec["pair_canary"]
            and inspection.get("citation_canaries") == spec["citation_canaries"]
            and inspection.get("disposition") == "accepted_for_configuration_binding_only",
            "Exact independent canary inspection binding required")
    pair_dir, pair_pin = canary(root, spec["pair_canary"])
    reviewer_config = phase.bound(root, native["reviewer_config"])
    canary_dependencies(root, pair_dir, reviewer_config, pair=True)
    finalizer.pairs.check_canary(pair_dir, reviewer_config)
    require(isinstance(spec["citation_canaries"], list) and spec["citation_canaries"],
            "Inspected citation canaries required")
    configs = phase.bound(root, native["citation_config"])
    checked, pins, paths = [], [spec_pin, spec["prepared"], spec["inspection"], pair_pin], set()
    for value in spec["citation_canaries"]:
        directory, receipt = canary(root, value)
        require(directory not in paths, "Repeated citation canary")
        paths.add(directory)
        canary_dependencies(root, directory, reviewer_config, pair=False)
        checked.append(finalizer.citations.check_canary(directory, configs))
        pins.append(receipt)
    report = phase.document(root, str(Path(configs["citation_report"]["path"]).relative_to(root)))
    finalizer.citations.check_canary_origins(report["rows"], checked)
    target = destination(root, spec["output"], prepared["round_id"], "finalizer")
    native.update(pair_canary=spec["pair_canary"], citation_canaries=spec["citation_canaries"])
    check_pins(root, [*pins, *prepared["pins"]])
    result = {"schema": BIND_SCHEMA, "status": "FINALIZER_CONFIG_BOUND_NOT_EXECUTED",
              "finished_at_utc": phase.utc(), "prepared": spec["prepared"],
              "inspection": spec["inspection"], "native_config": native,
              "runtime": prepared["runtime"], "scientific_authorization": False,
              "accounting_reevaluated": False, "live_saves": 0, "scoring_runs": 0}
    if not write:
        return result
    reserve(target)
    result["config"] = phase.persist(root, str(target.relative_to(root)) + "/finalizer-config.json", native)
    check_pins(root, [*pins, *prepared["pins"]])
    require(phase.runtime(root) == prepared["runtime"], "Prepared runtime drifted")
    phase.persist(root, str(target.relative_to(root)) + "/binding-receipt.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "bind-finalizer"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--specification", required=True)
    parser.add_argument("--specification-sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    action = prepare if args.stage == "prepare" else bind_finalizer
    print(json.dumps(action(args.root, args.specification, args.specification_sha256,
                            write=args.write), indent=2))


if __name__ == "__main__":
    main()
