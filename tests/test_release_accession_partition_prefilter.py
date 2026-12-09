"""Check one-count-per-occurrence boundaries for the frozen accession prefilter."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def prefilter(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("prefilter_release_accession_partitions_20261209")


def test_mixed_and_repeated_endpoints_and_explicit_locators(prefilter):
    raw = [
        b"kgmicrobe.strain:DSM-12\tkgmicrobe.strain:DSM-12\t\n",
        b"kgmicrobe.strain:DSM-12\tkgmicrobe.strain:A-1\thttps://bacdive.dsmz.de/strain/9\n",
        b"kgmicrobe.strain:DSM-0\tkgmicrobe.strain:DSM-012\t\n",
        b"kgmicrobe.strain:bacdive_2\tother\t\n",
        b"other\tother\thttps://bacdive.dsmz.de/strain/09\n",
        b"kgmicrobe.strain:DSM-42\tother\t\n",
    ]
    result = prefilter.summarize(
        range(101, 107), raw, bytes([31]), 101, 106, ["subject", "object", "publications"]
    )
    assert result == {
        "rows": 6,
        "eligible": 5,
        "excluded": 1,
        "supported_only": 1,
        "supported_and_unsupported": 1,
        "unsupported_only": 1,
        "neither": 2,
        "supported": 2,
        "with_explicit_locator": 2,
        "supported_with_explicit_locator": 1,
    }


def test_holes_in_bitmap_preserve_original_ordinal(prefilter):
    header = ["subject", "object", "publications"]
    rows = [b"other\tother\t\n"] * 9
    rows[8] = b"other\tkgmicrobe.strain:KACC-12\t\n"
    counts = prefilter.summarize(range(40, 49), rows, b"\x00\x01", 40, 48, header)
    assert (counts["eligible"], counts["supported"], counts["excluded"]) == (1, 1, 8)
    with pytest.raises(ValueError, match="padding"):
        prefilter.summarize(range(40, 49), rows, b"\x00\x81", 40, 48, header)
    with pytest.raises(ValueError, match="sequence"):
        prefilter.summarize([40] * 9, rows, b"\x00\x01", 40, 48, header)


def test_repeat_and_publication_text_do_not_create_accession(prefilter):
    rows = [
        b"other\tother\tkgmicrobe.strain:KACC-12|https://bacdive.dsmz.de/strain/3|https://bacdive.dsmz.de/strain/3\n"
    ]
    counts = prefilter.summarize([1], rows, b"\x01", 1, 1, ["subject", "object", "publications"])
    assert counts["neither"] == counts["with_explicit_locator"] == 1
    assert counts["supported"] == 0
