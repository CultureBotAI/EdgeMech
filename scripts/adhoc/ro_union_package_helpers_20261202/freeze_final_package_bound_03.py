"""Disabled exact final package freeze/verification; no reviewer admission or scientific validation."""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util
import importlib.util as _bootstrap_importlib
import json
import os
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from pathlib import Path as _BootstrapPath

# Prospective parameterized source; not historically executed.
_bootstrap_path = _BootstrapPath(__file__).absolute().parent / "ro_union_package_inputs_20261202.py"
if (
    _bootstrap_path.is_symlink()
    or _bootstrap_hashlib.sha256(_bootstrap_path.read_bytes()).hexdigest()
    != "3da52ef1e506534ad4eeca131c6e8d0822d75952bee3831bf77709da043ee146"
):
    raise ValueError("Input boundary source differs")
_bootstrap_spec = _bootstrap_importlib.spec_from_file_location(
    "ro_union_package_input_boundary", _bootstrap_path
)
_bootstrap_module = _bootstrap_importlib.module_from_spec(_bootstrap_spec)
_bootstrap_spec.loader.exec_module(_bootstrap_module)
_bound = _bootstrap_module.bind(
    __file__,
    "freeze_final_package_bound_03",
    {
        "ROOT": "path",
        "OWNER": "path",
        "CLAW": "path",
        "PYTHON": "path",
        "IR": "path",
        "HERE": "path",
        "TARGET": "path",
        "ATTEMPT": "path",
        "PRIMITIVE": "path",
        "MAPPING": "path",
        "GUARDS": "path",
        "BINDINGS": "path",
        "SOURCE_REVIEW": "json",
        "DATA_REVIEW": "json",
        "PRIMITIVE_SHA": "digest",
        "MAPPING_SHA": "digest",
        "GUARDS_SHA": "digest",
        "BINDINGS_SHA": "digest",
        "READY": "bool",
    },
)
ROOT = Path(_bound["ROOT"])
OWNER = Path(_bound["OWNER"])
CLAW = Path(_bound["CLAW"])
PYTHON = Path(_bound["PYTHON"])
IR = Path(_bound["IR"])
HERE = Path(_bound["HERE"])
TARGET = Path(_bound["TARGET"])
ATTEMPT = Path(_bound["ATTEMPT"])
PRIMITIVE = Path(_bound["PRIMITIVE"])
PRIMITIVE_SHA = _bound["PRIMITIVE_SHA"]
MAPPING = Path(_bound["MAPPING"])
MAPPING_SHA = _bound["MAPPING_SHA"]
GUARDS = Path(_bound["GUARDS"])
GUARDS_SHA = _bound["GUARDS_SHA"]
CONFIG_REL = ".temp/science-v4-ro2200-union-source-20261202/source-inputs/freeze-config.json"
MANIFEST_REL = ".temp/science-v4-ro2200-union-source-20261202/source-freeze/source-manifest.json"
READY = _bound["READY"]
SOURCE_REVIEW = _bound["SOURCE_REVIEW"]
HEAD = "3082a6694617f42d71adf8b4aab7c3be44588f50"
TREE = "f56439b1a0b9c26d3a459e0397d77ecc90746f20"
BRANCH = "campaign/science-ro-union-native-20261202"
OWNER_HEAD = "7510827b2f21df1603e1f6697456ffb0d4f45a09"
ORIGIN = "https://github.com/CultureBotAI/EdgeMech.git"
CLAW_MODULE_PINS = {
    "plugins/repository_settings.py": "bc305a8b2d1f8f57d2d6ba15bde9b28c679caadff24974512b7a698671586359",
    "plugins/lock_manager.py": "6cf8b187f727d85b500478e9486c7fbc43b42a17b3b08527d9f59d33f85c9059",
}
BINDINGS = Path(_bound["BINDINGS"])
BINDINGS_SHA = _bound["BINDINGS_SHA"]
HELPERS = {
    "science_evidence_views_20261128": "scripts/adhoc/science_evidence_views_20261128.py",
    "science_evidence_presentations_20261128": "scripts/adhoc/science_evidence_presentations_20261128.py",
}
DATA_REVIEW = _bound["DATA_REVIEW"]
FIXED_PATHS = [
    "artifacts/edge-calibration-20261115/protocol.json",
    "artifacts/edge-calibration-20261115/cohort.json",
    "docs/record-review-profile.md",
    "scripts/adhoc/calibration_round_20261116.py",
]
FINAL_CONFIG_REL = ".temp/science-v4-ro2200-union-source-20261202/package/final-freeze-config.json"
FINAL_MANIFEST_REL = ".temp/science-v4-ro2200-union-source-20261202/package/initial-manifest.json"


