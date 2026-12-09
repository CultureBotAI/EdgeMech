"""Exercise the seven-argument shell entry points with small index and native-verifier fixtures."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "scripts/adhoc"
VARIANTS = ("coverage", "compact", "references", "factored")
PIN_ENV = "EDGEMECH_ACCESSION_INDEX_READBACK_SHA256"

# The frozen native tools have separate tests. These subprocess fixtures model
# their receipt interface without running a release partition.
NATIVE = '''
import hashlib
import json
import os
import sys
from pathlib import Path

def arg(name):
    return Path(sys.argv[sys.argv.index(name) + 1])

def save(path, value):
    path.write_text(json.dumps(value))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

writer = Path(__file__).name.startswith("measure")
if sys.argv[1] == "index":
    assert arg("--raw").read_text() == "fixture raw"
    if writer:
        arg("--out").write_bytes(b"fixture accession index")
        save(arg("--receipt"), {"index_sha256": sha(arg("--out"))})
    else:
        assert str(arg("--index-sha256")) == sha(arg("--index"))
        save(arg("--receipt"), {"mode": "index", "verification": "passed", "index_sha256": sha(arg("--index"))})
elif writer:
    assert str(arg("--index-readback-sha256")) == sha(arg("--index-readback"))
    assert str(arg("--index-sha256")) == sha(arg("--index"))
    save(arg("--out"), {"partition": int(os.environ.get("FIXTURE_REPORTED_PARTITION", str(arg("--partition"))))})
else:
    number = json.loads(arg("--report").read_bytes())["partition"]
    save(arg("--receipt"), {"verification":"passed", "partition":number, "report_sha256":sha(arg("--report"))})
'''


def fixture_launch(tmp_path, variant, *, reuse=True, trusted=True, reported=None):
    tools_dir = tmp_path / "tools"
    tools_dir.mkdir()
    root = tmp_path / "output"
    original = root if variant == "coverage" else tmp_path / "index"
    original.mkdir()
    raw = tmp_path / "raw"
    raw.write_text("fixture raw")
    shell = f"run_release_accession_{variant}_20261209.sh"
    for name in (shell, "run_accession_partition_20261209.py"):
        shutil.copyfile(TOOLS / name, tools_dir / name)
    for action in ("measure", "verify"):
        (tools_dir / f"{action}_release_accession_{variant}_20261209.py").write_text(NATIVE)
    env = dict(os.environ, PYTHONPATH=str(TOOLS))
    env.pop(PIN_ENV, None)
    if reuse:
        index = original / "accessions.sqlite"
        index.write_bytes(b"fixture accession index")
        index_sha = hashlib.sha256(index.read_bytes()).hexdigest()
        (original / "index-build.json").write_text(json.dumps({"index_sha256": index_sha}))
        receipt = original / "index-readback.json"
        receipt.write_text(json.dumps({"mode": "index", "verification": "passed", "index_sha256": index_sha}))
        if trusted:
            env[PIN_ENV] = hashlib.sha256(receipt.read_bytes()).hexdigest()
    if reported is not None:
        env["FIXTURE_REPORTED_PARTITION"] = str(reported)
    proc = subprocess.run(["sh", tools_dir / shell, sys.executable, tmp_path / "census", tmp_path / "catalogue",
                           raw if variant == "coverage" else original, tmp_path / "pilot", root, "150"],
                          capture_output=True, text=True, env=env)
    return proc, root


@pytest.mark.parametrize("variant", VARIANTS)
def test_all_launchers_bind_verified_partition(tmp_path, variant):
    proc, root = fixture_launch(tmp_path, variant)
    assert proc.returncode == 0, proc.stderr
    proof = json.loads((root / "partition-150-readback.json").read_bytes())
    assert proof["partition"] == 150 and proof["report_sha256"] == hashlib.sha256(
        (root / "partition-150.json").read_bytes()).hexdigest()


@pytest.mark.parametrize("variant", VARIANTS)
def test_locally_consistent_siblings_need_an_independent_pin(tmp_path, variant):
    proc, root = fixture_launch(tmp_path, variant, trusted=False)
    assert proc.returncode and "differs from independent SHA-256" in proc.stderr
    assert not (root / "partition-150.json").exists()
    assert not (root / "partition-150-readback.json").exists()


@pytest.mark.parametrize("variant", VARIANTS)
def test_valid_receipt_for_other_partition_never_published(tmp_path, variant):
    proc, root = fixture_launch(tmp_path, variant, reported=151)
    assert proc.returncode and "does not match the requested partition" in proc.stderr
    assert json.loads((root / "partition-150.json").read_bytes())["partition"] == 151
    assert not (root / "partition-150-readback.json").exists()


def test_fresh_legacy_path_publishes_raw_verifier_receipt(tmp_path):
    proc, root = fixture_launch(tmp_path, "coverage", reuse=False)
    assert proc.returncode == 0, proc.stderr
    assert json.loads((root / "index-readback.json").read_bytes())["verification"] == "passed"
    assert json.loads((root / "partition-150-readback.json").read_bytes())["partition"] == 150
