"""Synthetic controls for directional inputs, native participant paths and source pins."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("rhea_native_input_witnesses_20261210")


def projection(helper, subject, side_predicate="substrates"):
    family = SimpleNamespace(lr="RHEA:11", rl="RHEA:12", master="RHEA:10", bi="RHEA:13")

    def witness(route, compound, participant, reactive_part=None):
        return SimpleNamespace(
            chebi_id="CHEBI:22",
            compound_iri=compound,
            participant_iri=participant,
            route=route,
            reactive_part_iri=reactive_part,
        )

    left = witness("direct_chebi", "C1", "participant1")
    sides = {
        "left": [left, left, witness("underlying_chebi", "C2", "participant2")],
        "right": [
            witness("reactive_part_chebi", "C3", "participant3", "part2"),
            witness("reactive_part_chebi", "C3", "participant3", "part1"),
        ],
    }
    visited = []

    def chemical_participants(side):
        visited.append(side)
        return sides[side]

    native = SimpleNamespace(
        reactions={
            "RHEA:11": {"label": ["forward"], "substrates": ["left"], "products": ["right"]},
            "RHEA:12": {"label": ["reverse"], "substrates": ["right"], "products": ["left"]},
        },
        chemical_participants=chemical_participants,
    )
    report = helper.project(
        [family], native, subject, side_predicate=side_predicate, label="label", compact_compound=str
    )
    return report, visited


def test_single_directed_subject_retains_its_native_paths(helper):
    result, visited = projection(helper, "RHEA:12")
    assert visited == ["right"]
    assert result["reaction_labels"] == {"RHEA:12": "reverse"}
    assert result["rows"] == [
        [
            "RHEA:12",
            "CHEBI:22",
            "RHEA:10",
            "RL",
            [
                ["reactive_part_chebi", "C3", "participant3", "part1"],
                ["reactive_part_chebi", "C3", "participant3", "part2"],
            ],
        ]
    ]


def test_all_directions_preserve_repeated_witnesses(helper):
    result, visited = projection(helper, None)
    assert visited == ["left", "right"]
    assert result["rows"][0] == [
        "RHEA:11",
        "CHEBI:22",
        "RHEA:10",
        "LR",
        [
            ["direct_chebi", "C1", "participant1", None],
            ["direct_chebi", "C1", "participant1", None],
            ["underlying_chebi", "C2", "participant2", None],
        ],
    ]
    assert result["rows"][1:] == projection(helper, "RHEA:12")[0]["rows"]


def test_products_follow_the_asserted_direction_and_keep_all_roles(helper):
    products, visited = projection(helper, None, "products")
    assert visited == ["right", "left"]
    forward, reverse = products["rows"]
    assert forward[:4] == ["RHEA:11", "CHEBI:22", "RHEA:10", "LR"]
    assert reverse[:4] == ["RHEA:12", "CHEBI:22", "RHEA:10", "RL"]
    assert forward[4] == projection(helper, "RHEA:12")[0]["rows"][0][4]
    assert reverse[4] == projection(helper, "RHEA:11")[0]["rows"][0][4]
    assert projection(helper, "RHEA:11", "products")[0]["rows"] == [forward]


@pytest.mark.parametrize("subject", ["RHEA:10", "RHEA:13", "RHEA:999", ""])
def test_selector_requires_a_directed_subject(helper, subject):
    with pytest.raises(ValueError, match="LR/RL"):
        projection(helper, subject)


@pytest.mark.parametrize("name", ["rhea.rdf.gz", "rhea-directions.tsv"])
def test_changed_native_input_fails(helper, tmp_path, name):
    (tmp_path / name).write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        helper.checked_bytes(tmp_path, name)
