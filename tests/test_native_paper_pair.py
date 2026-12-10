"""Test that the native pair report binds the original case, named clocks and caller to the same source."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verified_native_paper_pair_20261210 import (  # noqa: E402
    measured_clocks,
    outer_observation,
    signed_file,
)


def test_save_and_reopen_times_must_remain_in_their_original_roles():
    times = ["2026-12-10T07:00:00Z", "2026-12-10T07:00:01Z", "2026-12-10T07:00:02Z"]
    text = ("Literal acceptance measured 07:00:00Z and reopened 07:00:01Z. The saved completion clock is 07:00:02Z. "
            "Actual native task_complete is 2026-12-10T07:00:03.123Z.")
    assert measured_clocks(text, *times).endswith("03.123Z")
    with pytest.raises(ValueError):
        measured_clocks(text.replace("00:00Z", "00:01Z", 1), *times)


def test_terminal_filename_cannot_be_a_suffix_or_a_duplicate():
    digest = "a" * 64
    signed_file("- READBACK.json — " + digest, "READBACK.json", digest)
    for text in ("- ACCEPTANCE-READBACK.json — " + digest, ("- READBACK.json — " + digest + "\n") * 2):
        with pytest.raises(ValueError):
            signed_file(text, "READBACK.json", digest)


def test_separate_caller_index_is_joined_to_its_own_final():
    cfg = {"caller": 234, "tool": "abcd12", "index": "index.md"}
    ref = {"sha256": "a" * 64}
    refs = {"final.md": ref, "index.md": {"sha256": "b" * 64}}
    line = "- Task40 name original432 completed natively07:00:03.123Z; outer234 exit0 abcd12. Independent final"
    scope = "Root outer caller234 remains a separately owned observation; no outer exit is inferred"
    def read(text):
        return outer_observation(cfg, {"index.md": text.encode()}, refs, 432, "2026-12-10T07:00:03.123Z", "final.md", scope)
    assert read(line + ref["sha256"] + ".") == refs["index.md"]
    for text in (line.replace("original432", "original431") + ref["sha256"] + ".", line + "b" * 64 + "."):
        with pytest.raises(ValueError):
            read(text)


@pytest.mark.parametrize("report", ["NOT PASS at this bounded scope.", "NO PASS at this bounded scope.",
                                   "PASS at this bounded scope. HOLD.", "PASS at this bounded scope. FAIL.",
                                   "PASS at this bounded scope. PASS at this bounded scope."])
def test_qualified_disposition_cannot_be_negated_or_replaced(report):
    from verified_native_paper_pair_20261210 import affirmative_pass

    expected = "PASS at this bounded scope"
    affirmative_pass("Observed timestamp. " + expected + ". No scientific approval.", expected)
    with pytest.raises(ValueError):
        affirmative_pass(report, expected)


@pytest.mark.parametrize("report, prefixes", [("Read one\n\nRead two", ["Read", "Correction"]),
                                             ("Read one\n\nCorrection one\n\nCorrection two", ["Read", "Correction"]),
                                             ("Read one\n\nCorrection one", ["Read", "Read one"])])
def test_source_scope_and_diagnostics_cannot_substitute_for_each_other(report, prefixes):
    from verified_native_paper_pair_20261210 import scope_paragraphs

    assert scope_paragraphs("Read one\n\nCorrection one", ["Read", "Correction"]) == ["Read one", "Correction one"]
    with pytest.raises(ValueError):
        scope_paragraphs(report, prefixes)
