"""Verify that the nonblind ledger preserves each independent caller and native readback."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import native_four_assessments_20261210 as four  # noqa: E402


def test_individual_final_and_caller_belong_to_the_same_original():
    sha = "a" * 64
    index = f"|42|F.md|{sha}|01:00:01.002|815/0 c8de|"
    final = (
        "# final\n\nPASS at own-case source-bound artifact/readback/native-terminal scope."
        "\n\ncase-ID source-row claimINSUFFICIENT_EVIDENCE\n"
        "Root observed caller815 exit0 via c8de, native 01:00:01.002"
    )
    args = (("F.md", sha), 42, "case-ID", "source-row", {"claim": "INSUFFICIENT_EVIDENCE"})
    assert four.terminal(final, index, *args)[1]["id"] == 815
    for bad in [
        index.replace("|42|", "|24|"),
        index.replace("/0", "/1"),
        index.replace("815", "816"),
        index + "\n" + index,
    ]:
        with pytest.raises(ValueError):
            four.terminal(final, bad, *args)
    for bad in [final.replace("PASS", "HOLD"), final.replace("INSUFFICIENT_EVIDENCE", "SUPPORTED")]:
        with pytest.raises(ValueError):
            four.terminal(bad, index, *args)


def test_evidence_roster_retains_duplicate_and_field_errors():
    entries = [{"file": "a", "sha256": "d"}]
    assert four.authored_pins({"files": entries}) == {"a": "d"}
    with pytest.raises(ValueError, match="Repeated"):
        four.authored_pins({"files": entries * 2})
    with pytest.raises(ValueError, match="Expected one"):
        four.authored_pins({"files": entries, "verified_reviewer_input": {}})


@pytest.mark.parametrize("by_name", [True, False])
def test_completion_identifies_the_native_readback(by_name):
    row = {"claim": "INSUFFICIENT_EVIDENCE"}
    rb = {"enum_checks": [{"passed": True, "path": "axes.claim.category", "value": row["claim"]}]}
    outputs = {"ASSESSMENT.json": "x"}
    end = (
        {"readback_sha256": "y", "artifacts": {"a": "ASSESSMENT.json", "r": "READBACK.json"}}
        if by_name
        else {"artifact_sha256": outputs | {"READBACK.json": "y"}}
    )
    four.verify_readback(end, rb, row, outputs, "y")
    with pytest.raises(ValueError, match="Completion"):
        four.verify_readback(end, rb, row, outputs, "wrong")
    rb["enum_checks"][0]["passed"] = False
    with pytest.raises(ValueError, match="category"):
        four.verify_readback(end, rb, row, outputs, "y")
