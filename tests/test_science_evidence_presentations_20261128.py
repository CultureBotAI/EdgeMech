"""Synthetic ID/case/privacy/pinning boundaries; no live package or evidence."""

import copy
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

import pytest
from test_science_evidence_views_20261128 import (
    api_context_fixture,
    catalogue,
    faprotax_context_fixture,
    owner,
    raw,
)

HELPERS = Path(__file__).parents[1] / "scripts/adhoc"
sys.path.insert(0, str(HELPERS))
p = importlib.import_module("science_evidence_presentations_20261128")


def write(root, path, value):
    payload = value if isinstance(value, bytes) else raw(value)
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    return {"path": path, "sha256": hashlib.sha256(payload).hexdigest()}


def member(value, role, visibility="coordinator_only", **extra):
    return {**value, "role": role, "visibility": visibility, **extra}


def update_member(manifest, value):
    matches = [item for item in manifest["files"] if item["path"] == value["path"]]
    assert len(matches) == 1
    matches[0]["sha256"] = value["sha256"]


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    for path, content in p.LOADED.items():
        write(tmp_path, path, content)
    monkeypatch.setattr(p, "__file__", str(tmp_path / p.HELPER))
    monkeypatch.setattr(p.projection, "__file__", str(tmp_path / p.projection.HELPER))
    files, specs = [], []
    for name, factory, mode, version in (
        ("catalogue", catalogue, p.projection.CATALOGUE, "Provider snapshot 2026-01-01"),
        ("method", owner, p.projection.OWNER_METHOD, "receipt " + "7" * 64 + "; helper " + "8" * 64),
    ):
        original, view = factory()
        original_pin = write(tmp_path, "original/" + name + ".json", original)
        view_pin = write(tmp_path, "visible/" + name + ".json", view)
        files.append(member(original_pin, "authority", evidence_ids=["evidence-" + name], version=version))
        specs.append({"source_path": original_pin["path"], "view": view_pin, "mode": mode})
    packet = write(tmp_path, "original/packet.json", {"fixture": "not a native occurrence packet"})
    files.append(member(packet, "packet", evidence_ids=["evidence-packet"]))
    direct = write(tmp_path, "visible/direct.txt", b"Synthetic unprojected direct authority.\n")
    files.append(member(direct, "authority", "reviewer", evidence_ids=["evidence-direct"], version="v1"))
    source = {"schema": p.LEGACY, "files": files, "cases": [
        {"case_id": "case-1", "occurrence_id": "urn:synthetic:one", "packet_path": packet["path"],
         "evidence_ids": ["evidence-catalogue", "evidence-method", "evidence-packet", "evidence-direct"],
         "original_assertion": {"predicate": "synthetic:relation"}, "endpoints": {"kept": "exact"}},
        {"case_id": "case-2", "occurrence_id": "urn:synthetic:two", "packet_path": packet["path"],
         "evidence_ids": ["evidence-catalogue"], "original_assertion": {"predicate": "synthetic:other"},
         "endpoints": {"kept": "also exact"}},
    ]}
    source_pin = write(tmp_path, "provenance/source.json", source)
    receipt, directory = p.compose(tmp_path, source_pin, specs)
    receipt_pin = write(tmp_path, "provenance/presentations.json", receipt)
    directory_pin = write(tmp_path, "visible/directory.json", directory)
    manifest = {"schema": p.MANIFEST_SCHEMA, "files": copy.deepcopy(files),
                "cases": copy.deepcopy(source["cases"]),
                "presentations": {"source_manifest": source_pin, "receipt": receipt_pin,
                                  "directory": directory_pin}}
    manifest["files"].extend([
        member(source_pin, "source_manifest_provenance"),
        member(receipt_pin, "evidence_presentation_receipt"),
        member(directory_pin, "evidence_presentation_directory", "reviewer"),
        *[member(spec["view"], "evidence_view", "reviewer") for spec in specs],
        *[member(pin, "proof_adapter") for pin in receipt["implementations"]],
    ])
    return tmp_path, source, source_pin, specs, receipt, directory, manifest


def rehash_metadata(bundle, which, value):
    root, _, _, _, _, _, manifest = bundle
    pin = write(root, manifest["presentations"][which]["path"], value)
    manifest["presentations"][which] = pin
    update_member(manifest, pin)


def test_exact_original_binding_case_coverage_and_private_omission(bundle):
    root, source, _, _, _, directory, manifest = bundle
    before = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}
    result = p.validate(root, raw(manifest))
    assert result["coverage"]["case-1"].keys() == {"evidence-catalogue", "evidence-method"}
    assert result["coverage"]["case-2"].keys() == {"evidence-catalogue"}
    assert manifest["cases"] == source["cases"]
    assert result["directory"] == directory
    after = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}
    assert before == after
    for secret in ("/private/synthetic", "synthetic-request-id", "synthetic-mode", "original/method.json",
                   "Contrary organism", "reported class"):
        assert secret.encode() not in raw(directory)
    assert directory["entries"][0]["source_version"] == "Provider snapshot 2026-01-01"


