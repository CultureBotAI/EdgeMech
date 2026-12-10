"""Exercise literal accession equality, separate source denominators and incomplete tables."""

import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest


def test_exact_source_pairs_and_unaligned_rows(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    compare = importlib.import_module("compare_panel_prediction_sources_20261210").compare
    panel = {
        "rows": [
            {"paper_accession": "A", "assembly": "GCA_11.1", "observed": False},
            {"paper_accession": "B", "observed": True},
        ]
    }

    def obs(method, record, value):
        return {
            "database_record": method,
            "record_name": record,
            "value": value,
            "trait": "X",
            "name": "Y",
        }

    source = {
        "recordsTotal": 20,
        "recordsFiltered": 3,
        "data": [
            obs("method-a", "GCA_11.1", "true"),
            obs("method-a", "GCA_11.2", "false"),
            obs("method-b", "GCA_11.1", "false"),
        ],
    }
    params = dict(sign_field="observed", taxon="Y", trait="X")
    result = compare(panel, source, **params)
    assert result["paper_accessions_without_assembly"] == ["B"]
    assert result["sources"]["method-a"]["paper_negative_source_positive"] == 1
    assert result["sources"]["method-a"]["source_accessions_without_aligned_paper"] == ["GCA_11.2"]
    assert result["sources"]["method-b"]["both_negative"] == 1
    for invalid in (2, True):
        with pytest.raises(ValueError, match="incomplete"):
            compare(panel, {**source, "recordsFiltered": invalid}, **params)
    with pytest.raises(ValueError, match="Repeated accession"):
        compare(panel, {**source, "data": [source["data"][0]] * 3}, **params)


def test_empty_pilot_selector_cannot_publish_a_batch(tmp_path):
    reader = (
        Path(__file__).resolve().parents[1]
        / "scripts/adhoc/compare_panel_prediction_sources_20261210.py"
    )
    command = [sys.executable, str(reader)]
    public_model_inputs = {
        "panel": {"rows": [{"paper_accession": "A", "assembly": "GCA_10.1", "observed": True}]},
        "source": {
            "recordsTotal": 1,
            "recordsFiltered": 1,
            "data": [
                {
                    "trait": "T",
                    "name": "N",
                    "database_record": "S",
                    "record_name": "GCA_10.1",
                    "value": "true",
                }
            ],
        },
    }
    for name, value in public_model_inputs.items():
        data = json.dumps(value).encode()
        path = tmp_path / f"{name}.json"
        path.write_bytes(data)
        command.extend(
            [f"--{name}", str(path), f"--{name}-sha256", hashlib.sha256(data).hexdigest()]
        )
    out = tmp_path / "output.json"
    result = subprocess.run(
        [
            *command,
            "--sign-field",
            "observed",
            "--taxon",
            "N",
            "--trait",
            "T",
            "--one-assembly",
            "",
            "--out",
            str(out),
        ],
        capture_output=True,
    )
    assert result.returncode != 0
    assert b"Pilot missing from aligned panel" in result.stderr
    assert not out.exists()
