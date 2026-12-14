"""Preserve the authored single-case judgment and its zero native credits (#347, #348)."""
import hashlib
import importlib
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def checker(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("verify_bacdive_140893_shape_preparation_20261209")


def test_supported_biology_and_incorrect_model_can_coexist(checker):
    packet = yaml.safe_load(checker.checked(checker.PACKET, checker.PACKET_SHA))
    axes = checker.check_interpretation(packet)
    assert axes["claim"] == "SUPPORTED_AS_STATED"
    assert axes["relation"] == axes["subject_node"] == "INCORRECT"
    assert packet["production_credit"] == 0


@pytest.mark.parametrize(("path", "replacement"), [
    (("assessments", "literature", "category"), "REFUTES"),
    (("assessments", "claim", "scope"), "All members of the genus share this shape."),
    (("identity_scope", "formal_type_designation"), "5GH22-11"),
    (("native_review_saved",), True),
    (("scientific_review_credit",), 1),
    (("production_credit",), False),
])
def test_successor_repin_requires_distinct_evidence_and_review(checker, path, replacement, tmp_path, monkeypatch):
    packet = yaml.safe_load(checker.PACKET.read_bytes())
    parent = packet
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = replacement
    revised = tmp_path / "repinned.yaml"
    data = yaml.safe_dump(packet).encode()
    revised.write_bytes(data)
    monkeypatch.setattr(checker, "PACKET", revised)
    monkeypatch.setattr(checker, "PACKET_SHA", hashlib.sha256(data).hexdigest())
    with pytest.raises(ValueError, match="requires separate review|cannot confer"):
        checker.verify(tmp_path, tmp_path)
