"""2026-12-02 issue228: exact union wheel/sdist/import resource readback.
Reuses211 archive comparison/import mechanics; no installation or qualification.
"""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.resources
import importlib.util as _bootstrap_importlib
import json
import os
import sys
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from pathlib import Path as _BootstrapPath

# Prospective parameterized successor; not historically executed.
_bootstrap_path = (
    _BootstrapPath(__file__).absolute().parent / "ro_union_validation_inputs_20261202.py"
)
if (
    _bootstrap_path.is_symlink()
    or _bootstrap_hashlib.sha256(_bootstrap_path.read_bytes()).hexdigest()
    != "a3090f1698d10e8638667ad2fc986227995e51620b403d443a117d42bc8db3c7"
):
    raise ValueError("Input boundary source differs")
_bootstrap_spec = _bootstrap_importlib.spec_from_file_location(
    "ro_union_input_boundary", _bootstrap_path
)
_bootstrap_module = _bootstrap_importlib.module_from_spec(_bootstrap_spec)
_bootstrap_spec.loader.exec_module(_bootstrap_module)
_bound = _bootstrap_module.bind(
    __file__,
    "readback_wheel_shared_union_bound_02",
    {"READY": "bool", "ROOT": "path", "BUILD": "path"},
)

B = None
ROOT = Path(_bound["ROOT"])
BUILD = Path(_bound["BUILD"])
READY = _bound["READY"]
need_selected_execution = READY
if not need_selected_execution:
    raise SystemExit("Disabled prospective wheel readback")
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--manifest-sha256", required=True)
p.add_argument("--source-head", required=True)
p.add_argument("--baseline-sha256", required=True)
a = p.parse_args()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def need(x, m):
    if not x:
        raise ValueError(m)


raw = (BUILD / "manifest.json").read_bytes()
need(sha(raw) == a.manifest_sha256, "Actual snapshot digest differs")
m = json.loads(raw)
need(
    m["tracked_files"] == 2054
    and len(m["files"]) == 2054
    and m["source_head"] == a.source_head
    and m["baseline_sha256"] == a.baseline_sha256,
    "Snapshot bindings differ",
)
for item in m["files"]:
    one = ROOT / item["path"]
    two = BUILD / "source" / item["path"]
    x = os.readlink(one).encode() if item["mode"] == "120000" else one.read_bytes()
    y = os.readlink(two).encode() if item["mode"] == "120000" else two.read_bytes()
    need(x == y and sha(x) == item["sha256"], "Current/snapshot member drift: " + item["path"])
wheels = list((BUILD / "dist").glob("*.whl"))
sdists = list((BUILD / "dist").glob("*.tar.gz"))
need(len(wheels) == len(sdists) == 1, "Expected one wheel and sdist")
wheel = wheels[0]
sdist = sdists[0]
resources = [
    "kg_microbe_governance/artifacts/scripts/authority_witness_qualification.py",
    "kg_microbe_governance/artifacts/schema/authority_witness_qualification.yaml",
    "kg_microbe_governance/artifacts/scripts/authority_role_witness_qualification.py",
    "kg_microbe_governance/artifacts/schema/authority_role_witness_qualification.yaml",
    "kg_microbe_governance/artifacts/scripts/authority_category_witness_qualification.py",
    "kg_microbe_governance/artifacts/schema/authority_category_witness_qualification.yaml",
    "kg_microbe_governance/artifacts/scripts/record_review.py",
    "kg_microbe_governance/artifacts/schema/record_review.yaml",
    "kg_microbe_governance/artifacts/scripts/authority_role_union_witness_qualification.py",
    "kg_microbe_governance/artifacts/schema/authority_role_union_witness_qualification.yaml",
    "kg_microbe_skills/template_baseline.json",
]
expected = {name: sha((ROOT / "src" / name).read_bytes()) for name in resources}
source_by_name = {item["path"]: item for item in m["files"]}
with zipfile.ZipFile(wheel) as z:
    names = z.namelist()
    need(
        len(names) == len(set(names))
        and not any(".temp" in Path(n).parts or ".git" in Path(n).parts for n in names),
        "Private/duplicate wheel members",
    )
    for name, h in expected.items():
        need(sha(z.read(name)) == h, "Wheel required resource differs: " + name)
    compared = 0
    for name in names:
        if "src/" + name in source_by_name:
            need(
                sha(z.read(name)) == source_by_name["src/" + name]["sha256"],
                "Included wheel source differs",
            )
            compared += 1
