"""Verify the raw literal positions emitted by the single-case taxonomy paper check."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from verify_bacdive_taxonomic_owner_paper_20261209 import deposit_spans


def test_span_offsets_use_source_unicode_characters_including_delimiters():
    source = "  α 10 ,\tβ 42  "
    spans = deposit_spans(source)
    assert [(s["start_char"], s["end_char"]) for s in spans] == [(2, 6), (9, 13)]
    assert [source[s["start_char"]:s["end_char"]] for s in spans] == ["α 10", "β 42"]


def test_empty_deposit_is_rejected():
    with pytest.raises(ValueError, match="Empty collection deposit"):
        deposit_spans("ID 1,   ")
