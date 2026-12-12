"""Private frozen bibliography replay guards, December 12, 2026."""

import subprocess
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[1] / "scripts/adhoc/materialize_seven_source_doi_lookup_20261212.sh"


def test_occupied_output_is_preserved(tmp_path):
    output = tmp_path / "existing.sqlite"
    output.write_bytes(b"previous database")
    result = subprocess.run(
        ["bash", str(LAUNCHER), str(tmp_path), "pilot", str(output)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert output.read_bytes() == b"previous database"


def test_failed_input_digest_leaves_no_published_database(tmp_path):
    source = tmp_path / "release-field-citation-evidence-20261212"
    source.mkdir()
    (source / "full.sqlite").write_bytes(b"unexpected source")
    output = tmp_path / "new.sqlite"
    result = subprocess.run(
        ["bash", str(LAUNCHER), str(tmp_path), "full", str(output)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode != 0
    assert not output.exists()
    assert not list(tmp_path.glob(".seven-source-*"))