with tarfile.open(sdist) as t:
    entries = t.getmembers()
    sn = [x.name for x in entries]
    need(
        len(sn) == len(set(sn))
        and not any(".temp" in Path(n).parts or ".git" in Path(n).parts for n in sn),
        "Private/duplicate sdist members",
    )
    for name, h in expected.items():
        matching = [x for x in entries if x.isfile() and x.name.endswith("/src/" + name)]
        need(
            len(matching) == 1 and sha(t.extractfile(matching[0]).read()) == h,
            "Sdist required resource differs",
        )
    scompared = 0
    for item in entries:
        relative = item.name.split("/", 1)[1] if "/" in item.name else ""
        if item.isfile() and relative in source_by_name:
            need(
                sha(t.extractfile(item).read()) == source_by_name[relative]["sha256"],
                "Included sdist source differs",
            )
            scompared += 1
sys.path.insert(0, str(wheel))
kg_microbe_governance = importlib.import_module("kg_microbe_governance")
kg_microbe_skills = importlib.import_module("kg_microbe_skills")
fact = importlib.import_module(
    "kg_microbe_governance.artifacts.scripts.authority_witness_qualification"
)
role = importlib.import_module(
    "kg_microbe_governance.artifacts.scripts.authority_role_witness_qualification"
)
category = importlib.import_module(
    "kg_microbe_governance.artifacts.scripts.authority_category_witness_qualification"
)
union = importlib.import_module(
    "kg_microbe_governance.artifacts.scripts.authority_role_union_witness_qualification"
)
for module in (kg_microbe_governance, kg_microbe_skills, fact, role, category, union):
    need(
        str(module.__file__).startswith(str(wheel) + "/"), "Actual module did not import from wheel"
    )
for name in resources:
    package, tail = name.split("/", 1)
    need(
        sha(importlib.resources.files(package).joinpath(tail).read_bytes()) == expected[name],
        "Imported resource differs",
    )
for module, name in (
    (fact, "authority_witness_qualification"),
    (role, "authority_role_witness_qualification"),
    (category, "authority_category_witness_qualification"),
    (union, "authority_role_union_witness_qualification"),
):
    resource = (
        importlib.resources.files("kg_microbe_governance")
        .joinpath("artifacts/schema/" + name + ".yaml")
        .read_bytes()
    )
    need(module.SCHEMA == json.loads(resource), "Actual imported schema differs")
baseline = json.loads(
    importlib.resources.files("kg_microbe_skills").joinpath("template_baseline.json").read_bytes()
)
need(
    baseline["source_ref"] == a.source_head
    and len(baseline["sources"]) == 71
    and expected["kg_microbe_skills/template_baseline.json"] == a.baseline_sha256,
    "Imported baseline71/ref differs",
)
result = {
    "classification": "ACTUAL_WHEEL_RESOURCE_AND_IMPORT_NOT_INSTALLATION_OR_NATIVE_ADMISSION",
    "measured_at_utc": datetime.now(timezone.utc).isoformat(),
    "source_head": a.source_head,
    "baseline_sha256": a.baseline_sha256,
    "snapshot_sha256": a.manifest_sha256,
    "snapshot_source_count": 2054,
    "required_resources": expected,
    "wheel": {
        "path": str(wheel),
        "sha256": sha(wheel.read_bytes()),
        "members": len(names),
        "equal_source_members": compared,
    },
    "sdist": {
        "path": str(sdist),
        "sha256": sha(sdist.read_bytes()),
        "members": len(sn),
        "equal_source_members": scompared,
    },
    "actual_wheel_import": True,
    "baseline_resources": 71,
    "native_admission": False,
    "scientific_approval": False,
    "installation_performed": False,
    "qualification_calls": 0,
    "producer_sha256": sha(Path(__file__).read_bytes()),
}
with (BUILD / "wheel-readback.json").open("x") as f:
    json.dump(result, f, indent=2)
    f.write("\n")
    f.flush()
    os.fsync(f.fileno())
print(json.dumps(result))
