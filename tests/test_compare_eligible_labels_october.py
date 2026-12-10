"""Check literal October ID multiplicity, conserved occurrences, and private receipt publication."""

import hashlib
import importlib
import io
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_eligible_labels_october_20261210")


def test_complete_member_blank_absent_duplicate_and_source_positions(audit):
    raw = b"id\tname\nA\tcorrected\nB\t \nR\tone\nR\t\nX\tother\n"
    hits, member = audit.scan_nodes(io.BytesIO(raw), {"A", "B", "C", "R"})
    assert member == {"rows": 5, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    assert [audit.state(hits[key]) for key in "ABCR"] == list(audit.STATES)
    for line, offset, digest, named in hits["R"]:
        physical = raw.splitlines(keepends=True)[line - 1]
        assert raw[offset:offset + len(physical)] == physical
        assert hashlib.sha256(physical).hexdigest() == digest
        assert named is (physical == b"R\tone\n")


def test_occurrence_exclusivity_and_two_role_self_loop(audit):
    rows = [(1, "a", "1", "A", "A"), (2, "b", "2", "A", "B"),
            (3, "c", "3", None, "C"), (4, "d", "4", None, "R")]
    hits = {"A": [[1, 1, "h", True]], "B": [[2, 2, "h", False]], "C": [],
            "R": [[3, 3, "h", True], [4, 4, "h", True]]}
    result = audit.comparison(rows, hits)
    assert result["all_affected_roles_have_one_named_match"] == 1
    assert result["at_least_one_affected_role_unresolved"] == 3
    assert result["both_affected_roles_same_id"] == 1
    assert result["occurrences_touching_each_state"]["one_named"] == 2
    assert result["occurrences_by_disjoint_state_set"] == {
        "one_named": 1, "one_blank+one_named": 1, "absent": 1, "multiple": 1
    }
    assert result["roles_by_state"]["subject"]["one_named"] == 2
    assert result["roles_by_state"]["object"]["one_named"] == 1


def test_existing_private_or_readable_file_refused(audit, tmp_path):
    target = tmp_path / "receipt.gz"
    audit.publish(target, b"case")
    assert target.read_bytes() == b"case"
    assert target.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        audit.publish(target, b"case")
    target.chmod(0o644)
    with pytest.raises(FileExistsError):
        audit.publish(target, b"case")
    assert target.stat().st_mode & 0o777 == 0o644


def test_unpinned_archive_is_rejected_before_parsing(audit, tmp_path):
    archive = tmp_path / "graph.tar.gz"
    archive.write_bytes(b"unbound")
    with pytest.raises(ValueError, match="Digest mismatch"):
        audit.october(archive, {"A"})
