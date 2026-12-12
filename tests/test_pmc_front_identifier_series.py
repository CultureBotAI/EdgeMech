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

    def get(directory, pmid, pmcid, *, offline):
        calls.append(pmid)
        if offline and not (directory / pmid).exists():
            raise ValueError("Missing offline source")
        (directory / pmid).mkdir(exist_ok=True)
        (directory / pmid / "receipt.json").touch()
        return dict(projection(pmid, "10.1234/paper" if pmid == "3" else None),
                    observed_utc="2026-01-01T00:00:00+00:00", receipt_sha256="a" * 64)

    targets = {k: {"needs_front_matter": k != "4", "pmcid": "PMC" + k,
                   "existing_attributed_doi": "10.1234/already" if k == "4" else None,
                   "native_items": ["/" + k]} for k in ["1", "2", "3", "4"]}
    plan = {"by_pmid": targets, "unresolved_pmids": 3, "unresolved_native_items": 3}
    for name, value in [("plan", plan), ("previous", projection("2"))]:
        (tmp_path / name).write_bytes(reader.json_bytes(value))
    args = Namespace(plan=tmp_path / "plan", plan_sha256=reader.digest(reader.json_bytes(plan)),
                     previous=tmp_path / "previous", previous_sha256=reader.digest(reader.json_bytes(projection("2"))),
                     out=tmp_path, phase="full", offline=False)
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
    assert full["works_with_unique_deposited_doi"] == full["native_items_with_unique_deposited_doi"] == 1
    assert full["results"]["2"]["origin"] == "prior source receipt"
    assert full["results"]["3"]["article_id_dois"] == ["10.1234/paper"]
    (tmp_path / "3" / "receipt.json").unlink()
    (tmp_path / "3").rmdir()
    with pytest.raises(ValueError, match="offline"):
        reader.run(args)
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(b" " + pilot.read_bytes())
    with pytest.raises(ValueError, match="pilot differs"):
        reader.run(args)


@pytest.mark.parametrize(("literals", "expected"), [
    ([], None), (["10.1234/ONE", "10.1234/one"], "10.1234/one"),
    (["10.1234/one", "10.1234/two"], None), (["bad", "10.1234/one"], None),
])
def test_unique_deposited_doi_preserves_raw_literals(literals, expected, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    from compare_pmc_front_identifiers_20261212 import row

    projection = {"article_ids": {"pmid": ["9"], "pmcid": ["PMC8"], "doi": literals}, "response_sha256": "a" * 64}
    result = row("9", {"pmcid": "PMC8", "native_items": ["/item"]}, projection, "prior source receipt")
    assert result["article_id_dois"] == literals
    assert result["unique_deposited_doi"] == expected


def test_source_clock_and_receipt_are_bound(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    import compare_pmc_front_identifiers_20261212 as reader

    monkeypatch.setattr(reader, "extract", lambda raw, sha, pmid, pmcid: {"response_sha256": sha})
    directory = tmp_path / "9"
    directory.mkdir()
    (directory / "front.xml").write_bytes(b"source")
    url = reader.ENDPOINT + "?verb=GetRecord&identifier=oai%3Apubmedcentral.nih.gov%3A8&metadataPrefix=pmc_fm"
    receipt = {"url": url, "bytes": 6, "sha256": reader.digest(b"source"), "observed_utc": "2026-01-01T00:00:00Z"}
    path = directory / "receipt.json"
    path.write_bytes(reader.json_bytes(receipt))
    assert reader.source(tmp_path, "9", "PMC8", offline=True)["receipt_sha256"] == reader.digest(path.read_bytes())
    for changed in [dict(receipt, bytes=6.0), dict(receipt, observed_utc="2026-01-01T00:00:00")]:
        path.write_bytes(reader.json_bytes(changed))
        with pytest.raises(ValueError):
            reader.source(tmp_path, "9", "PMC8", offline=True)