def require(value, message):
    if not value:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, expected=None, size=None):
    path = Path(path)
    require(
        path.is_absolute() and not any(p.is_symlink() for p in (path, *path.parents)),
        "Indirect input refused",
    )
    before = path.stat()
    require(
        stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid(),
        "Owned regular input required",
    )
    raw = path.read_bytes()
    after = path.stat()
    require(
        (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns),
        "Input changed while read",
    )
    require(expected is None or sha(raw) == expected, "Raw hash differs")
    require(size is None or len(raw) == size, "Raw size differs")
    return raw, {"sha256": sha(raw), "bytes": len(raw), "mode": stat.S_IMODE(after.st_mode)}


def git(*args):
    return subprocess.check_output(
        ["/usr/bin/git", "--no-optional-locks", "-C", str(ROOT), *args],
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
        timeout=60,
    )


def identity():
    require(
        git("rev-parse", "--show-toplevel").decode().strip() == str(ROOT), "Wrong publication root"
    )
    require(git("rev-parse", "HEAD").decode().strip() == HEAD, "Publication HEAD changed")
    require(git("rev-parse", "HEAD^{tree}").decode().strip() == TREE, "Publication tree changed")
    require(git("branch", "--show-current").decode().strip() == BRANCH, "Wrong publication branch")
    require(
        git("remote", "get-url", "origin").decode().strip() == ORIGIN, "Wrong publication origin"
    )
    require(
        all(row.startswith(b"H ") for row in git("ls-files", "-v", "-z").split(b"\0") if row),
        "Skip-worktree or assume-unchanged index flags refused",
    )


def index():
    result = {}
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        meta, name = row.split(b"\t", 1)
        mode, blob, stage = meta.decode().split()
        path = name.decode()
        require(stage == "0" and mode in {"100644", "100755"}, "Unmerged/nonregular index refused")
        require(not Path(path).is_absolute() and ".." not in Path(path).parts, "Unsafe index path")
        result[path] = {"git_mode": mode, "git_blob": blob}
    return result


def canonical():
    result = {}
    for directory, dirs, files in os.walk(ROOT / "reviews/structured", followlinks=False):
        require(
            not Path(directory).is_symlink()
            and all(not (Path(directory) / d).is_symlink() for d in dirs),
            "Indirect canonical path",
        )
        for name in files:
            path = Path(directory) / name
            result[str(path.relative_to(ROOT))] = read(path)[1]
    return result


def owner_identity():
    identity()
    require(
        not any(p.is_symlink() for p in (OWNER, OWNER / ".git", *OWNER.parents)),
        "Indirect common owner refused",
    )
    command = ["/usr/bin/git", "--no-optional-locks", "-C", str(OWNER)]
    require(
        subprocess.check_output(command + ["rev-parse", "HEAD"], timeout=30).decode().strip()
        == OWNER_HEAD,
        "Common owner HEAD differs",
    )
    require(
        subprocess.check_output(command + ["remote", "get-url", "origin"], timeout=30)
        .decode()
        .strip()
        == ORIGIN,
        "Common owner origin differs",
    )
    common = Path(git("rev-parse", "--git-common-dir").decode().strip())
    if not common.is_absolute():
        common = ROOT / common
    require(common.resolve() == OWNER / ".git", "Wrong common Git owner")


