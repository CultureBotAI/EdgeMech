"""Exercise the signed S-877 attempt and the caller's separate exit observation."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import s877_assembly_assessment_20261210 as s877  # noqa: E402


@pytest.mark.parametrize(
    "change", ["missing_final_pin", "repeated_output", "wrong_caller", "missing_failure"]
)
def test_independent_table_and_later_index_bind_their_roles(change):
    reviewed = (*s877.RESULTS, "READBACK.json", "completion.json", "NATIVE-FINAL.md")
    names = (*reviewed, *s877.BOUNDARIES, s877.FINAL)
    refs = {n: {"sha256": s877.core.sha(n.encode())} for n in names}
    lines = {n: f"| {n} | {refs[n]['sha256']} |" for n in names}
    final = "\n".join(
        [
            "PASS at actual native/task/input-isolation, source-bound artifact and terminal-readback scope.",
            *(lines[n] for n in reviewed),
        ]
    )
    index = "\n".join(
        [
            *(lines[n] for n in (*s877.BOUNDARIES, s877.FINAL)),
            "Root reported caller47358 actually exited0 in tool1a9c46",
            "Failed attempt03 remains a separate initialization failure",
            *(refs[n]["sha256"] for n in ("completion.json", "ASSESSMENT.json", "NATIVE-FINAL.md")),
        ]
    )
    s877.signed_index(final, index, refs)
    if change == "missing_final_pin":
        index = index.replace(lines[s877.FINAL], "")
    elif change == "wrong_caller":
        index = index.replace("47358", "19611")
    elif change == "missing_failure":
        index = index.replace("Failed attempt03", "Successful attempt03")
    else:
        final += "\n" + lines["READBACK.json"]
    with pytest.raises(ValueError):
        s877.signed_index(final, index, refs)


def test_s877_requires_the_complete_pair():
    directory = (
        Path(__file__).resolve().parents[1] / "docs/reviews/nonblind-census-manifests-20261209"
    )
    canary = s877.core.sha((directory / "19-task19-cect-3401982.json").read_bytes())
    full = s877.core.sha((directory / "20-task19-lmg-6594947.json").read_bytes())
    s877.require_predecessor({canary, full})
    with pytest.raises(ValueError, match="#558"):
        s877.require_predecessor({canary})
