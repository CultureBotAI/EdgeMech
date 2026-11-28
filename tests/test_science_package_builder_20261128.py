"""Synthetic initial assembly; no live worker, provider, canonical save or rating."""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from kg_microbe_curation.identity import sha256_json
from test_calibration_round import round_inputs as round_inputs

from edgemech.occurrence_packet import build_packet

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "adhoc"))
import assemble_scientific_package_20261128 as builder  # noqa: E402


def bind_synthetic_sources(module, root, monkeypatch):
    """Explicit fixture process layout; never bypass the production guard."""
    binding = module.source_binding
    namespaces = binding.namespaces(vars(module), module.SOURCE_HELPERS)
    for namespace in namespaces:
        source = Path(namespace["__file__"])
        relative = source.relative_to(ROOT)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        monkeypatch.setitem(namespace, "__file__", str(target))
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "SOURCE_BINDING", binding.SourceBinding(
        vars(module), module.SOURCE_HELPERS))


@pytest.fixture
def package(round_inputs, monkeypatch):
    rounds, root, _, cohort, config, put = round_inputs
    monkeypatch.setattr(builder, "rounds", rounds)
    monkeypatch.setattr(builder.invocation, "rounds", rounds)
    # The real v4 projection requires the inspected process-description shape.
    # Bind a synthetic description, as in test_m5_future_views, without weakening
    # its production exact-field hash or bypassing packet/source identity checks.
    description = (
        "Reviewed source-local process meaning for original_field: Synthetic α definition. "
        "This does not establish a neighboring process or organism-level confirmation. "
        "Reviewed vocabulary: version-1; source locator: exact-row. "
        "The reviewed vocabulary version does not establish the generating version of the saved CSV."
    )
    monkeypatch.setattr(builder.views, "MIXED_DESCRIPTION_SHA256",
                        rounds.digest(description.encode()))
    for case, original in zip(config["cases"], cohort["cases"], strict=True):
        packet = builder.document(root, case["packet_path"])
        for side, endpoint in packet["endpoints"].items():
            if endpoint["id"] != builder.views.prior.REDACTED_NODE:
                continue
            op, sp = (packet["inputs"][key]["path"] for key in ("occurrence", "source"))
            edge, source = builder.document(root, op), builder.document(root, sp)
            node = edge["original_" + side + "_node"]
            node["description"] = description
            source["edge"] = edge
            original["endpoints"][side]["private_record_sha256"] = sha256_json(node)
            put(op, edge)
            put(sp, source)
            packet = build_packet(edge, source, occurrence_input=builder.binding(root, op),
                                  source_input=builder.binding(root, sp), root=root)
            put(case["packet_path"], packet)
            put(case["reviewer_view_path"], {key: packet[key] for key in rounds.VIEW_FIELDS})
    put(rounds.COHORT, cohort)
    config["package_purpose"] = "engineering_prerequisites"
    put("source-config.json", config)
    rounds.freeze(root, "source-config.json", "engineering-source-manifest.json")
    for path in (builder.HELPER, builder.invocation.HELPER, builder.views.HELPER,
                 "scripts/adhoc/prepare_m5_round02_views_20261116.py",
                 "scripts/adhoc/prepare_m5_reviewer_views_20261116.py", "pyproject.toml"):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)
    # Only Git metadata is synthetic. Manifest, packet, source-view, instructions
    # and native checked_plan validators run with their real implementations.
    def git(root, *args):
        return {("remote", "get-url", "origin"): "https://github.com/CultureBotAI/EdgeMech.git",
                ("status", "--porcelain", "--untracked-files=all"): "",
                ("ls-files", "-v"): "H synthetic-tracked-file",
                ("rev-parse", "HEAD"): "a" * 40}[args]
    monkeypatch.setattr(builder, "git", git)
    monkeypatch.setattr(builder.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0))
    bind_synthetic_sources(builder, root, monkeypatch)
    pid = "science-package-test-20261128"
    spec = {"schema": builder.SCHEMA, "package_id": pid,
            "source_manifest": builder.binding(root, "engineering-source-manifest.json"),
            "output": f".temp/{pid}/package", "reviewer_evidence_paths": ["authority.txt", "evidence.txt"],
            "reviewers": [{"reviewer_id": rid, "workdir": str(root.parent / (root.name + "-" + rid)),
                           "namespace": f".temp/{pid}/{rid}"} for rid in builder.REVIEWERS]}
    def spec_pin():
        put("build-spec.json", spec)
        return builder.binding(root, "build-spec.json")["sha256"]
    return root, spec, spec_pin


