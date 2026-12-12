"""Check deterministic archival selection, the stored control and fresh/prior ownership."""

import json
import sys
from argparse import Namespace
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import archive_pmc_front_sources_20261212 as packaging  # noqa: E402


def returned(pmid, pmcid):
    ident = "oai:pubmedcentral.nih.gov:" + pmcid[3:]
    return f"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <request verb="GetRecord" identifier="{ident}" metadataPrefix="pmc_fm">{packaging.ENDPOINT}</request>
      <GetRecord><record><header><identifier>{ident}</identifier></header><metadata>
      <article xmlns="https://jats.nlm.nih.gov/ns/archiving/1.4/"><front><journal-meta/><article-meta>
      <article-id pub-id-type="pmid">{pmid}</article-id><article-id pub-id-type="pmcid">{pmcid}</article-id>
      <article-id pub-id-type="doi">10.1000/test</article-id>
      <title-group><article-title>Test</article-title></title-group></article-meta></front>
      </article></metadata></record></GetRecord></OAI-PMH>""".encode()


def test_control_is_reopened_before_full_and_native_pointers_stay_private(tmp_path):
    out = tmp_path / "archive"
    out.mkdir()
    stamp = "2026-02-03T01:00:00Z"
    rows = {}
    for pmid, pmcid, origin in (("3", "PMC103", "prior source receipt"), ("4", "PMC104", "PMC front matter")):
        raw = returned(pmid, pmcid)
        projection = packaging.extract(raw, packaging.digest(raw), pmid, pmcid)
        if origin == "PMC front matter":
            directory = tmp_path / pmid
            directory.mkdir()
            (directory / "front.xml").write_bytes(raw)
            url = packaging.ENDPOINT + "?" + urlencode({"verb": "GetRecord",
                "identifier": projection["oai_identifier"], "metadataPrefix": "pmc_fm"})
            packaging.deposit(directory / "receipt.json", {"url": url, "bytes": len(raw),
                "sha256": packaging.digest(raw), "observed_utc": stamp})
            projection = packaging.source(tmp_path, pmid, pmcid, offline=True)
        else:
            (tmp_path / "older.xml").write_bytes(raw)
            packaging.deposit(tmp_path / "older.json", projection)
            packaging.deposit(tmp_path / "provenance.json", {"provider": "NCBI PubMed Central",
                "retrieved_at": stamp, "request": {"method": "GET", "parameters": {"id": pmcid, "format": "pmc_fm"}}})
        rows[pmid] = packaging.row(pmid, {"pmcid": pmcid, "native_items": ["/private"]}, projection, origin)
    def sha(name):
        return packaging.digest((tmp_path / name).read_bytes())
    plan = "a" * 64
    packaging.deposit(tmp_path / "pilot.json", {"plan_sha256": plan, "pilot": rows["4"],
        "previous_projection_sha256": sha("older.json"), "retained": rows["3"]})
    packaging.deposit(tmp_path / "full.json", {"works": 2, "results": rows, "plan_sha256": plan,
                                               "pilot_sha256": sha("pilot.json")})
    args = Namespace(phase="pilot", series=tmp_path, out=out, pilot_sha256=sha("pilot.json"),
        full_sha256=sha("full.json"), retained_xml=tmp_path / "older.xml", retained_projection=tmp_path / "older.json",
        retained_provenance=tmp_path / "provenance.json", retained_provenance_sha256=sha("provenance.json"))
    packaging.run(args)
    pilot = (out / "pilot.zip").read_bytes()
    (out / "pilot.zip").write_bytes(b"wrong")
    args.phase = "full"
    with pytest.raises(ValueError, match="differs from replay"):
        packaging.run(args)
    assert not (out / "pmc-front-matter-records.zip").exists()
    (out / "pilot.zip").write_bytes(pilot)
    packaging.run(args)
    packaging.run(args)
    with ZipFile(out / "pmc-front-matter-records.zip") as bundle:
        assert bundle.namelist() == ["manifest.json", "responses/3.xml", "responses/4.xml"]
        assert b"/private" not in bundle.read("manifest.json")
        metadata = json.loads(bundle.read("manifest.json"))
        assert [r["direct_article_doi_literals"] for r in metadata["records"]] == [["10.1000/test"]] * 2
        for r in metadata["records"]:
            assert bundle.read(r["member"]) == returned(r["pmid"], r["pmcid"])
