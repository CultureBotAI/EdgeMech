"""Check bounded front-matter replay, including the prior observation and pilot, 2026-12-12."""

import json
from argparse import Namespace
from pathlib import Path

import pytest


def test_series_keeps_source_roles_and_requires_its_live_pilot(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    import compare_pmc_front_identifiers_20261212 as reader

    def projection(pmid, doi=None):
        ids = {"pmid": [pmid], "pmcid": ["PMC" + pmid]}
        if doi:
            ids["doi"] = [doi]
        return {"article_ids": ids, "response_sha256": reader.digest(pmid.encode())}

    calls = []

    def get(directory, pmid, pmcid):
        calls.append(pmid)
        (directory / pmid).mkdir(exist_ok=True)
        (directory / pmid / "receipt.json").touch()
        return projection(pmid, "10.1234/paper" if pmid == "3" else None)

    targets = {k: {"needs_front_matter": k != "4", "pmcid": "PMC" + k,
                   "existing_attributed_doi": "10.1234/already" if k == "4" else None,
                   "native_items": ["/" + k]} for k in ["1", "2", "3", "4"]}
    plan = {"by_pmid": targets, "unresolved_pmids": 3, "unresolved_native_items": 3}
    for name, value in [("plan", plan), ("previous", projection("2"))]:
        (tmp_path / name).write_bytes(reader.json_bytes(value))
    args = Namespace(plan=tmp_path / "plan", plan_sha256=reader.digest(reader.json_bytes(plan)),
                     previous=tmp_path / "previous", previous_sha256=reader.digest(reader.json_bytes(projection("2"))),
                     out=tmp_path, phase="full")
    monkeypatch.setattr(reader, "source", get)
    with pytest.raises(ValueError, match="real pilot"):
        reader.run(args)
    assert not calls
    args.phase = "pilot"
    reader.run(args)
    assert calls == ["1"]
    args.phase = "full"
    reader.run(args)
    full = json.loads((tmp_path / "full.json").read_bytes())
    assert calls == ["1", "1", "3"]
    assert full["works"] == full["native_items"] == 3
    assert full["works_with_deposited_doi"] == full["native_items_with_deposited_doi"] == 1
    assert full["results"]["2"]["origin"] == "prior source receipt"
    assert full["results"]["3"]["article_id_dois"] == ["10.1234/paper"]
    (tmp_path / "pilot.json").write_text("{}")
    with pytest.raises(ValueError, match="pilot differs"):
        reader.run(args)
