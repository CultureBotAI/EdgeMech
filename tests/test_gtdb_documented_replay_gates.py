"""Execute both documented shell workflows and verify failed canaries never reach the full call."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs/validation"
CASES = [
    (
        "gtdb-residual-assembly-strain-identifiers-20261209.md",
        "canary",
        {
            "occurrences": [
                {
                    "ordinal": 7682713,
                    "token_comparisons": [{"three_source_deposits": ["JCM 13306"]}],
                }
            ]
        },
    ),
    (
        "residual-designation-citation-owners-20261209.md",
        "synonym-canary",
        {
            "records": [
                {
                    "ordinal": 8127022,
                    "other_gss_synonyms_with_same_target_and_type": [{"record_no": "55458"}],
                }
            ]
        },
    ),
]


@pytest.mark.parametrize("doc,first,fixture", CASES)
@pytest.mark.parametrize("mode", ["failed_command", "wrong_hash", "wrong_fields", "complete"])
def test_commit_checked_workflow(tmp_path, doc, first, fixture, mode):
    if not all(shutil.which(cmd) for cmd in ("jq", "shasum", "sh")):
        pytest.skip("The documented shell workflow requires jq, shasum and sh")
    snippet = (DOCS / doc).read_text().split("```sh\n", 1)[1].split("\n```", 1)[0]
    producer = tmp_path / "mock-producer"
    producer.write_text("""#!/bin/sh
while [ "$#" -gt 0 ]; do
  case "$1" in --phase) shift; phase=$1 ;; --out) shift; out=$1 ;; esac
  shift
done
echo "$phase" >> "$PRIVATE/calls"
[ "$MODE" != failed_command ] || exit 1
cp "$PRIVATE/$phase.fixture" "$out"
""")
    producer.chmod(0o700)
    sample = json.dumps(fixture if mode != "wrong_fields" else {}).encode()
    batch = b'{"decision_counts":{}}'
    (tmp_path / (first + ".fixture")).write_bytes(sample)
    (tmp_path / "full.fixture").write_bytes(batch)
    # Use the synthetic input digests but execute the exact shell operators and jq assertions.
    hashes = iter(
        (
            hashlib.sha256(sample if mode != "wrong_hash" else b"other").hexdigest(),
            hashlib.sha256(batch).hexdigest(),
        )
    )
    snippet, n = re.subn(r"(?<=%s\\n' )[a-f0-9]{64}", lambda _: next(hashes), snippet)
    assert n == 2
    env = {**os.environ, "EDGE_PYTHON": str(producer), "PRIVATE": str(tmp_path), "MODE": mode}
    result = subprocess.run(["sh", "-c", snippet], env=env, capture_output=True, check=False)
    assert (result.returncode == 0) == (mode == "complete"), result.stderr.decode()
    assert (tmp_path / "calls").read_text().splitlines() == (
        [first, "full"] if mode == "complete" else [first]
    )
