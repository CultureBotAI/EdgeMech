"""Check scientific-preparation bounds for a morphology reference lead."""
import hashlib
import importlib
from io import BytesIO
from pathlib import Path

import pytest


def test_field_doi_keeps_noncanonical_and_ambiguous_rows_unresolved(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("link_bacdive_cell_shape_citations_20261209")
    observation = {"reference_links": [{"resolution": "unique", "entries": [
        {"doi_occurrences": [{"role": "reference_doi"}]}]}]}
    for relation, producers, strains, expected in [
        ("RO:0002200", [1], 1, "shape_field_with_linked_bibliographic_doi"),
        ("RO:other", [1], 1, "noncanonical_relation"),
        ("RO:0002200", [1, 2], 1, "producer_row_missing_or_ambiguous"),
        ("RO:0002200", [1], 2, "strain_missing_or_ambiguous"),
    ]:
        assert mod.field_disposition(relation, producers, strains, [observation]) == expected


def test_single_ordinal_authenticates_rows_outside_selected_family(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("link_bacdive_cell_shape_citations_20261209")
    head = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\n"
    row = b"x\tbiolink:has_phenotype\tMETPO:123\tRO:0002200\tinfores:bacdive\n"
    data = row + b"unselected\n"
    sha = hashlib.sha256(head + data).hexdigest()
    assert [n for n, _, _ in mod.scan_edges(BytesIO(data), head, sha, {b"METPO:123"}, ordinal=1)] == [1]
    with pytest.raises(ValueError, match="Original TSV"):
        list(mod.scan_edges(BytesIO(data + b"changed\n"), head, sha, {b"METPO:123"}, ordinal=1))
