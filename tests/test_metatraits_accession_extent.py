"""Regression cases for counting both collection endpoint grammars once per occurrence."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_metatraits_accession_endpoints_20261209 import empty_counts, summarize_pair


@pytest.mark.parametrize("subject,obj,expected", [
    (b"kgmicrobe.strain:AB-1", b"kgmicrobe.strain:IFO-3283-01", (1, 1, 1, 1, 1, 1)),
    (b"kgmicrobe.strain:Genus_species_X-1", b"NCBITaxon:1", (1, 0, 1, 0, 0, 0)),
    (b"NCBITaxon:123", b"kgmicrobe.strain:AB-1", (0, 1, 1, 1, 0, 1)),
    (b"kgmicrobe.strain:AB-0", b"kgmicrobe.strain:AB-1-0X", (1, 1, 1, 0, 0, 0)),
    (b"GTDB:ABC", b"METPO:123", (0, 0, 0, 0, 0, 0)),
])
def test_each_original_contributes_to_either_role_once(subject, obj, expected):
    counts = empty_counts()
    summarize_pair(counts, subject, obj)
    assert counts["occurrences"] == 1
    assert tuple(counts[k] for k in ("subject_namespace", "object_namespace", "either_namespace",
                                      "either_simple_form", "either_compound_form", "either_collection_form")) == expected