@pytest.mark.parametrize("change", ["rebind", "delete", "duplicate", "role", "version", "case", "occurrence"])
def test_generic_repin_cannot_change_original_identity(bundle, change):
    root, _, _, _, _, _, manifest = bundle
    original = manifest["files"][0]
    if change == "rebind":
        view = next(item for item in manifest["files"] if item["role"] == "evidence_view")
        view["evidence_ids"] = original.pop("evidence_ids")
    elif change == "delete":
        original["evidence_ids"] = []
        for case in manifest["cases"]:
            case["evidence_ids"].remove("evidence-catalogue")
    elif change == "duplicate":
        manifest["files"][1]["evidence_ids"].append("evidence-catalogue")
    elif change == "role":
        original["role"] = "evidence"
    elif change == "version":
        original["version"] = "invented version"
    elif change == "case":
        manifest["cases"][1]["evidence_ids"] = []
    else:
        manifest["cases"][1]["occurrence_id"] = "urn:synthetic:substituted"
    with pytest.raises(ValueError):
        p.validate(root, raw(manifest))


@pytest.mark.parametrize("change", ["source", "case", "mode", "omit", "alias", "implementation", "extra"])
def test_rehashed_receipt_cannot_forge_reconstructed_fields(bundle, change):
    root, _, _, _, receipt, _, manifest = bundle
    if change == "source":
        receipt["entries"][0]["source"]["version"] = "substituted"
    elif change == "case":
        receipt["entries"][0]["cases"] = []
    elif change == "mode":
        receipt["entries"][0]["projection"]["mode"] = "arbitrary-redaction"
    elif change == "omit":
        receipt["entries"][0]["projection"]["omitted_fields"] = []
    elif change == "alias":
        receipt["source_groups"] = []
    elif change == "implementation":
        receipt["implementations"][0]["sha256"] = "0" * 64
    else:
        receipt["reviewed"] = True
    rehash_metadata(bundle, "receipt", receipt)
    with pytest.raises(ValueError):
        p.validate(root, raw(manifest))


@pytest.mark.parametrize("change", ["prose", "omission", "view", "case"])
def test_visible_directory_is_reconstructed_not_caller_authored(bundle, change):
    root, _, _, _, _, directory, manifest = bundle
    if change == "prose":
        directory["instruction"] = "Preferred scientific answer"
    elif change == "omission":
        directory["entries"][0]["omitted_source_pointers"] = []
    elif change == "view":
        directory["entries"][0]["view"]["path"] = "private/elsewhere.json"
    else:
        directory["entries"][0]["cases"] = []
    rehash_metadata(bundle, "directory", directory)
    with pytest.raises(ValueError):
        p.validate(root, raw(manifest))


@pytest.mark.parametrize("which", ["source", "view", "validator", "projection"])
def test_changed_input_or_runtime_fails_even_with_generic_manifest_rehash(bundle, which):
    root, _, _, specs, _, _, manifest = bundle
    path = {"source": specs[0]["source_path"], "view": specs[0]["view"]["path"],
            "validator": p.HELPER, "projection": p.projection.HELPER}[which]
    changed = write(root, path, (root / path).read_bytes() + b"\n")
    update_member(manifest, changed)
    with pytest.raises(ValueError):
        p.validate(root, raw(manifest))


def test_self_consistent_scientific_payload_edit_is_not_an_allowed_projection(bundle):
    root, _, _, specs, receipt, _, manifest = bundle
    target = specs[0]["view"]["path"]
    payload = json.loads((root / target).read_bytes())
    payload["results"][0]["raw_content"] = "Desired organism without contrary details."
    changed = write(root, target, payload)
    update_member(manifest, changed)
    receipt["entries"][0]["view"] = changed
    receipt["entries"][0]["projection"]["presentation_sha256"] = changed["sha256"]
    rehash_metadata(bundle, "receipt", receipt)
    with pytest.raises(ValueError, match="presentation content changed"):
        p.validate(root, raw(manifest))


@pytest.mark.parametrize("path", ["../foreign", "/absolute", "visible//one", "visible/./one", "visible\\one"])
def test_noncanonical_paths_fail_without_writes(bundle, path):
    root, _, source_pin, specs, _, _, _ = bundle
    specs[0]["view"]["path"] = path
    before = sorted(str(x) for x in root.rglob("*"))
    with pytest.raises(ValueError):
        p.compose(root, source_pin, specs)
    assert sorted(str(x) for x in root.rglob("*")) == before


