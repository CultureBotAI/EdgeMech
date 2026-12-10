"""Controls for archived identifier roles and the verified 19:04 body overlap, 2026-12-10."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import intersect_med_pmcid_holdings_20261210 as audit  # noqa: E402


def pair(pmid, pmcid, oa="N", pdf="N"):
    return {
        "doi": "10.1234/example",
        "pmid": pmid,
        "pmcid": pmcid,
        "full_text_urls": [],
        "full_text_ids": [pmcid] if pmcid else [],
        "inEPMC": "Y" if pmcid else "N",
        "inPMC": "Y",
        "hasPDF": pdf,
        "isOpenAccess": oa,
        "query_sha256": "a" * 64,
    }


def test_location_requires_exact_literal_not_a_doi_or_a_query():
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC23/fullTextXML"
    assert audit.registered_locator(url, ["PMC23"]) == ("literal_address_of_enrolled_pmcid", url)
    assert audit.registered_locator(url, ["PMC2"]) == ("unmatched_repository_id", None)
    for alternate in (
        url + "?key=private",
        url + "#private",
        url.replace("www.", "x@www."),
        "https://doi.org/10.1234/example",
        url.replace("https:", "file:"),
    ):
        assert audit.registered_locator(alternate, ["PMC23"])[1] is None


def test_two_pmids_count_one_key_and_same_pair_is_required(tmp_path):
    a = pair("1", "PMC23", oa="Y")
    b = pair("2", None, pdf="Y")
    med = {
        "pairs": [a, b],
        "summary": {"distinct_dois": 1},
        "holdings_sha256": "old",
        "verified_holdings_by_doi": {},
    }
    output = audit.comparison(med, {"resources": {}}, tmp_path, None)
    count = output["summary"]["with_pmcid"]
    assert (count["distinct_doi_keys"], count["exact_pairs"], output["distinct_pmcids"]) == (
        1,
        2,
        1,
    )
    assert count["oa"] == count["pdf_flag"] == 1 and count["oa_and_pdf_same_pair"] == 0
    assert count["body_1904_either"] == count["explicit_lite_url"] == 0
    assert output["records"][0]["derived_pmc_landing_urls"] == [
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC23/"
    ]


def test_earlier_body_does_not_supply_current_body(tmp_path):
    p = pair("1", None)
    rec, flags = audit.index_group(
        p["doi"], [p], {"m5": [{"kind": "fulltext"}]}, {"m5": [{"kind": "supplement"}]}, tmp_path
    )
    assert flags["lost_body_since_1604"] and not flags["body_1904_either"]
    assert rec["snapshot_m5_bodies"] == [] and rec["derived_pmc_landing_urls"] == []


def test_m1_checked_body_has_to_match_canonical_source(tmp_path):
    doi = "10.1234/example"
    good = b"synthetic publication"
    oh = hashlib.sha256(good).hexdigest()
    canonical = json.dumps(
        {
            "kind": "pdf",
            "identifiers": ["doi:" + doi],
            "object_sha256": oh,
            "size_bytes": len(good),
            "source_url": "https://doi.org/" + doi,
        }
    ).encode()
    rh = hashlib.sha256(canonical).hexdigest()
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / (rh + ".json")).write_bytes(canonical)
    obj = tmp_path / "objects" / "sha256" / oh[:2] / oh
    obj.parent.mkdir(parents=True)
    obj.write_bytes(good)
    entry = {"kind": "pdf", "record_sha256": rh, "object_sha256": oh, "size_bytes": len(good)}
    (local,) = audit.local_records(tmp_path, doi, [], [entry])
    assert local["registered_address_role"] == "other_source"
    obj.write_bytes(b"changed")
    with pytest.raises(ValueError):
        audit.local_records(tmp_path, doi, [], [entry])
