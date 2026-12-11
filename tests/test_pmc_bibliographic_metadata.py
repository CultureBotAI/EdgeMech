"""Test the boundaries of PMC bibliographic metadata projections."""

import gzip
import hashlib
from pathlib import Path

import pytest


def test_front_matter_reads_owned_identifiers(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    from read_pmc_bibliographic_front_matter_20261211 import ENDPOINT, extract

    header = "<header><identifier>oai:pubmedcentral.nih.gov:100</identifier></header>"
    front = """<front><journal-meta/><article-meta>
      <article-id pub-id-type="pmid">200</article-id><article-id pub-id-type="pmcid">PMC100</article-id>
      <title-group><article-title>A <italic>mixed</italic> title</article-title></title-group>
      <abstract><p><article-id pub-id-type="doi">10.1234/other</article-id></p></abstract>
      </article-meta></front>"""
    xml = f"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <request verb="GetRecord" identifier="oai:pubmedcentral.nih.gov:100" metadataPrefix="pmc_fm">{ENDPOINT}</request>
      <GetRecord><record>{header}<metadata><article xmlns="https://jats.nlm.nih.gov/ns/archiving/1.4/">
      {front}</article></metadata></record></GetRecord></OAI-PMH>"""
    raw = xml.encode()
    result = extract(raw, hashlib.sha256(raw).hexdigest(), "200", "PMC100")
    assert result["article_ids"] == {"pmid": ["200"], "pmcid": ["PMC100"]}
    assert result["article_title"] == "A mixed title"
    for changed in (xml.replace(">200<", ">201<"), xml.replace(header, header + header),
                    xml.replace("https://jats.nlm.nih.gov/ns/archiving/1.4/", "urn:foreign-format"),
                    xml.replace('metadataPrefix="pmc_fm"', 'metadataPrefix="pmc"'),
                    xml.replace("</article>", "<body/></article>")):
        data = changed.encode()
        with pytest.raises(ValueError):
            extract(data, hashlib.sha256(data).hexdigest(), "200", "PMC100")


def test_plan_requires_verified_doi_column(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    from plan_pmc_front_matter_comparison_20261211 import native_positions

    header = "record_pointer\titem_pointer\tnative_role\tpmid\tv8_confirmed_doi\n"
    row = "/7\t/7/External links/literature\tbibliography\t42\t"
    for doi in ("", "10.1234/paper"):
        raw = gzip.compress((header + row + doi + "\n").encode())
        assert list(native_positions(raw, "v8_confirmed_doi")["42"].values()) == [doi]
        with pytest.raises(ValueError, match="column"):
            native_positions(raw, "pmid")
    with pytest.raises(ValueError, match="Invalid confirmed DOI"):
        native_positions(gzip.compress((header + row + "42\n").encode()), "v8_confirmed_doi")
