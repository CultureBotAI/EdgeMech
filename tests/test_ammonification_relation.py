"""Release selection, model boundaries and canary authentication, December 2026."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import audit_ammonification_relation_20261210 as audit  # noqa: E402


def test_physical_occurrences_keep_their_own_eligibility_and_relations(tmp_path):
    header = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\textra\n"
    native = b"S\tMETPO:2000603\tT\tRO:0002215\tproducer:A\t\n"
    other = b"S\tMETPO:2000604\tT\tRO:different\tproducer:B\t\n"
    outside = b"S\tp\tMETPO:2000603\tRO:0002215\tproducer:A\t\n"
    data = header + native * 3 + other + outside
    members = {audit.EDGE: {"sha256": audit.gram.sha(data), "bytes": len(data), "rows": 5}}
    (tmp_path / audit.EDGE).write_bytes(data)
    rows, excluded = audit.select(tmp_path, members, [True, True, False, True, True], True)
    assert [r["ordinal"] for r in rows] == [1, 2, 4]
    assert rows[0]["row_sha256"] == rows[1]["row_sha256"]
    assert rows[2]["relation"] == "RO:different"
    assert excluded == {("METPO:2000603", "RO:0002215", "producer:A"): 1}
    (tmp_path / audit.EDGE).write_bytes(data + outside)
    with pytest.raises(ValueError, match="Changed original member"):
        audit.select(tmp_path, members, [False] * 6, True)


@pytest.mark.parametrize(
    ("nodes", "expected"),
    [
        ([], ("missing", (), ("unknown", "unknown"))),
        ([{"categories": ["A"]}] * 2, ("multiple", (), ("unknown", "unknown"))),
        ([{"categories": ["B", "A"]}], ("unique", ("A", "B"), ("pass", "pass"))),
        ([{"categories": ["unregistered"]}], ("unique", ("unregistered",), ("unknown", "unknown"))),
    ],
)
def test_all_actual_categories_and_node_resolution(nodes, expected):
    types = {"A": {"chemical entity"}, "B": {"occurrent"}}
    assert audit.endpoint(nodes, types, ["occurrent", "chemical entity"]) == expected


def test_only_actual_relation_is_compared_with_capable_of_range():
    pilot = {
        "ordinal": audit.PILOT,
        "predicate": "METPO:2000604",
        "relation": audit.RELATION,
        "source": "infores:metatraits",
        "subject": "NCBITaxon:100",
        "object": "CHEBI:16301",
        "row_sha256": audit.PILOT_ROW,
    }
    other = dict(pilot, ordinal=2, relation="other")
    nodes = {
        "NCBITaxon:100": [{"categories": ["Taxon"]}],
        "CHEBI:16301": [{"categories": ["Chemical"]}],
    }
    result = audit.aggregate(
        [pilot, other],
        nodes,
        {},
        {"Taxon": {"named thing"}, "Chemical": {"chemical entity"}},
        {},
        {"edges": "a" * 64},
    )
    groups = {g["relation"]: g for g in result["groups"]}
    assert groups[audit.RELATION]["strict_relation_range"] == "fail"
    assert groups["other"]["strict_relation_range"] == "not_applicable"
    assert groups["other"]["chemical_target"] == "pass"


def test_changed_pilot_cannot_supply_the_original_complete_pin(tmp_path):
    p = tmp_path / "pilot.json"
    p.write_bytes(b'{"eligible_occurrences": 1}')
    with pytest.raises(ValueError, match="Wrong source"):
        audit.gram.checked(p, audit.PILOT_RECEIPT)
