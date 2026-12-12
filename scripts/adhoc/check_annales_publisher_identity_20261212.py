"""Reconcile retained Annales journal and publisher citation fields for EdgeMech #321, 2026-12-12.

Read frozen PubMed, Crossref, NLM and native citation sources and the separately
recorded publisher displays. Emit one private bibliographic decision per PMID.
"""

import argparse
import gzip
import io
import json
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile

from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = "6508078"
NATIVE = ("bacdive-pmid-only-items-20261211/full.json.gz", "6bdb20085dac1d41e56597451589bdbd24e27739f8eb94f0545da36157286be6")
SUMMARY = ("bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip",
           "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24",
           "responses/976abc062a5029399f1619043c3c4bbeb7426af056125a77e11da83b04dc7311.json",
           "ea03877be5dec35b00519ea5db17491c6d499f28d731010a07e431cd8ad3601e")
REGISTRY = ("openalex-87-doi-registry-20261211/crossref-registration-responses.zip",
            "069448e5aba08b516f03aa4a3d82200c4d57ff8216ff11461df1953a6f7c20a2",
            "responses/95761dc9e41fbea03bab26f8986ecf57c013d0f0697ec0afc04eb7dd2d08010c.json",
            "95761dc9e41fbea03bab26f8986ecf57c013d0f0697ec0afc04eb7dd2d08010c")
AUTHORITY = "annales-microbiologie-serial-comparison-20261211/authority"
SERIAL = "54f96abf321b486624edf29b2c7871c47536a17ca22fc2c7ac80b197763049c2"
SERIAL_ARCHIVE = "694753d57831b61372ca13891823de26defc9cd389977692f7144cafbf564037"
HEADER_SHA = "f0058082afe3f49877f854d9fa8ef3ce3fb206bfee90fa94456478d2c65e7c63"
HERO_SHA = "42fe9b790c3c18e75ce9784ce8112ef9654021de7ba9f0707dae0d79fccd4615"
PROFILE = "2e5d193982d197276756ddab26402936684b5d800257eb1cd52871668c62aba1"
# Body, transport receipt, finished-at file.
DEPOSITS = {
    "6508070": ("dfc4ebaf4791352e704e91c91b8fcc2037f425c3bfc7464ff9c0ab95da446479",
                "8e3ae70eefdc3445f50d4a1c1e375ffeaaccf5972de10bd4e001adc10ad65f2e",
                "591d25a4df5cdcd62e3eb7965a91a2060e965ed02c5622f55e429ff2e5b85408"),
    "6651128": ("14d7a6689f2b09c279f66894e1ce59d1ea8e874ff0b54ca33490f188c0c37489",
                "899dcfd83d2f51e015d0b399adf05064b63af5573c09b9b75b495768a45bb7f7",
                "bd6262b18ff2f1ca3bf96ff95a227e58c7538384a1fce9c4ff56e4104239398c"),
}
CASES = {
    "6508078": ("10.1016/s0769-2609(84)80028-9", "S0769260984800289", 11, "/1030/External links/literature/0"),
    "6508070": ("10.1016/s0769-2609(84)80039-3", "S0769260984800393", 7, "/721/External links/literature/1"),
    "6651128": ("10.1016/s0769-2609(83)80047-7", "S0769260983800477", 1, "/672/External links/literature/0"),
}
MONTHS = {"Jul-Aug": (7, "July–August"), "Sep-Oct": (9, "September–October")}


def member(root, pin):
    path, archived, name, sha = pin
    with ZipFile(io.BytesIO(checked_file(root / path, archived))) as z:
        data = z.read(name)
    require(digest(data) == sha, "Source member differs")
    return json.loads(data)


