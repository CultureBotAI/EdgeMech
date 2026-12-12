"""Check retrospective accounting on synthetic ledger and report files."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

PATH = Path(__file__).parents[1] / "scripts/adhoc/check_ordinary_census_successor.py"
SPEC = importlib.util.spec_from_file_location("successor", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def snapshots(tmp_path):
    outputs = []
    entries = []
    for ordinal in (1, 2):
        physical = f"{ordinal}\tdemo-{ordinal}\trow-{ordinal}"
        report = tmp_path / f"report-{ordinal}.json"
        report.write_text(json.dumps({"ordinal": ordinal}))
        entries.append(
            dict(
                ordinal=ordinal,
                occurrence_id=f"demo-{ordinal}",
                row_sha256=f"row-{ordinal}",
                census_role="authored",
                report_path=report.name,
                report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
            )
        )
        exact, authored, index = (
            tmp_path / f"{ordinal}-{name}" for name in ("exact", "authored", "index")
        )
        prior_exact = outputs[-1][0].read_text() if outputs else ""
        prior_authored = outputs[-1][1].read_text() if outputs else ""
        exact.write_text(prior_exact + physical + "\tauthored\n")
        authored.write_text(prior_authored + physical + "\n")
        index.write_text(json.dumps({"originals": entries}))
        outputs.append((exact, authored, index))
    return outputs


def test_single_addition_and_full_report_readback(tmp_path):
    prior, current = snapshots(tmp_path)
    assert MODULE.verify(tmp_path, 2, prior, current) == {
        "physical_originals": 2,
        "authored_originals": 2,
        "reports_verified": 2,
        "newly_enrolled": 1,
    }


def test_formatting_change_fails_bytewise_restoration(tmp_path):
    prior, current = snapshots(tmp_path)
    current[0].write_bytes(current[0].read_bytes().replace(b"\n", b"\r\n", 1))
    with pytest.raises(ValueError, match="ledger bytes"):
        MODULE.verify(tmp_path, 2, prior, current)


def test_old_report_is_reopened(tmp_path):
    prior, current = snapshots(tmp_path)
    (tmp_path / "report-1.json").write_text("changed")
    with pytest.raises(ValueError, match="checksum differs"):
        MODULE.verify(tmp_path, 2, prior, current)


def test_replaced_index_entry_fails(tmp_path):
    prior, current = snapshots(tmp_path)
    value = json.loads(current[2].read_bytes())
    value["originals"][0]["note"] = "changed"
    current[2].write_text(json.dumps(value))
    with pytest.raises(ValueError, match="Predecessor index"):
        MODULE.verify(tmp_path, 2, prior, current)


def test_mistyped_role_is_rejected(tmp_path):
    prior, current = snapshots(tmp_path)
    current[0].write_text(current[0].read_text().replace("authored", "authored_typo"))
    with pytest.raises(ValueError, match="Unknown census role"):
        MODULE.verify(tmp_path, 2, prior, current)


def test_boolean_index_ordinal_is_rejected(tmp_path):
    prior, current = snapshots(tmp_path)
    value = json.loads(current[2].read_bytes())
    value["originals"][0]["ordinal"] = True
    current[2].write_text(json.dumps(value))
    with pytest.raises(ValueError, match="must be an integer"):
        MODULE.verify(tmp_path, 2, prior, current)


def test_nested_retained_flag_preserves_its_json_type(tmp_path):
    prior, current = snapshots(tmp_path)
    for snapshot, flag in [(prior, False), (current, 0)]:
        value = json.loads(snapshot[2].read_bytes())
        value["originals"][0]["counts"] = {"has_report": flag}
        snapshot[2].write_text(json.dumps(value))
    with pytest.raises(ValueError, match="Predecessor index differs"):
        MODULE.verify(tmp_path, 2, prior, current)