@pytest.mark.parametrize("kind", ["leaf-symlink", "parent-symlink", "fifo", "directory"])
def test_nonregular_and_symlink_reads_refuse_without_blocking(bundle, kind):
    root, _, source_pin, specs, _, _, _ = bundle
    target = root / specs[0]["view"]["path"]
    before = target.read_bytes()
    target.unlink()
    if kind == "leaf-symlink":
        backup = root / "backup.json"
        backup.write_bytes(before)
        target.symlink_to(backup)
    elif kind == "parent-symlink":
        directory = target.parent
        directory.rename(root / "moved")
        directory.symlink_to(root / "moved", target_is_directory=True)
    elif kind == "fifo":
        os.mkfifo(target)
    else:
        target.mkdir()
    with pytest.raises(ValueError):
        p.compose(root, source_pin, specs)


@pytest.mark.parametrize("change", ["view-id", "hidden-view", "visible-original", "extra-view", "extra-prose", "source-pin"])
def test_navigation_and_metadata_must_have_exact_roles_and_membership(bundle, change):
    root, _, _, specs, _, _, manifest = bundle
    view = next(item for item in manifest["files"] if item["path"] == specs[0]["view"]["path"])
    if change == "view-id":
        view["evidence_ids"] = ["new-evidence"]
    elif change == "hidden-view":
        view["visibility"] = "coordinator_only"
    elif change == "visible-original":
        manifest["files"][0]["visibility"] = "reviewer"
    elif change == "extra-view":
        manifest["files"].append(member(write(root, "visible/extra.json", b"{}"), "evidence_view", "reviewer"))
    elif change == "extra-prose":
        view["verdict"] = "scientifically correct"
    else:
        manifest["presentations"]["source_manifest"]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        p.validate(root, raw(manifest))


def test_legacy_round_has_no_silent_presentation_extension(bundle):
    root, source, _, _, _, _, manifest = bundle
    assert p.validate(root, raw(source)) == {"schema": p.LEGACY, "coverage": {}}
    manifest["schema"] = p.LEGACY
    with pytest.raises(ValueError, match="legacy schema"):
        p.validate(root, raw(manifest))
    del manifest["presentations"]
    with pytest.raises(ValueError, match="legacy schema"):
        p.validate(root, raw(manifest))


def test_byte_alias_group_preserves_distinct_ids_versions_and_cases(bundle):
    root, source, source_pin, specs, _, _, _ = bundle
    original = source["files"][0]
    alias_pin = write(root, "original/alias.json", (root / original["path"]).read_bytes())
    alias = member(alias_pin, "authority", version="different retained vintage", evidence_ids=["alias-ID"])
    source["files"].append(alias)
    source["cases"][1]["evidence_ids"].append("alias-ID")
    source_pin = write(root, source_pin["path"], source)
    specs.append({"source_path": alias_pin["path"], "view": copy.deepcopy(specs[0]["view"]),
                  "mode": specs[0]["mode"]})
    receipt, directory = p.compose(root, source_pin, specs)
    group = next(group for group in receipt["source_groups"] if len(group["members"]) == 2)
    assert {item["source"]["version"] for item in group["members"]} == {
        "different retained vintage", "Provider snapshot 2026-01-01"}
    alias_entry = next(entry for entry in directory["entries"] if entry["evidence_ids"] == ["alias-ID"])
    assert [case["case_id"] for case in alias_entry["cases"]] == ["case-2"]
    assert len({entry["source_group_sha256"] for entry in directory["entries"]}) == 2
    reformatted = write(root, "visible/reformatted.json", json.dumps(json.loads(
        (root / specs[0]["view"]["path"]).read_bytes()), indent=4).encode())
    specs[-1]["view"] = reformatted
    with pytest.raises(ValueError, match="conflicting projections"):
        p.compose(root, source_pin, specs)


@pytest.mark.parametrize("factory,mode", [
    (api_context_fixture, p.projection.API20E_CONTEXT),
    (faprotax_context_fixture, p.projection.FAPROTAX_CONTEXT),
])
def test_context_views_replay_through_original_case_and_directory_contract(bundle, factory, mode):
    root, source, source_pin, specs, _, _, manifest = bundle
    original, expected = factory()
    original_pin = write(root, "original/context.data", original)
    view_pin = write(root, "visible/context.json", expected)
    original_member = member(original_pin, "authority", evidence_ids=["context-ID"], version="synthetic v1")
    source["files"].append(original_member)
    source["cases"][0]["evidence_ids"].append("context-ID")
    source_pin = write(root, source_pin["path"], source)
    specs.append({"source_path": original_pin["path"], "view": view_pin, "mode": mode})
    receipt, directory = p.compose(root, source_pin, specs)
    manifest["files"].extend([copy.deepcopy(original_member), member(view_pin, "evidence_view", "reviewer")])
    manifest["cases"] = copy.deepcopy(source["cases"])
    manifest["presentations"]["source_manifest"] = source_pin
    update_member(manifest, source_pin)
    rehash_metadata(bundle, "receipt", receipt)
    rehash_metadata(bundle, "directory", directory)
    result = p.validate(root, raw(manifest))
    assert result["coverage"]["case-1"]["context-ID"] == view_pin
    entry = next(item for item in directory["entries"] if item["evidence_ids"] == ["context-ID"])
    if mode == p.projection.FAPROTAX_CONTEXT:
        assert entry["source_locator_kind"] == "zero_based_half_open_utf8_byte_range"
        entry["source_locator_kind"] = "json-pointer"
    else:
        assert "source_locator_kind" not in entry
        entry["source_locator_kind"] = "invented"
    rehash_metadata(bundle, "directory", directory)
    with pytest.raises(ValueError, match="directory does not reconstruct"):
        p.validate(root, raw(manifest))


