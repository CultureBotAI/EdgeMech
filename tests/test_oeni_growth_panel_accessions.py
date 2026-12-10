"""Verify assembly-response authentication and publication for EdgeMech #686 and #687."""

import hashlib
import io
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import crosswalk_oeni_growth_panel_20261210 as panel  # noqa: E402


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    entries = {
        (
            "Traitar:proGenomes3",
            f"GCA_{index:09d}.1",
            f"https://example.com/?sample=S{index}",
            1247,
        ): True
        for index in range(119)
    }
    monkeypatch.setattr(panel, "read_table", lambda *_: entries)
    monkeypatch.setattr(panel, "paper_accessions", lambda _: ["ABCD00000000"])
    response, result = tmp_path / "source.json", tmp_path / "result.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "crosswalk",
            "--paper",
            "paper",
            "--lactose",
            "lactose",
            "--rhamnose",
            "rhamnose",
            "--first",
            "1",
            "--response",
            str(response),
            "--output",
            str(result),
        ],
    )
    return response, result


def test_replay_rejects_a_changed_response(inputs):
    response, result = inputs
    response.write_text('{"reports": []}')
    with pytest.raises(ValueError, match="Unexpected source digest"):
        panel.main()
    assert not result.exists()


def test_invalid_live_payload_leaves_no_canonical_files(inputs, monkeypatch):
    response, result = inputs
    raw = json.dumps({"reports": [], "total_count": 0}).encode()
    monkeypatch.setitem(panel.NCBI_REPORTS, 1, hashlib.sha256(raw).hexdigest())
    monkeypatch.setattr(panel, "urlopen", lambda *_args, **_kwargs: io.BytesIO(raw))
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--fetch"])
    with pytest.raises(ValueError, match="received 0"):
        panel.main()
    assert not response.exists()
    assert not result.exists()


def test_failed_result_publish_reuses_complete_response_on_retry(inputs, monkeypatch):
    response, result = inputs
    record = {
        "accession": "GCA_000000000.1",
        "assembly_info": {"biosample": {"accession": "S0"}},
        "organism": {"organism_name": panel.SPECIES},
    }
    raw = json.dumps({"reports": [record], "total_count": 1}).encode()
    monkeypatch.setitem(panel.NCBI_REPORTS, 1, hashlib.sha256(raw).hexdigest())
    monkeypatch.setattr(panel, "urlopen", lambda *_args, **_kwargs: io.BytesIO(raw))
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--fetch"])
    link = os.link

    def fail_result(src, dst):
        if dst == result:
            raise OSError("simulated publication failure")
        return link(src, dst)

    monkeypatch.setattr(os, "link", fail_result)
    with pytest.raises(OSError, match="publication failure"):
        panel.main()
    assert response.read_bytes() == raw
    assert list(response.parent.iterdir()) == [response]
    monkeypatch.setattr(os, "link", link)
    monkeypatch.setattr(
        panel, "urlopen", lambda *_args, **_kwargs: pytest.fail("unexpected second fetch")
    )
    panel.main()
    assert json.loads(result.read_bytes())["ncbi_assemblies_checked"] == 1