def enc(v):
    return (json.dumps(v, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def runtime_guard(g):
    owner_identity()
    require(index() == g["UN_index"], "Original runtime index changed")
    require(
        canonical() == g["UN_canonical"] and len(g["UN_canonical"]) == 14,
        "Original14 canonical changed",
    )
    for rel, r in g["UN_current_files"].items():
        _, actual = read(ROOT / rel, r["sha256"], r["bytes"])
        require(actual["mode"] == r["mode"], "Runtime working mode changed")
    changed = {p for p, r in g["UN_selected12"].items() if r["operation"] == "modify"}
    added = {p for p, r in g["UN_selected12"].items() if r["operation"] == "add"}
    expected = {b" M " + p.encode() for p in changed} | {b"?? " + p.encode() for p in added}
    require(
        set(git("status", "--porcelain=v1", "-z", "--untracked-files=all").split(b"\0")) - {b""}
        == expected,
        "Runtime tracked/untracked closure differs",
    )
    for rel, r in g["installed_files"].items():
        require(Path(r["path"]) == IR / rel, "Installed inventory root differs")
        read(IR / rel, r["sha256"], r["bytes"])
    return {
        "runtime_files": len(g["UN_current_files"]),
        "installed_files": len(g["installed_files"]),
        "canonical_files": 14,
        "index": "MATCH",
        "source_bytes": "MATCH",
    }


def data_inventory(c, extras=None):
    expected = dict(c["target_files"])
    expected.update(extras or {})
    require(
        TARGET.is_dir() and not any(p.is_symlink() for p in (TARGET, *TARGET.parents)),
        "Data root missing/indirect",
    )
    seen = {}
    for parent, dirs, names in os.walk(TARGET, followlinks=False):
        require(
            not Path(parent).is_symlink()
            and all(not (Path(parent) / d).is_symlink() for d in dirs),
            "Indirect data directory",
        )
        for name in names:
            p = Path(parent) / name
            rel = str(p.relative_to(TARGET))
            require(rel in expected, "Unexpected data-root file")
            r = expected[rel]
            actual = read(p, r["sha256"], r["bytes"])[1]
            require(actual["mode"] == r["mode"] == 0o400, "Read-only data mode changed")
            seen[rel] = actual
    require(set(seen) == set(expected), "Missing data-root file")
    return seen


def origins(g, c):
    found = {}
    for name, module in list(sys.modules.items()):
        path = getattr(module, "__file__", None)
        if not path:
            continue
        p = Path(path).absolute()
        if name in HELPERS:
            rel = HELPERS[name]
            require(p == TARGET / rel, "Bound presentation helper escaped exact data-root path")
            r = g["UN_current_files"][rel]
            f = c["target_files"][rel]
            require(r["sha256"] == f["sha256"], "Helper origin differs from UN and frozen source")
            found[name] = {
                "path": str(p),
                **read(p, r["sha256"], r["bytes"])[1],
                "origin_class": "EXPLICIT_TWO_HELPER_FROZEN_DATA_ROOT_EXCEPTION",
            }
        elif (
            name == "edgemech"
            or name.startswith("edgemech.")
            or name == "calibration_round_20261116"
            or name
            in {
                "prepare_m5_round02_views_20261116",
                "prepare_m5_future_views_20261117",
                "prepare_m5_reviewer_views_20261116",
            }
        ):
            require(p.is_relative_to(ROOT), "Imported Edge code escaped UN")
            r = g["UN_current_files"][str(p.relative_to(ROOT))]
            found[name] = {
                "path": str(p),
                **read(p, r["sha256"], r["bytes"])[1],
                "origin_class": "UN",
            }
        elif (
            name.startswith("kg_microbe_")
            or name == "template_source"
            or name.startswith("template_source.")
        ):
            require(p.is_relative_to(IR), "Imported shared code escaped isolated installation")
            r = g["installed_files"][str(p.relative_to(IR))]
            found[name] = {
                "path": str(p),
                **read(p, r["sha256"], r["bytes"])[1],
                "origin_class": "IR",
            }
    require(
        set(HELPERS) | {"edgemech.census", "kg_microbe_curation.identity"} <= set(found),
        "Required presentation/census/shared imports missing",
    )
    if os.path.lexists(ATTEMPT / "NATIVE-FREEZE.json"):
        require(
            {
                "prepare_m5_round02_views_20261116",
                "prepare_m5_future_views_20261117",
                "prepare_m5_reviewer_views_20261116",
            }
            <= set(found),
            "Required actual replay view helpers missing",
        )
    return found


def load_presentations(g, c):
    for name, rel in HELPERS.items():
        require(name not in sys.modules, "Preloaded presentation helper refused")
        r = g["UN_current_files"][rel]
        read(TARGET / rel, r["sha256"], r["bytes"])
        spec = importlib.util.spec_from_file_location(name, TARGET / rel)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    module = sys.modules["science_evidence_presentations_20261128"]
    require(
        module.projection is sys.modules["science_evidence_views_20261128"],
        "Projection helper binding differs",
    )
    origins(g, c)
    return module


def input_metadata():
    b = json.loads(read(BINDINGS, BINDINGS_SHA)[0])
    g = json.loads(read(GUARDS, GUARDS_SHA)[0])
    base = json.loads(
        read(Path(b["source_completion"]["path"]), b["source_completion"]["sha256"])[0]
    )
    presentation = json.loads(
        read(Path(b["presentation_completion"]["path"]), b["presentation_completion"]["sha256"])[0]
    )
    require(
        base["target"] == str(TARGET)
        and len(base["target_files"]) == 415
        and base["runtime_and_donor_post_guard"] == "MATCH",
        "Original source root differs",
    )
    require(
        presentation["compose_calls"] == 1
        and presentation["view_copies"] == 5
        and presentation["data_file_count"] == 422
        and presentation["existing415_and_UN_and_installed_post_guard"] == "MATCH",
        "Actual presentation completion differs",
    )
    require(
        not (set(base["target_files"]) & set(presentation["new_files"]))
        and len(presentation["new_files"]) == 7,
        "Prior presentation outputs overlap original",
    )
    c = dict(base)
    c["target_files"] = {**base["target_files"], **presentation["new_files"]}
    require(len(c["target_files"]) == 422, "Actual422 inventory differs")
    for pin in (
        SOURCE_REVIEW,
        DATA_REVIEW,
        b["source_actual_review"],
        b["presentation_actual_review"],
        b["config"],
        b["member_map"],
        b["prior_source"],
    ):
        require(
            type(pin["path"]) is str and type(pin["sha256"]) is str,
            "Required actual source/data review unbound",
        )
        read(Path(pin["path"]), pin["sha256"])
    read(PRIMITIVE, PRIMITIVE_SHA)
    read(PYTHON.resolve(), "b6019173e99ba481ce8a2852ffbf19cdaa9b7352d7e40c92bbd408d47da11b2b")
    for rel, h in CLAW_MODULE_PINS.items():
        read(CLAW / rel, h)
    config = json.loads(read(Path(b["config"]["path"]), b["config"]["sha256"])[0])
    source = json.loads(read(TARGET / b["source_pin"]["path"], b["source_pin"]["sha256"])[0])
    member_map = json.loads(read(Path(b["member_map"]["path"]), b["member_map"]["sha256"])[0])
    require(
        member_map["required_exclusive_additions"] == b["additions"] and len(b["additions"]) == 6,
        "Exact six additional metadata members differ",
    )
    require(
        config["manifest_schema"] == "edgemech-calibration-round/v2"
        and config["package_purpose"] == "scientific_calibration_candidate"
        and len(config["files"]) == 423
        and len(config["cases"]) == 10,
        "Final v2 config scope differs",
    )
    require(
        config["presentations"] == b["presentations"]
        and b["presentations"]["source_manifest"] == b["source_pin"],
        "Actual presentation/source pins differ",
    )
    for label in ("receipt", "directory"):
        output = presentation["outputs"][label]
        require(
            output["sha256"] == b["presentations"][label]["sha256"]
            and output["path"] == str(TARGET / b["presentations"][label]["path"]),
            "Current presentation output differs",
        )
        read(Path(output["path"]), output["sha256"], output["bytes"])
    require(
        base["manifest"]["sha256"] == b["source_pin"]["sha256"], "Source manifest binding changed"
    )
    source_members = {r["path"]: r for r in source["files"]}
    require(
        b["fixed_members"] == [source_members[p] for p in FIXED_PATHS],
        "Four original fixed input records differ",
    )
    expected = b["fixed_members"] + config["files"]
    require(
        len(expected) == 427 and len({r["path"] for r in expected}) == 427,
        "Closed427 manifest members differ",
    )
    old_cases = {r["case_id"]: r for r in source["cases"]}
    require(
        len(old_cases) == 10
        and all(
            {k: v for k, v in row.items() if k != "reviewer_view_path"} == old_cases[row["case_id"]]
            for row in config["cases"]
        ),
        "Original cases/assertions/source membership changed",
    )
    new_members = {row["member"]["path"]: row["member"] for row in b["additions"]}
    require(
        set(new_members).isdisjoint(c["target_files"]), "New metadata collides with existing422"
    )
    for member in config["files"]:
        prior = c["target_files"].get(member["path"])
        require(
            (prior is not None and member["sha256"] == prior["sha256"])
            or member == new_members.get(member["path"]),
            "Configured member differs from actual inventory/addition",
        )
    active = [
        r["path"]
        for r in config["files"]
        if r["role"]
        in {"evidence_view", "evidence_presentation_receipt", "evidence_presentation_directory"}
    ]
    require(
        len(active) == 7 and set(active) == set(b["active_presentation_paths"]),
        "Historical presentation role promoted",
    )
    for row in b["additions"][:4]:
        require(
            row["member"]["visibility"] == "coordinator_only"
            and row["historical_only_no_active_role_or_grant"] is True,
            "Historical provenance changed",
        )
    require(
        b["new_file_paths"] == list(new_members) + [FINAL_CONFIG_REL, FINAL_MANIFEST_REL]
        and len(set(b["new_file_paths"])) == 8
        and not (set(b["new_file_paths"]) & set(c["target_files"])),
        "Final exact eight output paths differ",
    )
    for name, rel in HELPERS.items():
        u = g["UN_current_files"][rel]
        f = c["target_files"][rel]
        require(
            source_members[rel]["sha256"] == u["sha256"] == f["sha256"],
            "Two-helper source/UN identity differs",
        )
        read(ROOT / rel, u["sha256"], u["bytes"])
        read(TARGET / rel, f["sha256"], f["bytes"])
    return b, c, g, config


def six_donors(b):
    for row in b["additions"]:
        donor = row["prospective_donor"]
        require(donor["sha256"] == row["member"]["sha256"], "Donor/member digest differs")
        read(Path(donor["path"]), donor["sha256"], donor["bytes"])
    return {"members": 6, "hashes": "MATCH"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    args = parser.parse_args()
    require(READY, "Disabled exact final-package completion/freeze caller")
    require(
        sys.dont_write_bytecode
        and Path(sys.executable).absolute() == PYTHON
        and Path.cwd() == HERE.parents[3],
        "Exact interpreter/cwd/-B required",
    )
    expected_path = ":".join(
        map(str, (ROOT / "src", ROOT / "scripts/adhoc", IR, CLAW, CLAW / "src"))
    )
    require(
        os.environ.get("PYTHONPATH") == expected_path and os.environ.get("PYTHONNOUSERSITE") == "1",
        "Closed source-import path differs",
    )
    source = read(Path(__file__).absolute(), args.source_sha256)[1]
    b, c, g, config = input_metadata()
    before = runtime_guard(g)
    data_inventory(c)
    six_donors(b)
    require(
        not os.path.lexists(ATTEMPT)
        and all(not os.path.lexists(TARGET / p) for p in b["new_file_paths"]),
        "Existing attempt/output preserved",
    )
    spec = importlib.util.spec_from_file_location("final_freeze_primitive473", PRIMITIVE)
    primitive = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(primitive)
    presentations = load_presentations(g, c)
    import calibration_round_20261116 as rounds

    require(
        rounds.presentations is presentations,
        "Round helper is not using the selected two-helper presentation module",
    )
    observed = origins(g, c)
    require("calibration_round_20261116" in observed, "Actual UN round helper origin missing")
    attempted = False
    copies = 0
    freeze_calls = 0
    verify_calls = 0
    extras = {}
    try:
        with primitive.metadata_lease(CLAW), primitive.bounded(120):
            require(
                input_metadata() == (b, c, g, config) and runtime_guard(g) == before,
                "Inputs/runtime changed before lease",
            )
            data_inventory(c)
            six_donors(b)
            initial_origins = origins(g, c)
            require(
                not os.path.lexists(ATTEMPT)
                and all(not os.path.lexists(TARGET / p) for p in b["new_file_paths"]),
                "Output appeared before lease",
            )
            primitive.directory(TARGET)
            primitive.directory(HERE)
            ATTEMPT.mkdir(mode=0o700)
            primitive.flush_directory(HERE)
            attempted = True
            primitive.exclusive_bytes(
                ATTEMPT / "INTENT.json",
                enc(
                    {
                        "started_at_utc": now(),
                        "source": source,
                        "binding_sha256": BINDINGS_SHA,
                        "source_review": SOURCE_REVIEW,
                        "package_metadata_review": DATA_REVIEW,
                        "source_pin": b["source_pin"],
                        "presentations": b["presentations"],
                        "existing_data_files": 422,
                        "new_paths": b["new_file_paths"],
                        "expected_manifest_members": 427,
                        "helper_origin_exception": "exact two frozen data-root presentation/views helpers; all other Edge UN/shared IR",
                        "actual_import_origins": initial_origins,
                        "runtime_before": before,
                        "scope": "six exact metadata copies, exact candidate05 config, one maintained v2 freeze and one input/packet/presentation verification",
                        "scientific_validator_calls": 0,
                        "grants": 0,
                    }
                ),
                0o400,
            )
            for row in b["additions"]:
                donor = row["prospective_donor"]
                rel = row["member"]["path"]
                raw = read(Path(donor["path"]), donor["sha256"], donor["bytes"])[0]
                primitive.ensure_parents(TARGET, Path(rel).parent)
                path = primitive.confined(TARGET, rel, missing=True)
                primitive.exclusive_bytes(path, raw, 0o400)
                extras[rel] = read(path, donor["sha256"], donor["bytes"])[1]
                copies += 1
            config_raw = read(
                Path(b["config"]["path"]), b["config"]["sha256"], b["config"]["bytes"]
            )[0]
            primitive.ensure_parents(TARGET, Path(FINAL_CONFIG_REL).parent)
            primitive.exclusive_bytes(
                primitive.confined(TARGET, FINAL_CONFIG_REL, missing=True), config_raw, 0o400
            )
            extras[FINAL_CONFIG_REL] = read(TARGET / FINAL_CONFIG_REL, b["config"]["sha256"])[1]
            data_inventory(c, extras)
            require(
                input_metadata() == (b, c, g, config) and runtime_guard(g) == before,
                "Inputs/runtime changed before freeze",
            )
            six_donors(b)
            origins(g, c)
            primitive.ensure_parents(TARGET, Path(FINAL_MANIFEST_REL).parent)
            freeze_calls += 1
            returned = rounds.freeze(TARGET, FINAL_CONFIG_REL, FINAL_MANIFEST_REL)
            manifest_raw, manifest_record = read(TARGET / FINAL_MANIFEST_REL)
            extras[FINAL_MANIFEST_REL] = manifest_record
            primitive.exclusive_bytes(
                ATTEMPT / "NATIVE-FREEZE.json",
                enc(
                    {
                        "returned": returned,
                        "manifest": {"path": str(TARGET / FINAL_MANIFEST_REL), **manifest_record},
                        "finished_at_utc": now(),
                        "scope": "input freeze with deterministic presentation contract replay only",
                    }
                ),
                0o400,
            )
            manifest = json.loads(manifest_raw)
            require(
                manifest["files"] == b["fixed_members"] + config["files"]
                and len(manifest["files"]) == 427,
                "Actual frozen full member tuple list differs",
            )
            require(
                manifest["cases"] == config["cases"]
                and manifest["presentations"] == b["presentations"],
                "Frozen ten cases/presentation bindings differ",
            )
            require(
                manifest["schema"] == "edgemech-calibration-round/v2"
                and manifest["package_purpose"] == "scientific_calibration_candidate"
                and manifest["round_id"] == config["round_id"]
                and manifest["scientific_status"] == "unassessed"
                and manifest["thresholds_changed"] is False,
                "Frozen package scope differs",
            )
            require(
                returned
                == {"manifest_sha256": manifest_record["sha256"], "path": FINAL_MANIFEST_REL},
                "Native freeze return differs",
            )
            verify_calls += 1
            verification = rounds.verify(TARGET, FINAL_MANIFEST_REL)
            primitive.exclusive_bytes(
                ATTEMPT / "NATIVE-VERIFICATION.json", enc(verification), 0o400
            )
            require(
                verification["manifest_sha256"] == manifest_record["sha256"]
                and verification["input_hashes_verified"] == 427
                and len(verification["packet_replay"]) == 10
                and verification["evidence_presentations"]["schema"]
                == "edgemech-calibration-round/v2",
                "Maintained input/presentation verification differs",
            )
            final_inventory = data_inventory(c, extras)
            require(
                len(final_inventory) == 430
                and len(extras) == 8
                and input_metadata() == (b, c, g, config)
                and runtime_guard(g) == before,
                "Final physical inventory/runtime differs",
            )
            six_donors(b)
            final_origins = origins(g, c)
        primitive.exclusive_bytes(
            ATTEMPT / "COMPLETION.json",
            enc(
                {
                    "status": "FINAL427_MEMBER_PACKAGE_FROZEN_NOT_REVIEWER_INTAKE_OR_NATIVE_ADMISSION",
                    "finished_at_utc": now(),
                    "source_sha256": args.source_sha256,
                    "binding_sha256": BINDINGS_SHA,
                    "metadata_copies": copies,
                    "source_freeze_calls": freeze_calls,
                    "source_verify_calls": verify_calls,
                    "intrinsic_presentation_reconstruction": "Maintained v2 freeze and verify each replay the presentation contract; no separate standalone compose call.",
                    "manifest": {"path": str(TARGET / FINAL_MANIFEST_REL), **manifest_record},
                    "manifest_members": 427,
                    "data_file_count": len(final_inventory),
                    "new_files": extras,
                    "actual_import_origins": final_origins,
                    "existing422_UN716_index710_canonical14_IR345_post_guard": "MATCH",
                    "metadata_lease_context_exited": True,
                    "reviewer_intakes": 0,
                    "new_native_sessions": 0,
                    "native_author_calls": 0,
                    "native_scientific_validate_calls": 0,
                    "SAVE_calls": 0,
                    "read_grants": 0,
                    "qualifications_issued": 0,
                    "scientific_approval": False,
                    "calibration_credit": 0,
                    "production_credit": 0,
                }
            ),
            0o400,
        )
        print(
            json.dumps(
                {
                    "completion": str(ATTEMPT / "COMPLETION.json"),
                    "manifest": manifest_record,
                    "manifest_members": 427,
                    "data_file_count": 430,
                    "post_guard": "MATCH",
                    "scientific_native_calls": 0,
                },
                sort_keys=True,
            )
        )
    except BaseException as error:
        if attempted:
            primitive.exclusive_bytes(
                ATTEMPT / "FAILURE.json",
                enc(
                    {
                        "observed_at_utc": now(),
                        "error_type": type(error).__name__,
                        "error": str(error)[:4096],
                        "metadata_copies": copies,
                        "source_freeze_calls": freeze_calls,
                        "source_verify_calls": verify_calls,
                        "completed_new_files": extras,
                        "partial_outputs_preserved": True,
                        "retry_overwrite_cleanup_authorized": False,
                    }
                ),
                0o400,
            )
        raise


if __name__ == "__main__":
    main()