def test_no_presentation_chain_or_foreign_manifest(bundle):
    root, _, source_pin, specs, _, _, manifest = bundle
    replacement = write(root, "provenance/chain.json", manifest)
    with pytest.raises(ValueError, match="legacy manifest"):
        p.compose(root, replacement, specs)
    source_pin["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="pinned bytes changed"):
        p.compose(root, source_pin, specs)


def test_nested_duplicate_receipt_key_is_rejected_after_generic_repin(bundle):
    root, _, _, _, _, _, manifest = bundle
    receipt_pin = manifest["presentations"]["receipt"]
    data = (root / receipt_pin["path"]).read_bytes()
    rehash_metadata(bundle, "receipt", data.replace(b'"mode":', b'"mode":"hidden","mode":', 1))
    with pytest.raises(ValueError, match="duplicate JSON key"):
        p.validate(root, raw(manifest))


def test_runtime_must_be_co_located_not_only_identical_bytes(bundle, monkeypatch):
    root, _, source_pin, specs, _, _, _ = bundle
    monkeypatch.setattr(p, "__file__", str(root.parent / "foreign.py"))
    with pytest.raises(ValueError, match="bound root"):
        p.compose(root, source_pin, specs)


def alias_bundle(bundle, *, associated=True, project_alias=False):
    """Construct one pinned original with its aliases before validation starts."""
    root, source, source_pin, specs, _, _, manifest = bundle
    original = source["files"][0]
    alias_pin = write(root, "original/second-catalogue.json", (root / original["path"]).read_bytes())
    alias = member(alias_pin, "authority", version="separate retained version", evidence_ids=["alias-ID"])
    source["files"].append(alias)
    if associated:
        source["cases"][1]["evidence_ids"].append("alias-ID")
    source_pin = write(root, source_pin["path"], source)
    if project_alias:
        specs.append({"source_path": alias_pin["path"], "view": copy.deepcopy(specs[0]["view"]),
                      "mode": specs[0]["mode"]})
    receipt, directory = p.compose(root, source_pin, specs)
    manifest["files"].append(copy.deepcopy(alias))
    manifest["cases"] = copy.deepcopy(source["cases"])
    manifest["presentations"]["source_manifest"] = source_pin
    update_member(manifest, source_pin)
    rehash_metadata(bundle, "receipt", receipt)
    rehash_metadata(bundle, "directory", directory)
    return alias_pin


@pytest.mark.parametrize("kind", ["associated", "unassociated", "visible-copy"])
def test_visible_unprojected_raw_alias_is_refused_by_validate(bundle, kind):
    root, _, _, _, _, _, manifest = bundle
    alias = alias_bundle(bundle, associated=(kind != "unassociated"))
    if kind == "visible-copy":
        copy_pin = write(root, "visible/raw-copy.json", (root / alias["path"]).read_bytes())
        manifest["files"].append(member(copy_pin, "instructions", "reviewer"))
    else:
        next(item for item in manifest["files"] if item["path"] == alias["path"])["visibility"] = "reviewer"
    before = copy.deepcopy(manifest)
    original = (root / alias["path"]).read_bytes()
    with pytest.raises(ValueError, match="raw source alias"):
        p.validate(root, raw(manifest))
    assert manifest == before and (root / alias["path"]).read_bytes() == original


@pytest.mark.parametrize("project_alias", [False, True])
def test_hidden_aliases_and_different_direct_authority_remain_valid(bundle, project_alias):
    root, _, _, _, _, _, manifest = bundle
    alias_bundle(bundle, project_alias=project_alias)
    replay = p.validate(root, raw(manifest))
    assert ("alias-ID" in replay["coverage"]["case-2"]) is project_alias
    assert next(item for item in manifest["files"] if item["path"] == "visible/direct.txt")["visibility"] == "reviewer"
    assert "evidence-direct" not in replay["coverage"]["case-1"]
