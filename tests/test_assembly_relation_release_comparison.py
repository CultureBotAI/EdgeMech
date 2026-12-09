"""Protect exact source lineage, direction and occurrence multiplicity across the two graphs."""

import gzip
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_assembly_relations_across_graphs_20261209")


def test_symmetric_pair_lookup_requires_direction_relation_and_native_row(reader):
    old = {
        "subject": "lpsn:1",
        "object": "ncbi.assembly:GCF_1.1",
        "predicate": "biolink:close_match",
        "relation": "skos:closeMatch",
        "source_record": "source-row-1",
        "primary_knowledge_source": "infores:microbedecoder",
    }
    revised = {
        **old,
        "subject": old["object"],
        "object": old["subject"],
        "predicate": "biolink:in_taxon",
        "relation": "RO:0002162",
    }

    def counts(previous, later):
        return reader.compare(
            {"phase": "full", "rows": previous},
            {"phase": "full", "member_sha256": reader.OCT_EDGES, "rows": later},
        )["counts"]

    assert counts([old], [revised]) == {"verified_direction_relation_and_source_row": 1}
    for changed in (
        {"source_record": "source-row-2"},
        {"primary_knowledge_source": "infores:other"},
        {"predicate": "biolink:subclass_of"},
        {"relation": "skos:closeMatch"},
        {"subject": old["subject"], "object": old["object"]},
    ):
        assert counts([old], [{**revised, **changed}]) == {"other_or_ambiguous_retained_binding": 1}
    assert counts([old], [revised, old]) == {"close_match_still_present_for_pair": 1}
    assert counts([old, old], [revised]) == {"ambiguous_original_binding": 2}
    assert counts([old], [revised, revised]) == {"other_or_ambiguous_retained_binding": 1}
    assert counts([old], [{**revised, "subject": "ncbi.assembly:GCF_1.10"}]) == {"pair_absent": 1}
    # A different native source also asserting the revised relationship does not
    # invalidate the first binding, but the endpoint pair is then no longer unique.
    result = reader.compare(
        {"phase": "full", "rows": [old]},
        {
            "phase": "full",
            "member_sha256": reader.OCT_EDGES,
            "rows": [revised, {**revised, "source_record": "source-row-2"}],
        },
    )
    assert result["counts"] == {"verified_direction_relation_and_source_row": 1}
    assert result["october_pair_cardinalities"] == [
        {"rows_on_same_endpoints": 2, "original_occurrences": 1}
    ]


def test_comparison_rejects_modified_projection(reader, tmp_path):
    path = tmp_path / "projection.gz"
    path.write_bytes(gzip.compress(b'{"phase":"full","rows":[]}'))
    with pytest.raises(ValueError, match="Unrecognized original projection"):
        reader.verified_projection(path, "original")