def test_plan_does_not_write_or_promote_engineering_source(package):
    root, spec, spec_pin = package
    before = (root / spec["source_manifest"]["path"]).read_bytes()
    result = builder.assemble(root, "build-spec.json", spec_pin())
    assert result["scientific_authorization"] is False
    assert not (root / spec["output"]).exists()
    assert (root / spec["source_manifest"]["path"]).read_bytes() == before


def test_initial_package_replays_native_plan_and_retains_separate_deferred_phase(package):
    root, spec, spec_pin = package
    old = {p: (root / p).read_bytes() for p in
           (spec["source_manifest"]["path"], "instructions.md", builder.rounds.PROTOCOL,
            builder.rounds.COHORT)}
    result = builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    assert result["status"] == "INITIAL_CANDIDATE_ASSEMBLED_NOT_SCIENCE_READY"
    assert result["package_id"] == spec["package_id"]
    plan, manifest, _ = builder.invocation.checked_plan(
        root, result["manifest"]["path"], result["instructions"]["path"])
    assert manifest["package_purpose"] == builder.invocation.PURPOSE
    assert len(manifest["cases"]) == 10
    assert [s["reviewer_id"] for s in plan["sessions"]] == ["reviewer-a", "reviewer-b"]
    assert "instructions.md" not in plan["read_paths"]
    for case in manifest["cases"]:
        assert case["packet_path"] not in plan["read_paths"]
        assert case["reviewer_view_path"] in plan["read_paths"]
    instructions = builder.document(root, plan["instruction_paths"][0])
    assert "round03" not in instructions["text"] and "{{output_root}}" in instructions["text"]
    deferred = builder.document(root, result["deferred_requirements"]["path"])
    assert deferred["scientific_manifest"] == result["manifest"]
    assert deferred["later_phase_manifest"]["sha256"] is None
    assert not (root / deferred["later_phase_manifest"]["path"]).exists()
    assert set(deferred["required_original_runtime_keys"]) == set(builder.worker.RUNTIME_KEYS)
    assert set(deferred["required_phase_roles"]) == builder.invocation.INITIAL_ROLES
    assert deferred["initial_canonical_pairs_required"] == 20
    assert deferred["separate_final_drafts_required"] == 10
    assert all(v["observed_identity"] is None and v["initial_seal"] is None
               for v in deferred["reviewers"])
    assert result["live_saves"] == result["scoring_runs"] == result["production_coverage"] == 0
    assert result["scientific_authorization"] is False
    assert all((root / p).read_bytes() == data for p, data in old.items())
    assert not list(root.rglob("invocation.json"))
    assert not (root / "reviews").exists()


@pytest.mark.parametrize("change,match", [
    ("old_id", "must differ"), ("collision", "namespaces"),
    ("same_clone", "distinct"), ("nested_clone", "nonoverlapping"),
    ("same_assembly", "overlaps"), ("wrong_reviewer", "IDs/order"),
    ("traversal", "Unsafe relative"), ("public", "private package"),
    ("unlisted", "pinned authority"), ("duplicate_visible", "unique reviewer"),
])
def test_rejects_identity_navigation_and_namespace_errors_before_writes(package, change, match):
    root, spec, spec_pin = package
    if change == "old_id":
        spec["package_id"] = "test-round"
        spec["output"] = ".temp/test-round/package"
    elif change == "collision":
        spec["reviewers"][1]["namespace"] = spec["reviewers"][0]["namespace"]
    elif change == "same_clone":
        spec["reviewers"][1]["workdir"] = spec["reviewers"][0]["workdir"]
    elif change == "nested_clone":
        spec["reviewers"][1]["workdir"] = spec["reviewers"][0]["workdir"] + "/nested"
    elif change == "same_assembly":
        spec["reviewers"][0]["workdir"] = str(root)
    elif change == "wrong_reviewer":
        spec["reviewers"][1]["reviewer_id"] = "other-reviewer"
    elif change == "traversal":
        spec["output"] = ".temp/../outside"
    elif change == "public":
        spec["output"] = "artifacts/package"
    elif change == "unlisted":
        spec["reviewer_evidence_paths"].append("instructions.md")
    else:
        spec["reviewer_evidence_paths"].append("authority.txt")
    with pytest.raises(ValueError, match=match):
        builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    assert not (root / ".temp").exists()


