"""Keep correction notices distinct from their target study, #754."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from propose_literature_notice_corrections_20261210 import primary_for  # noqa: E402


def test_notice_title_and_registered_inverse_are_both_checked():
    notice = {"doi": "n", "pmid": "10", "title": "Corrigendum: The study", "relations": [{"type": "ErratumFor", "pmid": "5"}]}
    primary = {"doi": "p", "pmid": "5", "title": "The study.", "relations": [{"type": "ErratumIn", "pmid": "10"}]}
    row = {"native_reference": "A. Author. The study. Journal 1 (1999).", "historical_candidate_doi": "n",
           "independently_identified_original_doi": "p"}
    assert primary_for(row, notice, [notice, primary]) == primary
    with pytest.raises(ValueError, match="itself cites"):
        primary_for(dict(row, native_reference="Author. Corrigendum: The study."), notice, [primary])
    with pytest.raises(ValueError, match="relation"):
        primary_for(row, notice, [dict(primary, relations=[])])
