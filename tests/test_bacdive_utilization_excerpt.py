"""Check physical indexing and unique field-reference ownership on synthetic records."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

FILTER = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/excerpt_bacdive_utilization_entry_20261211.jq"
)
pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="This source reader uses jq")


def run_excerpt(references, preceding_document=None):
    entry = {"@ref": 5, "Chebi-ID": 17}
    record = {
        "General": {"BacDive-ID": 9},
        "Physiology and metabolism": {"metabolite utilization": [entry]},
        "Reference": references,
    }
    arguments = ["jq", "-ne", "--stream", "-f", str(FILTER)]
    for key, value in (
        ("record_index", 1),
        ("entry_index", 0),
        ("bacdive_id", 9),
        ("reference_id", 5),
        ("chebi_id", 17),
    ):
        arguments.extend(["--argjson", key, str(value)])
    data = json.dumps([{}, record])
    if preceding_document is not None:
        data = json.dumps(preceding_document) + "\n" + data
    return subprocess.run(arguments, input=data, text=True, capture_output=True)


def test_physical_index_and_local_reference():
    result = run_excerpt([{"@id": 1}, {"@id": 5, "doi/url": "example"}])
    assert result.returncode == 0, result.stderr
    body = json.loads(result.stdout)
    assert body["entry_pointer"] == "/1/Physiology and metabolism/metabolite utilization/0"
    assert body["reference_pointer"] == "/1/Reference/1"
    assert body["reference"]["doi/url"] == "example"


@pytest.mark.parametrize("references", [[], [{"@id": 5}, {"@id": 5}]])
def test_ambiguous_or_missing_reference(references):
    result = run_excerpt(references)
    assert result.returncode != 0
    assert result.stdout == ""


@pytest.mark.parametrize("preceding", [[], [{"other": 1}]])
def test_missing_position_cannot_resolve_in_later_document(preceding):
    result = run_excerpt([{"@id": 5}], preceding_document=preceding)
    assert result.returncode != 0
    assert result.stdout == ""