@pytest.mark.parametrize("write", [False, True], ids=["plan", "write"])
@pytest.mark.parametrize("omitted", ["authority.txt", "evidence.txt"])
def test_case_evidence_navigation_refuses_before_package_reservation(package, write, omitted):
    root, spec, spec_pin = package
    source = root / spec["source_manifest"]["path"]
    original = source.read_bytes()
    # The remaining path is a nonempty, unique, valid-role subset. Its missing
    # case-linked ID is already knowable before creating the initial package.
    spec["reviewer_evidence_paths"].remove(omitted)
    expected = spec_pin()
    with pytest.raises(ValueError, match="Case evidence is outside declared navigation"):
        builder.assemble(root, "build-spec.json", expected, write=write)
    assert not (root / spec["output"]).parent.exists()
    assert source.read_bytes() == original


def test_unassociated_authority_can_remain_coordinator_only(package):
    root, spec, spec_pin = package
    extra = "additional-authority.txt"
    (root / extra).write_text("Synthetic context without a case association.\n")
    source_path = root / spec["source_manifest"]["path"]
    source = builder.document(root, spec["source_manifest"]["path"])
    source["files"].append({**builder.binding(root, extra), "role": "authority",
                            "version": "fixture-1", "evidence_ids": ["unassociated"],
                            "visibility": "coordinator_only"})
    source_path.chmod(0o600)
    source_path.write_text(json.dumps(source))
    spec["source_manifest"] = builder.binding(root, spec["source_manifest"]["path"])
    result = builder.assemble(root, "build-spec.json", spec_pin())
    assert extra not in result["spec"]["reviewer_evidence_paths"]
    assert not (root / spec["output"]).exists()


def test_existing_ignored_session_and_existing_package_are_not_reused(package):
    root, spec, spec_pin = package
    planned = spec["reviewers"][0]
    fresh = Path(planned["workdir"]) / planned["namespace"]
    fresh.mkdir(parents=True)
    with pytest.raises(ValueError, match="session must be absent"):
        builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    fresh.rmdir()  # Synthetic fixture only.
    expected = spec_pin()
    result = builder.assemble(root, "build-spec.json", expected, write=True)
    receipt = (root / spec["output"] / "assembly-receipt.json").read_bytes()
    with pytest.raises(ValueError, match="Output exists"):
        builder.assemble(root, "build-spec.json", expected, write=True)
    assert (root / spec["output"] / "assembly-receipt.json").read_bytes() == receipt
    assert result["scientific_authorization"] is False


@pytest.mark.parametrize("what", ["spec_hash", "manifest", "authority", "runtime"])
def test_input_or_runtime_drift_refuses_before_output(package, monkeypatch, what):
    root, spec, spec_pin = package
    expected = spec_pin()
    if what == "spec_hash":
        expected = "0" * 64
    elif what == "manifest":
        (root / spec["source_manifest"]["path"]).chmod(0o600)
        (root / spec["source_manifest"]["path"]).write_text("{}")
    elif what == "authority":
        (root / "authority.txt").write_text("changed authority")
    else:
        previous = builder.git
        monkeypatch.setattr(builder, "git", lambda root, *args: " M changed.py"
                            if args[0] == "status" else previous(root, *args))
    with pytest.raises(ValueError, match="changed|runtime"):
        builder.assemble(root, "build-spec.json", expected, write=True)
    assert not (root / spec["output"]).exists()


def test_failed_final_verification_preserves_partial_attempt(package, monkeypatch):
    root, spec, spec_pin = package
    expected = spec_pin()
    original, calls = builder.verify_before_finish, []
    def changed(root, planned):
        calls.append(1)
        if len(calls) == 2:
            raise ValueError("Injected post-freeze drift")
        return original(root, planned)
    monkeypatch.setattr(builder, "verify_before_finish", changed)
    with pytest.raises(ValueError, match="post-freeze drift"):
        builder.assemble(root, "build-spec.json", expected, write=True)
    partial = root / spec["output"]
    assert (partial / "initial-manifest.json").is_file()
    assert not (partial / "assembly-receipt.json").exists()
    with pytest.raises(ValueError, match="Output exists"):
        builder.assemble(root, "build-spec.json", expected, write=True)


