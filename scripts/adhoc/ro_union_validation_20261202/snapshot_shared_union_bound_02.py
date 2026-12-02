"""Exact2054 union build snapshot with explicit maintained baseline-only overlay; issue228.
2026-12-02. Adapted211 archive/membership mechanics; no private files or Git writes.
"""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util
import importlib.util as _bootstrap_importlib
import io
import json
import os
import tarfile
from pathlib import Path, PurePosixPath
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
    "snapshot_shared_union_bound_02",
    {"READY": "bool", "G": "path", "GUARD_SHA": "digest"},
)

S = Path(__file__).resolve().parent
G = Path(_bound["G"])
assert hashlib.sha256(G.read_bytes()).hexdigest() == _bound["GUARD_SHA"]
spec = importlib.util.spec_from_file_location("category212_exact_guard", G)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
READY = _bound["READY"]
assert READY, "Disabled prospective source snapshot"
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--source-head", required=True)
p.add_argument("--baseline-sha256", required=True)
a = p.parse_args()
before = g.checked("baseline-ready", a.source_head, a.baseline_sha256)
members = g.tree(a.source_head)
g.need(len(members) == 2054, "Expected source2054")
archive = g.git("archive", "--format=tar", a.source_head)
g.BUILD.mkdir()
source = g.BUILD / "source"
source.mkdir()
with (g.BUILD / "tracked-source.tar").open("xb") as f:
    f.write(archive)
    f.flush()
    os.fsync(f.fileno())
with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
    items = tar.getmembers()
    g.need({m.name for m in items if not m.isdir()} == set(members), "Archive membership differs")
    for item in items:
        path = PurePosixPath(item.name)
        g.need(
            not path.is_absolute()
            and ".." not in path.parts
            and (item.isdir() or item.isfile() or item.issym()),
            "Unsafe archive member",
        )
        if item.issym():
            g.need(
                Path(os.path.normpath(source / path.parent / item.linkname)).is_relative_to(source),
                "Escaping archive symlink",
            )
    tar.extractall(source, filter="data")
old = (source / g.BASELINE).read_bytes()
g.need(g.sha(old) == g.BASELINE_BEFORE, "Archived baseline69 differs")
with (g.BUILD / "baseline69.before.json").open("xb") as f:
    f.write(old)
actual_baseline = g.raw(g.ROOT / g.BASELINE)
g.need(g.sha(actual_baseline) == a.baseline_sha256, "Actual baseline71 differs")
# The only archive replacement is the exact actual maintained refresh output.
(source / g.BASELINE).write_bytes(actual_baseline)
pins = []
for name, (mode, oid) in members.items():
    path = source / name
    raw = os.readlink(path).encode() if mode == "120000" else path.read_bytes()
    current = os.readlink(g.ROOT / name).encode() if mode == "120000" else g.raw(g.ROOT / name)
    g.need(raw == current, "Snapshot differs from current final bytes: " + name)
    if name != g.BASELINE:
        g.need(
            hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == oid,
            "Tracked snapshot blob differs",
        )
    if mode != "120000":
        os.chmod(path, 0o755 if mode == "100755" else 0o644)
    pins.append(
        {
            "path": name,
            "mode": mode,
            "git_blob_before": oid,
            "sha256": g.sha(raw),
            "bytes": len(raw),
            "baseline_overlay": name == g.BASELINE,
        }
    )
actual = {str(x.relative_to(source)) for x in source.rglob("*") if x.is_file() or x.is_symlink()}
g.need(actual == set(members), "Unexpected snapshot file membership")
g.need(
    g.checked("baseline-ready", a.source_head, a.baseline_sha256) == before,
    "Post-snapshot source drift",
)
result = {
    "source_head": a.source_head,
    "baseline_sha256": a.baseline_sha256,
    "tracked_files": 2054,
    "new_files": 0,
    "baseline_overlay_count": 1,
    "files": pins,
    "archive_sha256": g.sha(archive),
    "producer_sha256": g.sha(Path(__file__).read_bytes()),
}
with (g.BUILD / "manifest.json").open("x") as f:
    json.dump(result, f, indent=2)
    f.write("\n")
    f.flush()
    os.fsync(f.fileno())
print(json.dumps(g.pin(g.BUILD / "manifest.json")))
