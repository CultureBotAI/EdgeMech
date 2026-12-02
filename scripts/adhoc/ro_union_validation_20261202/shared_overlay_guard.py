import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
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
_bound = _bootstrap_module.bind(__file__, "shared_overlay_guard", {"OVERLAYS": "json"})
OVERLAYS = {Path(k): v for k, v in _bound["OVERLAYS"].items()}


def checked_overlays():
    for directory, expected in OVERLAYS.items():
        manifest_path = directory / "overlay-manifest.json"
        raw = manifest_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("Overlay manifest changed")
        manifest = json.loads(raw)
        expected_paths = {"overlay-manifest.json", *(item["path"] for item in manifest["files"])}
        actual_paths = set()
        for path in directory.rglob("*"):
            if path.is_symlink():
                raise ValueError("Overlay symlink refused")
            if path.is_file():
                actual_paths.add(path.relative_to(directory).as_posix())
        if actual_paths != expected_paths:
            raise ValueError("Overlay membership changed")
        for item in manifest["files"]:
            path = directory / item["path"]
            raw = path.read_bytes()
            if len(raw) != item["bytes"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
                raise ValueError("Overlay file changed")
