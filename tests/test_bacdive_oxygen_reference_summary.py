"""Check field-specific citations when a producer can use several positions."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

QUERY = Path(__file__).resolve().parents[1] / "scripts/adhoc/summarize_bacdive_oxygen_references.jq"
pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="the optional reader uses jq")


def occurrence(ordinal, references, keys):
    return {
        "ordinal": ordinal,
        "row_sha256": str(ordinal),
        "route": "structured",
        "raw_records": [{"positions": [{"references": references}]}],
        "candidate_dois": keys,
    }


def test_citation_alternatives_and_counts():
    doi = "10.1111/a"
    second = "10.1111/b"
    cited = {"native_ref": 1, "numbered_items": [{"typed_dois": [doi]}]}
    unnumbered = {"native_ref": 2, "numbered_items": []}
    repeated = {"native_ref": 3, "numbered_items": [{"typed_dois": [doi]}, {"typed_dois": []}]}
    two_works = {"native_ref": 4, "numbered_items": [{"typed_dois": [doi, second]}]}
    rows = [
        occurrence(1, [cited, cited], [doi]),
        occurrence(2, [cited, unnumbered], [doi]),
        occurrence(3, [repeated], [doi]),
        occurrence(4, [two_works], [doi, second]),
        occurrence(5, [], []),
    ]
    rows[1]["raw_records"].append({"positions": []})
    result = subprocess.run(
        ["jq", "-cf", str(QUERY)],
        input=json.dumps({"rows": rows}),
        capture_output=True,
        text=True,
        check=True,
    )
    report = json.loads(result.stdout)
    assert [row["status"] for row in report["rows"]] == [
        "same_doi_on_all_references",
        "doi_on_some_references",
        "doi_on_some_references",
        "multiple_dois",
        "no_typed_doi",
    ]
    assert report["by_doi"][0]["occurrences"] == 4
    assert report["by_doi"][1]["status_counts"] == {"multiple_dois": 1}
    assert sum(report["status_counts"].values()) == report["occurrences"] == 5


def test_inconsistent_candidate_projection_is_rejected():
    row = occurrence(7, [], ["10.1111/a"])
    result = subprocess.run(
        ["jq", "-cf", str(QUERY)],
        input=json.dumps({"rows": [row]}),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "differs at ordinal 7" in result.stderr
