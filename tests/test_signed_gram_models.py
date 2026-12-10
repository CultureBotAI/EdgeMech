"""Check endpoint multiplicity, class ancestry, project applicability and exact member integrity."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import compare_signed_gram_models_20261210 as gram  # noqa: E402


def test_type_fit_explicitly_requires_a_known_ancestral_path():
    classes = {"quality": {"is_a": "attribute", "mixins": ["ontology"]}, "attribute": {}, "ontology": {}}
    types = {"Quality": gram.lineage(classes, "quality")}
    assert gram.type_fit(["Quality"], types, "feature") == "fail"
    assert gram.type_fit(["Unknown", "Quality"], types, "feature") == "unknown"
    assert gram.type_fit(["Unknown", "Quality"], types, "ontology") == "pass"


@pytest.mark.parametrize("ambiguous", [[], [{"categories": ["Taxon"]}] * 2, [{"categories": []}]])
def test_unknown_subject_cannot_qualify_for_house_rule(ambiguous):
    edge = {"subject": "S", "object": "O"}
    nodes = {"S": ambiguous, "O": [{"categories": ["Quality"]}]}
    result = gram.classify(edge, nodes, {"Taxon": {"taxon"}, "Quality": {"quality"}},
                           {"domain": "entity", "range": "feature"}, lambda *args: True)
    assert result == {"subject": {"strict": "unknown", "project": "unknown"},
                      "object": {"strict": "fail", "project": "unknown"}}


def test_house_rule_preserves_strict_mismatch_and_uses_both_endpoints():
    edge = {"subject": "S", "object": "O"}
    nodes = {"S": [{"categories": ["Taxon"]}], "O": [{"categories": ["Quality"]}]}
    types = {"Taxon": {"taxon"}, "Quality": {"quality"}}
    def rule(actual, side, subject, obj):
        return actual == edge and side in {"subject", "object"} and subject == ["Taxon"] and obj == ["Quality"]
    result = gram.classify(edge, nodes, types, {"domain": "entity", "range": "feature"}, rule)
    assert result["subject"] == result["object"] == {"strict": "fail", "project": "house"}
    result = gram.classify(edge, nodes, types, {"domain": "entity", "range": "feature"}, lambda *args: None)
    assert result["subject"]["project"] == result["object"]["project"] == "outside"


def test_member_requires_whole_original_including_unselected_tail(tmp_path):
    original = b"id\tname\nfirst\tone\nlast\ttwo\n"
    meta = {"sha256": gram.sha(original), "rows": 2, "bytes": len(original)}
    path = tmp_path / "nodes.tsv"
    path.write_bytes(original)
    assert [n for n, _ in gram.member_rows(tmp_path, path.name, meta, [b"id"])] == [1, 2]
    path.write_bytes(original.replace(b"two", b"new"))
    with pytest.raises(ValueError, match="Changed original member"):
        list(gram.member_rows(tmp_path, path.name, meta, [b"id"]))
