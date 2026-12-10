"""Keep citation roles and multiple physical assertions distinct in the September residual."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("reconcile_authored_residual_citations_20261210")


def test_empty_publications_does_not_hide_an_identifier_endpoint(mod):
    cells = mod.citation_cells(
        {"object": "doi:10.1000/Foo", "publications": "", "source_record": "sha256:1234#record=18"}
    )
    assert cells["identifiers"] == [
        {"role": "object", "kind": "doi", "key": "10.1000/foo", "literal": "10.1000/Foo"}
    ]
    assert cells["cells"] == {}
    assert cells["source_locators"] == {"source_record": "sha256:1234#record=18"}


def test_identifier_in_publications_keeps_its_role(mod):
    cells = mod.citation_cells({"publications": "PMID:21|DOI:10.1000/Foo", "source_citation": "NA"})
    assert {(i["kind"], i["key"], i["role"]) for i in cells["identifiers"]} == {
        ("doi", "10.1000/foo", "publications"),
        ("pmid", "21", "publications"),
    }
    assert cells["cells"]["source_citation"] == "NA"


def test_matching_triples_preserve_other_sources_and_differing_percentages(tmp_path, mod):
    cols = [
        "subject",
        "predicate",
        "object",
        "primary_knowledge_source",
        "relation",
        "has_percentage",
    ]
    released = dict(zip(cols, ["S", "P", "O", "one", "R", "0"], strict=True))
    data = (
        "\n".join(
            (
                "\t".join(cols),
                "S\tP\tO\tone\tR\t0",
                "S\tP\tO\tone\tR\t100",
                "S\tP\tO\ttwo\tR\t0",
                "S\tP\tOther\tone\tR\t0",
            )
        )
        + "\n"
    )
    member = tmp_path / "edges.tsv"
    member.write_text(data)
    row = {
        "ordinal": 15,
        "release": {"source": "one", "relation": "R"},
        "historical_producer_matches": [],
    }
    targets = {(b"S", b"P", b"O"): [row]}
    mod.match_producer(member, mod.digest(data.encode()), targets, "sample", {15: released})
    found = row["historical_producer_matches"]
    assert [v["physical_line"] for v in found] == [2, 3, 4]
    assert [v["same_relation_and_source"] for v in found] == [True, True, False]
    assert [v["differing_shared_columns"] for v in found] == [
        [],
        ["has_percentage"],
        ["primary_knowledge_source"],
    ]
    with pytest.raises(ValueError, match="digest changed"):
        mod.match_producer(member, "0" * 64, targets, "sample", {15: released})


def test_malformed_native_row_refused(mod):
    with pytest.raises(ValueError, match="Malformed table"):
        mod.decode(b"X\tY\n", ["subject", "predicate", "object"])
