"""Check that a source-fidelity successor stays bound to its observation and paper (#333)."""

import importlib
from copy import deepcopy
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def example(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "scripts/adhoc"))
    review = importlib.import_module("verify_plantarum_source_bound_assessment_20261209")
    prior = yaml.safe_load(review.PRIOR.read_bytes())
    packet = yaml.safe_load(review.SUCCESSOR.read_bytes())
    occurrence = prior["occurrence"]
    witness = packet["evidence"]
    source = prior["evidence"]["retained_raw"]
    shape = {
        "name": source["field"],
        "majority_label": source["majority_label"],
        "percentages": source["percentages"],
        "num_observations": source["observations"],
        "unique_databases": source["databases"],
    }
    passage = {"doi": review.PAPER, "snippet": review.QUOTE}
    case = {
        "release": {
            "ordinal": occurrence["ordinal"],
            "occurrence_id": occurrence["occurrence_id"],
            "row_sha256": occurrence["row_sha256_including_lf"],
            "fields": {
                "has_percentage": occurrence["has_percentage"],
                "publications": occurrence["publications"],
            },
        },
        "metatraits": {
            "raw_sha256": source["sha256"],
            "producer_data_row": 2014457,
            "raw_cell_shape": deepcopy(shape),
            "producer_percentage": "0.0",
        },
        "paper": deepcopy(passage),
    }
    location = {
        "release_ordinal": occurrence["ordinal"],
        "release_row_sha256": occurrence["row_sha256_including_lf"],
        "species_summary": {
            "line": source["line_one_based"],
            "sha256": witness["source_line_sha256"],
            "shape_index": 154,
        },
        "producer_edge": {"row": 2014457, "sha256": witness["producer_row_sha256"]},
        "identity_route": "species_producer_disambiguated",
    }
    return review, packet, prior, case, location, shape, passage


def test_bound_reassessment_preserves_original(example):
    review, packet, prior, case, location, shape, passage = example
    review.validate_packet(packet, prior, case, location, shape, passage)
    assert prior["preparation_assessments"]["source_fidelity"]["category"] == "NOT_ASSESSABLE"
    assert packet["assessments"]["source_fidelity"]["category"] == "CONTRADICTED"


@pytest.mark.parametrize(
    "change",
    [
        "wrong_field",
        "ambiguous_species",
        "paper_percentage",
        "wrong_source",
        "biological_claim",
        "credit",
    ],
)
def test_misbound_or_promoted_assessment_fails(example, change):
    review, packet, prior, case, location, shape, passage = example
    if change == "wrong_field":
        location["species_summary"]["shape_index"] += 1
    elif change == "ambiguous_species":
        location["identity_route"] = "ambiguous_release_node_or_label"
    elif change == "paper_percentage":
        packet["assessments"]["literature"]["category"] = "REFUTES"
    elif change == "wrong_source":
        packet["evidence"]["paper_doi"] = "10.1000/other"
    elif change == "biological_claim":
        shape["percentages"]["true"] = 0
    else:
        packet["production_credit"] = 1
    with pytest.raises(ValueError):
        review.validate_packet(packet, prior, case, location, shape, passage)
