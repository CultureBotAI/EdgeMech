"""Guard the release-scoped six-axis packet for the shape observation (#338)."""

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/adhoc"))
from trace_plantarum_cell_shape_20261209 import QUOTE, check_assessment_scope  # noqa: E402


@pytest.mark.parametrize(("axis", "overclaim"), [
    ("claim", "CONTRADICTED_AS_STATED"), ("claim", "SUPPORTED_AS_STATED"),
    ("literature", "REFUTES"), ("source_fidelity", "CONTRADICTED"),
    ("source_fidelity", "SUPPORTED"),
])
def test_percentage_requires_exact_scope_evidence(axis, overclaim):
    packet = yaml.safe_load((ROOT / "docs/reviews/metatraits-plantarum-cell-shape-20261209.yaml").read_bytes())
    evidence = {
        "metatraits": {"producer_percentage": "0.0", "raw_name_recorded_in_finalizer": False},
        "release": {"fields": {"has_percentage": "0.0"}}, "paper": {"snippet": QUOTE},
    }
    check_assessment_scope(packet, evidence)
    packet["preparation_assessments"][axis]["category"] = overclaim
    with pytest.raises(ValueError):
        check_assessment_scope(packet, evidence)
