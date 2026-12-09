"""Accession boundary regressions for the 2026-12-09 nomenclature trace."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from check_bacdive140893_name_candidate_20261209 import checked_candidate  # noqa: E402
from trace_kacc16954_designations_20261209 import find_names  # noqa: E402


def test_designations_and_accessions_remain_distinct():
    sample = b"5GH218-14; 5GH18-14T; 5gh22-11; kgmicrobe.strain:KACC-16954; JCM 30862"
    assert find_names(sample) == {"suspect", "type_sentence", "abstract_opening", "kacc", "jcm"}


def test_names_have_identifier_boundaries():
    assert find_names(b"KACC169540 15GH218-14 5GH18-14TTY JCM308629") == set()


def test_candidate_preserves_other_field_bytes_and_line_ending():
    cols = ["id", "name", "description"]
    old = b"kgmicrobe.strain:bacdive_140893\t5GH218-14\tverbatim 5GH218-14\r\n"
    new = b"kgmicrobe.strain:bacdive_140893\t5GH18-14\tverbatim 5GH218-14\r\n"
    spec = {"field": "name", "old_value": "5GH218-14", "candidate_value": "5GH18-14",
            "source_row_sha256_including_lf": hashlib.sha256(old).hexdigest(),
            "candidate_row_sha256_including_lf": hashlib.sha256(new).hexdigest()}
    assert checked_candidate(old, cols, spec) == new
    with pytest.raises(ValueError, match="source row bytes"):
        checked_candidate(old.replace(b"verbatim", b"stale"), cols, spec)
