"""Check exact LPSN CURIE matching, occurrence multiplicity and the separate October lookup."""

import importlib
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("join_lpsn_subspecies_assembly_occurrences_20261209")


def entry(n, taxon):
    source = dict(source_record=f"source#{n}", primary_knowledge_source="infores:microbedecoder")
    genome = f"ncbi.assembly:GCF_{n}.1"
    return dict(
        original=dict(
            subject=taxon,
            object=genome,
            ordinal=n,
            occurrence_id=f"occ-{n}",
            predicate="biolink:close_match",
            relation="skos:closeMatch",
            **source,
        ),
        october_pair_rows=[
            dict(
                subject=genome,
                object=taxon,
                ordinal=n + 20,
                predicate="biolink:in_taxon",
                relation="RO:0002162",
                **source,
            )
        ],
    )


def test_repeated_taxon_distinct_occurrences_and_larger_unrelated_curie(reader):
    names = reader.labels(
        b"record_no,genus_name,sp_epithet,subsp_epithet\n1,A,b,c\n10,A,b,\n2,D,e,f\n"
    )
    assert set(names) == {"lpsn:1", "lpsn:2"}
    assert names["lpsn:1"]["proposed"] == "A b subsp. c"
    a, b = entry(1, "lpsn:1"), entry(2, "lpsn:1")
    relations = {"results": [a, b, entry(3, "lpsn:10")]}
    nodes = {
        "nodes": {
            "lpsn:1": [{"category": "biolink:OrganismTaxon"}],
            **{r["original"]["object"]: [{"category": "biolink:Genome"}] for r in (a, b)},
        }
    }
    output = reader.overlap(names, relations, nodes)
    assert (output["distinct_matching_subspecies"], output["matching_original_occurrences"]) == (
        1,
        2,
    )
    assert output["crosswalks_per_matching_subspecies"] == {2: 1}
    assert reader.overlap(names, relations, nodes, 2)["results"] == [output["results"][1]]
    with pytest.raises(ValueError, match="missing"):
        reader.overlap(names, relations, nodes, 3)
    with pytest.raises(ValueError, match="Duplicate original"):
        reader.overlap(names, {"results": [a, a]}, nodes)
    changed = deepcopy(a)
    changed["october_pair_rows"][0]["source_record"] = "wrong source"
    with pytest.raises(ValueError, match="graph binding"):
        reader.overlap(names, {"results": [changed]}, nodes)


def test_native_label_requires_every_epithet_and_unique_numeric_id(reader):
    head = b"record_no,genus_name,sp_epithet,subsp_epithet\n"
    for rows in (b"2,A,,c\n", b"2,A,b,c\n2,A,b,d\n", b"x,A,b,c\n"):
        with pytest.raises(ValueError, match="GSS"):
            reader.labels(head + rows)
