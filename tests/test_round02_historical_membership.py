"""Round02 packet attribution and release lineage boundaries from the #224 archive audit."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("audit_round02_historical_membership_20261209")


@pytest.mark.parametrize(("n", "category"), [(0, "none"), (1, "one"), (2, "multiple")])
def test_triple_match_never_transfers_a_transform_only_assessment(audit, n, category):
    source = dict(
        occurrence_id="t",
        row_number=4127777,
        transform_row_number=3378887,
        origin_transform="source.tsv",
    )
    crosswalk = dict(
        transform_id="t",
        global_number=4127777,
        transform_number=3378887,
        origin="source.tsv",
        classification="transform_lineage_only",
        same_triple_release_rows=n,
    )
    assert audit.transform_comparison(source, crosswalk) == dict(
        same_triple_release_matches=n, same_triple_class=category, certified_release_lineage=False
    )
    with pytest.raises(ValueError, match="transform row coordinates"):
        audit.transform_comparison(source, crosswalk | {"transform_id": "another"})
    with pytest.raises(ValueError, match="transform row coordinates"):
        audit.transform_comparison(source, crosswalk | {"transform_number": 4127777})
    with pytest.raises(ValueError, match="release lineage"):
        audit.transform_comparison(source, crosswalk | {"classification": "certified"})


def test_only_attributable_six_axis_packets_enter_the_round_count(audit):
    axes = ["claim", "literature", "object_node", "relation", "source_fidelity", "subject_node"]
    packet = dict(
        reviewer="reviewer-a",
        case_id="first-01",
        occurrence_id="t",
        mode="round",
        completion="partial",
        kg_admissions=0,
        canonical_persistence_asserted=False,
        assessments=[
            dict(axis=a, authored_assessment_sha256="a" * 64, category="UNKNOWN") for a in axes
        ],
    )

    def count(changes):
        data = json.dumps(packet | changes).encode()
        return audit.submitted_assessment(data, "reviewer-a", "first-01", "t")

    assert count({})["authored_axes"] == 6
    for change in (
        {"reviewer": "reviewer-b"},
        {"case_id": "fresh-04"},
        {"occurrence_id": "another"},
    ):
        with pytest.raises(ValueError, match="packet attribution"):
            count(change)
    unrelated = [*packet["assessments"][:-1], packet["assessments"][-1] | {"axis": "unrelated"}]
    with pytest.raises(ValueError, match="authored axes"):
        count({"assessments": unrelated})
    with pytest.raises(ValueError, match="duplicate axis"):
        count({"assessments": [*packet["assessments"][:-1], packet["assessments"][0]]})
    for change in (
        {"kg_admissions": 1},
        {"kg_admissions": False},
        {"canonical_persistence_asserted": True},
    ):
        with pytest.raises(ValueError, match="source admissions and persistence"):
            count(change)