def serial_records(root):
    base = root / AUTHORITY
    records = json.loads(checked_file(base / "serial-authority.json", SERIAL))["records"]
    with ZipFile(io.BytesIO(checked_file(base / "annales-serial-authority.zip", SERIAL_ARCHIVE))) as z:
        for record in records:
            require(digest(z.read(record["source_member"])) == record["source_sha256"], "NLM source differs")
    earlier, successor, later = records
    require([r["nlm_unique_id"] for r in records] == ["0354704", "8503044", "8701984"]
            and earlier["end_year"] == "1984" and successor["first_year"] == "1985"
            and earlier["related"][0]["nlm"] == successor["nlm_unique_id"]
            and any(i["value"] == "0300-5410" and i["ValidYN"] == "Y" for i in earlier["own_issns"])
            and any(i["value"] == "0769-2609" and i["ValidYN"] == "Y" for i in later["own_issns"])
            and all(r["electronic_locators"] == ["http://www.sciencedirect.com/science/journal/07692609"]
                    for r in records), "Serial chronology or common collection differs")


def publisher_pilot(source, native, cr, pii, date, issue):
    header = json.loads(checked_file(source / "publisher-header.json", HEADER_SHA))
    f = header["fields"]
    names = [a["name"].rsplit(" ", 1) for a in native["authors"]]
    displayed = ", ".join(f"{i}. {s} ^{{{n}}}" for n, (s, i) in enumerate(names, 1))
    require(header["url"] == "https://www.sciencedirect.com/science/article/pii/" + pii
            and f["doi"].casefold() == cr["DOI"] and f["article_title"] == cr["title"][0]
            and f["author_line"] == displayed and f["container"] == cr["container-title"][0]
            and f["date"] == date and f["issue"] == issue and f["pages"] == cr["page"],
            "Publisher header and native citation coordinates differ")
    hero = json.loads(checked_file(source / "hero-metadata.json", HERO_SHA))
    independent = dict(field.split("  | ", 1) for field in hero["fields"])
    require(independent["Pmid"] == native["uid"] and independent["Doi"] == cr["DOI"]
            and independent["Volume"] == native["volume"] and independent["Issue"] == native["issue"]
            and independent["Page Numbers"] == cr["page"] and independent["Year"] == native["pubdate"][:4]
            and independent["Authors"] == "; ".join(f"{s}, {i}" for s, i in names),
            "Independent bibliographic record differs")
    return {"publisher_evidence_sha256": HEADER_SHA, "publisher_url": header["url"],
            "publisher_access": header["access"], "publisher_observed_utc": header["observed_utc"],
            "publisher_doi_as_displayed": f["doi"], "additional_authority": hero["url"],
            "additional_authority_sha256": HERO_SHA}


def publisher_companion(root, native, cr, pii):
    base = root / "annales-publisher-article-links-20261212"
    uid = native["uid"]
    body_sha, transport_sha, time_sha = DEPOSITS[uid]
    path = base / "registry" / uid
    raw = checked_file(path.with_suffix(".json"), body_sha)
    response = json.loads(raw)
    record = response["message"]
    http, media, url, size = checked_file(path.with_suffix(".transport"), transport_sha).decode().strip().split("\t")
    acquired = checked_file(path.with_suffix(".end"), time_sha).decode().strip()
    names = [a["family"] + " " + a["given"].replace(".", "") for a in record["author"]]
    assertions = {a["name"]: a["value"] for a in record["assertion"]}
    spelling = assertions["articlelink"].removeprefix("https://doi.org/")
    require(response["status"] == "ok" and response["message-type"] == "work"
            and (http, media, int(size)) == ("200", "application/json", len(raw))
            and url == "https://api.crossref.org/works/" + quote(spelling, safe="")
            and all(record[key] == cr[key] for key in ("DOI", "type", "ISSN", "title", "issue", "volume", "page",
                                                       "container-title", "issued"))
            and assertions["publisher"] == "Elsevier" and assertions["articletitle"] == cr["title"][0]
            and spelling.casefold() == cr["DOI"] and record["special_numbering"] == "SB"
            and record["alternative-id"] == [pii] and names == [a["name"] for a in native["authors"]]
            and record["resource"]["primary"]["URL"] == "https://linkinghub.elsevier.com/retrieve/pii/" + pii,
            "Publisher registration, author list or issue identity differs")
    profile = json.loads(checked_file(base / "publisher-display.json", PROFILE))
    display, = [entry for entry in profile["records"] if entry["pmid"] == uid]
    year, month = cr["issued"]["date-parts"][0]
    require(display["title"] == cr["title"][0] and display["volume"] == cr["volume"]
            and display["issue"] == cr["issue"] and display["supplement"] == "B"
            and (display["publication_year"], display["first_month"], display["last_month"]) == (year, month, month+1)
            and display["doi_in_display"] is None and display["pii_in_display"] is None,
            "The publisher profile does not corroborate this registered issue")
    return {"publisher_evidence_sha256": PROFILE, "publisher_url": profile["source"],
            "publisher_access": profile["display_scope"], "publisher_observed_date_utc": profile["observed_utc_date"],
            "full_registration_sha256": body_sha, "registration_url": url, "registration_finished_utc": acquired,
            "registration_transport_sha256": transport_sha, "registration_primary_resource": record["resource"]["primary"]["URL"],
            "publisher_deposited_articlelink": assertions["articlelink"], "deposited_special_numbering": "SB"}


