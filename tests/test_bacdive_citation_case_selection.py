import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTOR = ROOT / "scripts/adhoc/bacdive_citation_cases_20261208.py"


def test_frozen_selection_order_and_membership():
    result = subprocess.run(
        [sys.executable, str(SELECTOR), "--repo-root", str(ROOT)],
        check=True, capture_output=True, text=True,
    )
    selection = json.loads(result.stdout)
    cases = [selection["canary"], *selection["batch"]]
    ids = [r["occurrence_id"] for r in cases]
    assert len(ids) == len(set(ids)) == 25
    assert cases[0]["subject"] == "kgmicrobe.strain:bacdive_9045"
    encoded = "".join(f"{occurrence_id}\n" for occurrence_id in ids).encode()
    assert hashlib.sha256(encoded).hexdigest() == (
        "ad6e9d3df843f363fc4b0cd4449edcde1f503d710f9d151ab297c28f8a7cd476"
    )


def test_changed_manifest_of_same_size_is_rejected(tmp_path):
    relative = Path("artifacts/edge-sample-review-20261112/manifest.jsonl")
    manifest = (ROOT / relative).read_bytes()
    modified = manifest.replace(b'"retained"', b'"RETAINED"', 1)
    assert modified != manifest and len(modified) == len(manifest)
    (tmp_path / relative).parent.mkdir(parents=True)
    (tmp_path / relative).write_bytes(modified)
    result = subprocess.run(
        [sys.executable, str(SELECTOR), "--repo-root", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0 and not result.stdout
    assert "Size or digest mismatch" in result.stderr
