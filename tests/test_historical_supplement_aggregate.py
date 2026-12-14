"""Guard the public output boundary and persistence of the historical baseline audit."""

import importlib.util
import json
from pathlib import Path

import pytest

MODULE = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/audit_supplemental_declarations_20261209.py"
)
spec = importlib.util.spec_from_file_location("historical_supplement", MODULE)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_aggregate_keeps_only_counts_and_pins():
    sensitive = "DO-NOT-PUBLISH-THIS"
    private = {
        "phase": "full",
        "proposed_cutoff": audit.CUTOFF,
        "union_sha256": audit.UNION,
        "revision_source_sha256": "a" * 64,
        "release_readback_sha256": audit.PILOT,
        "selected_scope_manifest_sha256": audit.SCOPE,
        "supplemental_receipt_sha256": audit.PINS,
        "fixture_declarations": [{"occurrence_id": sensitive}],
        "exact_pilot_revisions_verified": [
            {"row_location": sensitive, "selected_scope_eligible": True}
        ],
        "fixture_producer_digests_verified": {sensitive: sensitive},
        "unanticipated_private_field": sensitive,
        "archive_complete": False,
        "queue_A_count": None,
        "queue_B_count": None,
        "new_scientific_review_credit": 0,
    }
    public = audit.aggregate(private)
    assert sensitive not in json.dumps(public)
    assert public["declarations_dispositioned"] == 2
    assert public["fixture_declarations"] == public["previously_counted_pilot_revisions"] == 1
    assert public["selected_scope_eligible_pilot_revisions"] == 1


def test_publication_preserves_existing_output(tmp_path):
    path = tmp_path / "result.json"
    audit.publish(path, {"count": 1})
    assert json.loads(path.read_bytes()) == {"count": 1}
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        audit.publish(path, {"count": 2})
    assert json.loads(path.read_bytes()) == {"count": 1}
    assert list(tmp_path.iterdir()) == [path]