def compare(root, source, uid):
    doi, pii, index, pointer = CASES[uid]
    inventory = json.loads(gzip.decompress(checked_file(root / NATIVE[0], NATIVE[1])))["rows"]
    native_hits = [(i, row) for i, row in enumerate(inventory) if uid in row["pmids"]]
    (position, owner), = native_hits
    require(owner["source_role"] == "bibliography" and owner["pmid_fields"] == {"Pubmed-ID": uid}
            and owner["item"] == pointer and owner["pmids"] == [uid] and not owner["doi_tokens_elsewhere_on_this_item"],
            "Native bibliography ownership differs")
    native = member(root, SUMMARY)["result"][uid]
    records = member(root, REGISTRY)["message"]["items"]
    cr = records[index]
    year, months = native["pubdate"].split()
    month, printed_months = MONTHS[months]
    start, end = cr["page"].split("-")
    nstart, nend = native["pages"].split("-")
    require(native["uid"] == uid and [(r["idtype"], r["value"]) for r in native["articleids"]] == [("pubmed", uid)]
            and native["nlmuniqueid"] == "0354704" and native["issn"] == "0300-5410"
            and cr["ISSN"] == ["0769-2609"] and cr["type"] == "journal-article" and cr["DOI"] == doi
            and sum(r["DOI"].casefold() == doi for r in records) == 1
            and cr["title"] == [native["vernaculartitle"].removesuffix(".")]
            and native["volume"] == cr["volume"] + "B" and native["issue"] == cr["issue"]
            and cr["issued"]["date-parts"] == [[int(year), month]]
            and nstart == start and end == (start[:len(start) - len(nend)] + nend if len(nend) < len(start) else nend),
            "Source title, pagination, date, volume or issue differs")
    serial_records(root)
    display_date = f"{printed_months} {year}"
    issue = f"Volume {cr['volume']}, Issue {cr['issue']}, Supplement B"
    decision = (publisher_pilot(source, native, cr, pii, display_date, issue) if uid == PILOT else
                publisher_companion(root, native, cr, pii))
    return {"schema": "annales-work-identity/v1", "pmid": uid, "doi": doi, "registered_doi": cr["DOI"],
            "native_pointer": pointer, "record_pointer": pointer.split("/External links/")[0],
            "native_inventory_index": position, "native_inventory_sha256": NATIVE[1],
            "pubmed_sha256": SUMMARY[3], "pubmed_member": SUMMARY[2], "pubmed_pointer": "/result/" + uid,
            "crossref_sha256": REGISTRY[3], "crossref_member": REGISTRY[2],
            "crossref_pointer": f"/message/items/{index}", "publisher_pii": pii,
            "source_role": "externally_attributed_journal_article_doi", "authors": [a["name"] for a in native["authors"]],
            "date": display_date, "publisher_issue": issue, "pages": cr["page"], "serial_authority_sha256": SERIAL,
            "serial_archive_sha256": SERIAL_ARCHIVE, "historical_journal": native["fulljournalname"],
            "historical_print_issn": native["issn"], "registered_collection": cr["container-title"][0],
            "registered_issn": cr["ISSN"][0], **decision}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--pmid", required=True, choices=CASES)
    args = p.parse_args()
    receipt = compare(args.root, args.source, args.pmid)
    publish(args.source / f"decision-{args.pmid}.json",
            (json.dumps(receipt, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode(), allow_identical=True)
