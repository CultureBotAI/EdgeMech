"""The public citation queue and worker reject ambiguous derived artifacts (#305)."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "scripts/adhoc"


def test_ambiguous_queue_receipt_is_rejected_before_publication(tmp_path):
    receipt = tmp_path / "receipt.json"
    receipt.write_text('{"sidecar_sha256":{"case":"old","case":"new"}}')
    output = tmp_path / "queue.jsonl"
    command = [sys.executable, str(TOOLS / "queue_remaining_bacdive_citations_20261208.py"),
               "--repo-root", str(ROOT), "--readback", str(receipt), "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode != 0 and not output.exists()
    assert "Duplicate JSON key in citation artifact: case" in result.stderr


def test_worker_forwards_only_unambiguous_report_bytes():
    command = [sys.executable, str(TOOLS / "bacdive_citation_json_20261208.py")]
    report = '{"checks":[{"result":"match"}]}'
    good = subprocess.run(command, input=report, capture_output=True, text=True, check=True)
    assert json.loads(good.stdout) == json.loads(report)
    bad = subprocess.run(command, input=report.replace('"result":', '"result":"discrepancy","result":'),
                         capture_output=True, text=True)
    assert bad.returncode != 0 and not bad.stdout
    assert "Duplicate JSON key in citation artifact: result" in bad.stderr
