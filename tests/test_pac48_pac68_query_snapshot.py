import hashlib
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/replay_pac48_pac68_provenance_20261212.sh"
)


@pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("sqlite3", "shasum")),
    reason="requires the SQLite CLI and shasum",
)
def test_source_replaced_after_verification(tmp_path):
    source, replacement = tmp_path / "source.sqlite", tmp_path / "later.sqlite"
    for path, label in [(source, "initial"), (replacement, "later")]:
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE originals(predicate TEXT, doi TEXT)")
            db.execute("INSERT INTO originals VALUES (?, '10.1099/ijs.0.006320-0')", (label,))
    # Map the known synthetic fixture's real digest to the fixed production pin.
    # Replace the source after verification, immediately before running the real SQLite CLI.
    verifier = tmp_path / "shasum"
    verifier.write_text(
        "#!/bin/sh\nset -eu\n"
        'actual=$("$REAL_SHASUM" "$@")\n'
        '[ "${actual%% *}" = "$FIXTURE_DIGEST" ]\n'
        'mv -- "$REPLACEMENT" "$SOURCE"\n'
        "echo '92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030  -'\n"
    )
    verifier.chmod(0o700)
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "REAL_SHASUM": shutil.which("shasum"),
        "FIXTURE_DIGEST": hashlib.sha256(source.read_bytes()).hexdigest(),
        "SOURCE": str(source),
        "REPLACEMENT": str(replacement),
    }
    result = subprocess.run(
        ["sh", SCRIPT, "predicates", source], check=True, capture_output=True, env=env
    )
    assert result.stdout == b"predicate\toriginals\ninitial\t1\n"
    with sqlite3.connect(source) as db:
        assert db.execute("SELECT predicate FROM originals").fetchone() == ("later",)


@pytest.mark.parametrize("mode", ["identities", "predicates"])
def test_unverified_snapshot_emits_no_rows(tmp_path, mode):
    source = tmp_path / "bacdive_strains.json"
    source.write_bytes(b"substituted")
    result = subprocess.run(
        ["sh", SCRIPT, mode, tmp_path if mode == "identities" else source], capture_output=True
    )
    assert result.returncode == 1
    assert b"SHA-256 mismatch" in result.stderr
    assert result.stdout == b""
