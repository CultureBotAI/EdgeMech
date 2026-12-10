"""Check physical selection, literal category boundaries and named scope accounting."""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import audit_capable_relation_ranges_20261210 as audit  # noqa: E402


@pytest.fixture
def classes():
    return audit.model_classes(
        {
            "classes": {
                "occurrent": {"mixin": True},
                "physical": {},
                "process": {"mixins": ["occurrent"]},
                "direct": {"is_a": "occurrent"},
                "both": {"mixins": ["process"], "is_a": "direct"},
                "only a mixin": {"mixin": True},
                "RNA product": {"is_a": "physical"},
                "knowledge graph": {},
                "KnowledgeGraph": {},
            }
        }
    )


@pytest.mark.parametrize(
    ("raw", "wanted"),
    [
        ([], ("missing", "unknown", (), False, False, False)),
        (["biolink:Process", "biolink:Process"], ("multiple", "unknown", (), False, False, False)),
        (["biolink:Process"], ("unique", "pass", ("via_mixin",), False, False, False)),
        (["biolink:Both"], ("unique", "pass", ("is_a", "via_mixin"), False, False, False)),
        (["biolink:Occurrent"], ("unique", "pass", ("literal",), False, True, False)),
        (["biolink:RNAProduct"], ("unique", "fail", (), False, False, False)),
        (["biolink:OnlyAMixin"], ("unique", "fail", (), False, True, False)),
        (["biolink:KnowledgeGraph"], ("unique", "unknown", (), True, False, False)),
        (
            ["biolink:Process|biolink:Missing"],
            ("unique", "pass", ("via_mixin",), True, False, True),
        ),
        (["biolink:Physical|"], ("unique", "unknown", (), True, False, True)),
    ],
)
def test_literal_node_and_class_boundaries(classes, raw, wanted):
    assert audit.classify(raw, classes) == wanted


def test_full_release_column_mask_duplicates_and_scope(tmp_path, monkeypatch):
    header = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\trest\n"
    raw = b"S\tMETPO:2000103\tO\tRO:0002215\tinfores:bacdive\t\n"
    other = b"S\tRO:0002215\tO\tother\tinfores:bacdive\tRO:0002215\t\n"
    body = header + raw * 3 + other
    (tmp_path / audit.EDGE).write_bytes(body)
    members = {audit.EDGE: {"rows": 4, "bytes": len(body), "sha256": audit.gram.sha(body)}}
    monkeypatch.setattr(audit, "PILOT", 1)
    monkeypatch.setattr(audit, "PILOT_SHA", audit.gram.sha(raw))
    witness = audit.original_id(2, raw, members)
    known = {2: [("example", audit.gram.sha(raw), witness)]}
    grouped, excluded, pilot = audit.selection(
        tmp_path, members, [True, True, False, True], True, known
    )
    assert sum(grouped.values()) == 2 and sum(excluded.values()) == 1
    assert len(grouped) == 2 and pilot["prior_scopes"] == ["bacdive_native_580"]
    assert pilot["occurrence_id"] != witness
    with pytest.raises(ValueError, match="Prior original"):
        audit.selection(
            tmp_path,
            members,
            [True] * 4,
            True,
            {2: [("example", audit.gram.sha(raw), pilot["occurrence_id"])]},
        )


def test_overlapping_prior_occurrences_and_unknown_are_conserved(classes):
    grp = Counter({(b"S", b"p", b"A", ("one", "two")): 3, (b"S", b"p", b"B", ()): 2})
    output = audit.summarize(grp, {}, {b"A": ("biolink:Physical",)}, classes, {}, {})
    assert output["eligible_occurrences"] == 5
    assert output["range_outcomes"] == {"pass": 0, "fail": 3, "unknown": 2}
    assert len(output["disjoint_prior_partitions"]) == 2
    assert output["disjoint_prior_partitions"][1]["range_outcomes"]["fail"] == 3
    assert output["object_node_resolution"] == {"unique": 3, "missing": 2, "multiple": 0}
    with pytest.raises(ValueError, match="Prior physical"):
        audit.summarize(grp, {}, {b"A": ("biolink:Physical",)}, classes, {}, {}, expected=Counter())
