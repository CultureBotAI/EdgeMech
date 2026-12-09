"""Eight native taxon crosswalks, #470, 2026-12-09: distinguish source fields and endpoints."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("assess_eight_taxon_crosswalks_20261209")


def route(audit, target, original="", gold_xref="NCBITaxon:10"):
    edge = dict(
        subject="lpsn:2",
        predicate="biolink:close_match",
        source_record="subject record",
        target=target,
        original_object=original,
    )
    producer = {k: edge[k] for k in ("subject", "predicate", "source_record", "original_object")}
    producer.update(
        object=target,
        relation="skos:closeMatch",
        primary_knowledge_source="infores:microbedecoder",
        data_ordinal=100,
        member_line_sha256="verified",
    )
    return audit.producer_route(
        edge,
        {"NCBI_Taxonomy_ID": "10", "GOLD_Organism_ID": "Go1"},
        [producer],
        {"gold:Go1": {"id": "gold:Go1", "name": "other taxon", "xref": gold_xref}},
    )


def test_same_released_target_retains_two_source_fields(audit):
    direct = route(audit, "NCBITaxon:10")
    folded = route(audit, "NCBITaxon:10", "gold:Go1")
    assert (direct["column"], direct["literal"]) == ("NCBI_Taxonomy_ID", "10")
    assert (folded["column"], folded["literal"]) == ("GOLD_Organism_ID", "Go1")
    assert direct["route"] != folded["route"]


def test_literal_gold_preserves_own_endpoint(audit):
    native = route(audit, "gold:Go1")
    assert native["route"] == "native_gold_organism"
    assert native["compare_taxon"] == "NCBITaxon:10"
    assert native["gold_declaration"]["id"] == "gold:Go1"


@pytest.mark.parametrize(
    "target, original, xref",
    [
        ("NCBITaxon:10", "gold:Go1", "NCBITaxon:12"),
        ("NCBITaxon:10", "gold:Go2", "NCBITaxon:10"),
        ("gold:Go2", "", "NCBITaxon:10"),
    ],
)
def test_mismatched_native_fold_or_target_is_rejected(audit, target, original, xref):
    with pytest.raises(ValueError):
        route(audit, target, original, xref)


def test_member_row_sha_drops_only_the_projected_data_ordinal(audit):
    raw = b"0\tid\tname\n7\ttaxon:1\tA name\n"
    (row,) = audit.numbered_rows(raw)
    assert row["member_line_sha256"] == audit.digest(b"taxon:1\tA name\n")
    assert row["data_ordinal"] == 7
