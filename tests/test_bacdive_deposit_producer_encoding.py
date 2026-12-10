"""Keep the authenticated historical punctuation rule separate from literal accession identity."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import trace_bacdive_deposit_producer_encoding_20261210 as study  # noqa: E402


def test_historical_ascii_punctuation_and_length_policy():
    assert study.historical_target(' C ("A":2) ') == study.STRAIN + "C-A-2"
    assert study.historical_target("AA") is None
    assert study.historical_target("CC [1]") == study.STRAIN + "CC-[1]"


def test_two_raw_tokens_can_collapse_to_one_historical_target():
    record = {
        "External links": {"culture collection no.": "C C:2,C (C)-2;kept,C (C):2", "@ref": 3},
        "Reference": [{"@id": 3, "doi/url": "source"}],
    }
    target = study.STRAIN + "C-C-2"
    found = study.match_record(record, 7, {target}, {"doi_occurrences": []})[target]
    assert [(m["comma_token_index"], m["original_token"]) for m in found["matches"]] == [
        (0, "C C:2"),
        (2, "C (C):2"),
    ]
    assert found["field_references"]["items"][0]["candidates"][0]["item"] == "/7/Reference/0"