def test_concurrent_writers_cannot_overwrite_one_package(package, monkeypatch):
    root, spec, spec_pin = package
    expected = spec_pin()
    barrier, original = threading.Barrier(2), builder.reserve
    def both_planned(root, output):
        barrier.wait(timeout=10)
        return original(root, output)
    monkeypatch.setattr(builder, "reserve", both_planned)
    def attempt():
        try:
            return builder.assemble(root, "build-spec.json", expected, write=True)["status"]
        except FileExistsError:
            return "refused_existing_output"
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))
    assert sorted(results) == ["INITIAL_CANDIDATE_ASSEMBLED_NOT_SCIENCE_READY",
                               "refused_existing_output"]
    assert builder.document(root, spec["output"] + "/assembly-receipt.json")["live_saves"] == 0


def test_duplicate_json_key_and_fifo_input_fail_without_blocking(package):
    root, _, _ = package
    (root / "duplicate.json").write_text('{"schema":1,"schema":2}')
    with pytest.raises(ValueError, match="Duplicate JSON"):
        builder.document(root, "duplicate.json")
    os.mkfifo(root / "fifo.json")
    with pytest.raises(ValueError, match="Missing input"):
        builder.document(root, "fifo.json")


def test_source_manifest_cannot_smuggle_completed_phase_result(package):
    root, spec, spec_pin = package
    source = builder.document(root, spec["source_manifest"]["path"])
    (root / "old-result.json").write_text('{"synthetic":"old results"}')
    source["files"].append({**builder.binding(root, "old-result.json"),
                            "role": "initial_matrix", "visibility": "coordinator_only"})
    path = root / spec["source_manifest"]["path"]
    path.chmod(0o600)
    path.write_text(json.dumps(source))
    spec["source_manifest"] = builder.binding(root, spec["source_manifest"]["path"])
    with pytest.raises(ValueError, match="completed phase results"):
        builder.assemble(root, "build-spec.json", spec_pin(), write=True)


def test_exposed_packet_does_not_become_blinded_or_evidence_sufficient_by_assembly(package):
    root, _, spec_pin = package
    result = builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    requirements = builder.document(root, result["deferred_requirements"]["path"])
    assert requirements["exposure_review"] == "independent_review_pending"
    assert requirements["evidence_sufficiency"] == "independent_review_pending"
    assert requirements["scientific_authorization"] is False


@pytest.mark.parametrize("foreign", ["owner", "consumer"])
def test_main_source_binding_refuses_foreign_checkout_before_output(package, monkeypatch, foreign):
    root, spec, spec_pin = package
    expected = spec_pin()
    alternate = root.parent / (root.name + "-other-source")
    relative = builder.HELPER if foreign == "owner" else builder.invocation.HELPER
    source = alternate / relative
    source.parent.mkdir(parents=True)
    source.write_text("# Distinct synthetic checkout source, not the recorded runtime.\n")
    if foreign == "owner":
        monkeypatch.setattr(builder, "ROOT", alternate)
        monkeypatch.setattr(builder, "__file__", str(source))
    else:
        monkeypatch.setattr(builder.invocation, "__file__", str(source))
    monkeypatch.setattr(sys, "argv", ["builder", "--root", str(root), "--specification",
                        "build-spec.json", "--specification-sha256", expected, "--write"])
    with pytest.raises(ValueError, match="source binding"):
        builder.main()
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("damage", ["bytes", "inventory"])
def test_import_observed_source_drift_refuses_before_output(package, monkeypatch, damage):
    root, spec, spec_pin = package
    expected = spec_pin()
    if damage == "bytes":
        target = root / builder.HELPER
        target.write_bytes(target.read_bytes() + b"\n# Changed after process import.\n")
    else:
        original = builder.worker.execution_inventory
        monkeypatch.setattr(builder.worker, "execution_inventory",
                            lambda root: [pin for pin in original(root)
                                          if pin["path"] != builder.invocation.HELPER])
    with pytest.raises(ValueError, match="source binding"):
        builder.assemble(root, "build-spec.json", expected, write=True)
    assert not (root / spec["output"]).exists()
