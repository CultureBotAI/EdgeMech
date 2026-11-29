"""Reconstruct an ID-preserving scientific-package presentation contract.

Purpose: #220 presentation implementation; #228 provenance, 2026-11-28.
Inputs: an exact original v1 manifest, enumerated source-context projections, source
and view byte pins, and this co-located implementation. Outputs: deterministic
private receipt and reviewer navigation data, or a read-only validation result.
No writing, provider, source execution, proof admission, SAVE or scoring occurs.
Native round/build/invocation callers replay this contract at their boundaries.
Component success alone grants no live runtime/package or scientific clearance.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import science_evidence_views_20261128 as projection

from edgemech.census import _read_handle

HELPER = "scripts/adhoc/science_evidence_presentations_20261128.py"
LEGACY = "edgemech-calibration-round/v1"
MANIFEST_SCHEMA = "edgemech-calibration-round/v2"
SCHEMA = "edgemech-evidence-presentations/v1"
DIRECTORY_SCHEMA = "edgemech-evidence-presentation-directory/v1"
ROLES = {"evidence_view", "evidence_presentation_receipt", "evidence_presentation_directory"}
MAX_BYTES = projection.MAX_BYTES
MAX_ENTRIES = 256
LOADED = {HELPER: Path(__file__).read_bytes(),
          projection.HELPER: Path(projection.__file__).read_bytes()}


def require(value, message):
    if not value:
        raise ValueError("Evidence presentation contract: " + message)


def exact(value, fields, message):
    require(isinstance(value, dict) and set(value) == set(fields), message)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9:._-]{0,511}", value),
            "invalid structural identifier")
    return value


def version(value):
    require(isinstance(value, str) and 0 < len(value) <= 2048 and value.strip()
            and value.isprintable(), "invalid literal source version")
    return value


def relative(value):
    require(isinstance(value, str) and value and "\\" not in value and "\x00" not in value,
            "invalid relative path")
    path = Path(value)
    require(not path.is_absolute() and ".." not in path.parts and str(path) == value
            and value != ".", "noncanonical relative path")
    return value


def pin(value):
    exact(value, {"path", "sha256"}, "invalid byte pin")
    relative(value["path"])
    require(isinstance(value["sha256"], str)
            and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]), "invalid digest")
    return value


def read(root, path, *, limit=MAX_BYTES):
    """Bounded nonblocking regular-file read; no symlink spelling is accepted."""
    root = Path(root)
    require(root.is_absolute() and root == root.resolve(), "noncanonical root")
    target = root / relative(path)
    require(not any(p.is_symlink() for p in (target, *target.parents)), "symlink input")
    require(target.resolve().is_relative_to(root), "input outside root")
    try:
        with _read_handle(target) as handle:
            value = handle.read(limit + 1)
    except (OSError, ValueError):
        raise ValueError("Evidence presentation contract: unavailable regular input") from None
    require(0 < len(value) <= limit, "input exceeds bound or is empty")
    return value


def pinned(root, value, *, limit=MAX_BYTES):
    pin(value)
    raw = read(root, value["path"], limit=limit)
    require(hashlib.sha256(raw).hexdigest() == value["sha256"], "pinned bytes changed")
    return raw


def parsed(raw):
    # Metadata shares the projection parser's duplicate/type/token safeguards.
    return projection.document(raw)


def same(left, right):
    return projection.tagged(left) == projection.tagged(right)


def implementations(root):
    result = []
    for path, module_path in ((HELPER, __file__), (projection.HELPER, projection.__file__)):
        require(Path(module_path).absolute() == Path(root) / path,
                "implementation is not executing in the bound root")
        raw = read(root, path)
        require(raw == LOADED[path], "loaded implementation drifted")
        result.append({"path": path, "sha256": hashlib.sha256(raw).hexdigest()})
    return result


def indexed(manifest):
    require(isinstance(manifest, dict) and isinstance(manifest.get("files"), list),
            "invalid manifest files")
    files, evidence = {}, {}
    for item in manifest["files"]:
        require(isinstance(item, dict), "invalid manifest member")
        pin({key: item.get(key) for key in ("path", "sha256")})
        path = item["path"]
        require(path not in files, "duplicate manifest path")
        identifier(item.get("role"))
        if item["role"] == "authority":
            version(item.get("version"))
        ids = item.get("evidence_ids", [])
        require(isinstance(ids, list), "invalid evidence ID list")
        for eid in ids:
            identifier(eid)
            require(eid not in evidence, "duplicate original evidence binding")
            evidence[eid] = item
        files[path] = item
    return files, evidence


def cases(manifest, evidence):
    require(isinstance(manifest.get("cases"), list) and manifest["cases"], "missing cases")
    result = {}
    for case in manifest["cases"]:
        require(isinstance(case, dict), "invalid case")
        case_id, occurrence = identifier(case.get("case_id")), identifier(case.get("occurrence_id"))
        require(case_id not in result, "duplicate case")
        ids = case.get("evidence_ids")
        require(isinstance(ids, list) and all(isinstance(eid, str) for eid in ids)
                and len(ids) == len(set(ids)) and set(ids) <= evidence.keys(),
                "invalid case evidence membership")
        relative(case.get("packet_path"))
        result[case_id] = {**case, "occurrence_id": occurrence}
    return result


def original_tuple(item):
    result = {key: item[key] for key in ("path", "sha256", "role")}
    if "version" in item:
        version(item["version"])
        result["version"] = item["version"]
    result["evidence_ids"] = item.get("evidence_ids", [])
    return result


def associations(item, original_cases):
    ids = set(item.get("evidence_ids", []))
    return [{"case_id": case_id, "occurrence_id": case["occurrence_id"],
             "evidence_ids": [eid for eid in case["evidence_ids"] if eid in ids]}
            for case_id, case in sorted(original_cases.items()) if ids & set(case["evidence_ids"])]


def legacy(manifest):
    require(manifest.get("schema") == LEGACY, "original source must be a legacy manifest")
    require("presentations" not in manifest and all(item.get("role") not in ROLES
            for item in manifest["files"]), "presentation semantics under legacy schema")


def compose(root, source_pin, specifications):
    """Read-only deterministic reconstruction, never caller-authored receipt trust."""
    source = parsed(pinned(root, source_pin))
    files, evidence = indexed(source)
    legacy(source)
    original_cases = cases(source, evidence)
    implementation_pins = implementations(root)
    require(isinstance(specifications, list) and 0 < len(specifications) <= MAX_ENTRIES,
            "bounded presentation specifications required")
    entries, used_sources, used_views, group_outputs = [], set(), {}, {}
    reserved = set(files) | {source_pin["path"]} | set(LOADED)
    for spec in specifications:
        exact(spec, {"source_path", "view", "mode"}, "invalid presentation specification")
        path = relative(spec["source_path"])
        require(path in files and path not in used_sources, "unknown or repeated original")
        original = files[path]
        require(original["role"] in {"authority", "evidence"}, "invalid original source role")
        view = pin(spec["view"])
        require(view["path"] not in reserved, "view collides with a source or implementation")
        require(view["path"] not in used_views or used_views[view["path"]] == view["sha256"],
                "conflicting view binding")
        source_raw = pinned(root, {key: original[key] for key in ("path", "sha256")},
                            limit=projection.MAX_BYTES)
        view_raw = pinned(root, view, limit=projection.MAX_BYTES)
        descriptor = projection.describe(source_raw, view_raw, spec["mode"])
        group = original["sha256"]
        output = (descriptor["mode"], view["sha256"])
        require(group not in group_outputs or group_outputs[group] == output,
                "conflicting projections of one byte source")
        entries.append({"source": original_tuple(original), "cases": associations(original, original_cases),
                        "view": view, "projection": descriptor, "source_group_sha256": group})
        used_sources.add(path)
        used_views[view["path"]] = view["sha256"]
        group_outputs[group] = output
    entries.sort(key=lambda entry: entry["source"]["path"])
    aliases = [{"source_group_sha256": group,
                "members": [{"source": original_tuple(item),
                             "cases": associations(item, original_cases)}
                            for _, item in sorted(files.items()) if item["sha256"] == group
                            and item["role"] in {"authority", "evidence"}]}
               for group in sorted(group_outputs)]
    receipt = {"schema": SCHEMA, "source_manifest": source_pin,
               "implementations": implementation_pins, "entries": entries, "source_groups": aliases}
    directory = {"schema": DIRECTORY_SCHEMA,
                 "scope": "navigation_only_not_proof_admission_scientific_verdict_or_blinding",
                 "entries": [{"evidence_ids": entry["source"]["evidence_ids"],
                              "source_sha256": entry["source"]["sha256"],
                              "source_role": entry["source"]["role"],
                              "source_version": entry["source"].get("version"),
                              "source_group_sha256": entry["source_group_sha256"],
                              "cases": entry["cases"], "view": entry["view"],
                              "mode": entry["projection"]["mode"],
                              "retained_source_pointers": entry["projection"]["retained_source_pointers"],
                              "omitted_source_pointers": [item["pointer"] for item
                                                          in entry["projection"]["omitted_fields"]],
                              **({"source_locator_kind": entry["projection"]["source_locator_kind"]}
                                 if "source_locator_kind" in entry["projection"] else {})}
                             for entry in entries]}
    return receipt, directory


def metadata_member(files, value, role, visibility):
    pin(value)
    item = files.get(value["path"])
    require(isinstance(item, dict) and set(item) <= {"path", "sha256", "role", "visibility", "evidence_ids"}
            and item.get("sha256") == value["sha256"]
            and item.get("role") == role and item.get("visibility") == visibility
            and item.get("evidence_ids", []) == [], "invalid presentation member binding")


def validate(root, manifest_raw):
    """Replay the v2 contract; reject presentation semantics on a legacy path."""
    manifest = parsed(manifest_raw)
    files, evidence = indexed(manifest)
    current_cases = cases(manifest, evidence)
    if manifest.get("schema") == LEGACY:
        legacy(manifest)
        return {"coverage": {}, "schema": LEGACY}
    require(manifest.get("schema") == MANIFEST_SCHEMA, "unsupported manifest schema")
    bindings = manifest.get("presentations")
    exact(bindings, {"source_manifest", "receipt", "directory"}, "missing presentation pins")
    pin(bindings["source_manifest"])
    metadata_member(files, bindings["receipt"], "evidence_presentation_receipt", "coordinator_only")
    metadata_member(files, bindings["directory"], "evidence_presentation_directory", "reviewer")
    receipt = parsed(pinned(root, bindings["receipt"]))
    exact(receipt, {"schema", "source_manifest", "implementations", "entries", "source_groups"},
          "invalid presentation receipt")
    require(receipt["schema"] == SCHEMA and isinstance(receipt["entries"], list)
            and 0 < len(receipt["entries"]) <= MAX_ENTRIES, "unsupported presentation receipt")
    require(same(receipt["source_manifest"], bindings["source_manifest"]),
            "receipt names a different source manifest")
    specs = []
    for entry in receipt["entries"]:
        exact(entry, {"source", "cases", "view", "projection", "source_group_sha256"},
              "invalid receipt entry")
        require(isinstance(entry["source"], dict) and isinstance(entry["projection"], dict),
                "invalid source/projection entry")
        specs.append({"source_path": entry["source"].get("path"), "view": entry["view"],
                      "mode": entry["projection"].get("mode")})
    expected, directory = compose(root, receipt["source_manifest"], specs)
    require(same(receipt, expected), "presentation receipt does not reconstruct")
    require(same(parsed(pinned(root, bindings["directory"])), directory),
            "reviewer directory does not reconstruct")
    source = parsed(pinned(root, expected["source_manifest"]))
    original_files, original_evidence = indexed(source)
    original_cases = cases(source, original_evidence)
    require(evidence.keys() == original_evidence.keys(), "original evidence IDs changed")
    require(current_cases.keys() == original_cases.keys(), "original case set changed")
    for case_id, original in original_cases.items():
        require(same({k: v for k, v in current_cases[case_id].items() if k != "reviewer_view_path"},
                     {k: v for k, v in original.items() if k != "reviewer_view_path"}),
                "original case association changed")
    for path, original in original_files.items():
        if original["role"] in {"authority", "evidence"} or original.get("evidence_ids"):
            current = files.get(path, {})
            require(same({k: v for k, v in current.items() if k != "visibility"},
                         {k: v for k, v in original.items() if k != "visibility"}),
                    "original evidence tuple changed")
    for implementation in expected["implementations"]:
        metadata_member(files, implementation, "proof_adapter", "coordinator_only")
    source_pin = expected["source_manifest"]
    metadata_member(files, source_pin, "source_manifest_provenance", "coordinator_only")
    raw_groups = {group["source_group_sha256"] for group in expected["source_groups"]}
    for item in files.values():
        # Hiding only the selected path would expose identical operational bytes
        # through an unselected original alias or a new ordinary-role copy.
        if item["sha256"] in raw_groups:
            require(item.get("visibility") == "coordinator_only", "raw source alias must remain hidden")
        if item.get("visibility") == "reviewer":
            pinned(root, {key: item[key] for key in ("path", "sha256")})
    coverage, expected_roles = {}, {bindings["receipt"]["path"], bindings["directory"]["path"]}
    for entry in expected["entries"]:
        original, view = entry["source"], entry["view"]
        require(files[original["path"]].get("visibility") == "coordinator_only",
                "operational original must remain hidden")
        metadata_member(files, view, "evidence_view", "reviewer")
        expected_roles.add(view["path"])
        for case in entry["cases"]:
            available = coverage.setdefault(case["case_id"], {})
            for eid in case["evidence_ids"]:
                require(eid not in available, "ambiguous presentation coverage")
                available[eid] = view
    require({path for path, item in files.items() if item["role"] in ROLES} == expected_roles,
            "unlisted presentation metadata")
    require(len(expected_roles) == len({entry["view"]["path"] for entry in expected["entries"]}) + 2,
            "presentation metadata path collision")
    return {"coverage": coverage, "schema": MANIFEST_SCHEMA, "directory": directory}
