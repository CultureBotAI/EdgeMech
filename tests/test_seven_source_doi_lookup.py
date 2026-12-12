"""Private frozen bibliography replay guards, December 12, 2026."""

import json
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


def test_one_original_pilot_skips_unselected_fields_before_projection():
    projector = LAUNCHER.with_name("project_seven_source_positions_20261212.jq")
    # Parsing the other original's fields would fail. Its identity alone can be inspected.
    broken = {"ordinal": 99, "field_typed_keys": ["x"], "field_references": 15}
    control = {
        "ordinal": 160219, "occurrence_id": "one", "row_sha256": "digest",
        "field_typed_keys": ["x"],
        "field_references": [{"field": "a", "typed_keys": ["x"]}, {"field": "b", "typed_keys": []}],
    }
    data = json.dumps({"rows": [broken] + [None] * 11341 + [control]})
    arguments = ["jq", "-r", "--arg", "projection", "native-fields", "-f", str(projector)]
    pilot = subprocess.run(
        [*arguments, "--arg", "mode", "pilot"], input=data, capture_output=True, text=True, check=True,
    )
    assert pilot.stdout.splitlines() == ["160219\tone\tdigest\tx\t11342\t2\t1"]
    full = subprocess.run(
        [*arguments, "--arg", "mode", "full"], input=data, capture_output=True, text=True, check=False,
    )
    assert full.returncode != 0
