"""Verify three publisher bibliographies against frozen BacDive and PubMed, 2026-12-12.

Inputs: a pinned v12 release, publisher citation tags and issue pages, the NCBI
XML archive, and the frozen BacDive array. Outputs: a reversible v13 roster,
position table and bibliographic evidence for the EdgeMech citation audit.
"""

import argparse
import gzip
import io
import json
import re
import tempfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from append_cnki_journal_attributions_20261211 import restore
from append_corroborated_openalex_dois_20261211 import rows_of
from append_publisher_bibliography_v12_20261212 import (
    WORK,
    IssueCards,
    PublisherArticle,
    new_work,
    title_words,
)
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from apply_publisher_doi_correction_v11_20261212 import indexed
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_citation_sidecars_20261208 import iter_records
from verify_bacdive_med_completeness_20261210 import digest, require

WORK13 = tuple(col.replace("v12_", "v13_", 1) for col in WORK)
ITEM13 = ("v13_effective_doi", "v13_assignment_role", "v13_publisher_source_sha256")
EXPECTED_POSITIONS = {
    "26762029": {"/23448/External links/literature/2", "/23462/External links/literature/4",
                 "/91288/External links/literature/1"},
    "26710613": {"/5079/External links/literature/82"},
    "26915224": {"/2797/External links/literature/12"},
}


def json_bytes(data):
    return (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def native_title_words(title):
    """The archive also spells the Greek letter delta as the word Delta."""
    return title_words(title.replace("Δ", "Delta").replace("δ", "delta"))


def verify_titles_and_year(tags, title, year):
    english = tags.titles_by_language.get("en", [])
    require(english and all(title_words(t) == title_words(title) for t in english),
            "English publisher and PubMed titles differ")
    dates = tags.metadata.get("citation_date", [])
    require(dates and all(re.fullmatch(rf"{year}(?:[-/]\d{{1,2}}){{0,2}}", d) for d in dates),
            "Publisher article and PubMed years differ")


def verify_cohort(specs):
    require([spec["pmid"] for spec in specs] == list(EXPECTED_POSITIONS),
            "Expected the fixed three-PMID cohort in pilot order")


def verify_publication(root, spec, record):
    """Require correspondence to the exact indexed article and its own issue card."""
    pmid, doi, article_id = (spec[k] for k in ("pmid", "doi", "article_id"))
    require(re.fullmatch(r"[0-9]+", pmid) and re.fullmatch(r"10\.\d{4,9}/\S+", doi)
            and doi == doi.casefold(), "Invalid configured identifiers")
    medline = record.find("MedlineCitation")
    article = medline.find("Article")
    require(medline.findtext("PMID") == pmid and
            record.findtext("PubmedData/ArticleIdList/ArticleId[@IdType='pubmed']") == pmid,
            "PubMed identifiers differ")
    typed = record.findall("PubmedData/ArticleIdList/ArticleId[@IdType='doi']")
    typed += article.findall("ELocationID[@EIdType='doi']")
    require(all(el.text and el.text.casefold() == doi for el in typed), "Conflicting indexed DOI")
    tags = PublisherArticle(checked(root, spec["tags"]))
    authors = [f"{a.findtext('ForeName')} {a.findtext('LastName')}"
               for a in article.findall("AuthorList/Author")]
    tags.verify_authors(authors)
    title = "".join(article.find("ArticleTitle").itertext())
    journal = article.find("Journal")
    issue = journal.find("JournalIssue")
    year, volume, number = (issue.findtext(k) for k in ("PubDate/Year", "Volume", "Issue"))
    first, last = (article.findtext(f"Pagination/{k}") for k in ("StartPage", "EndPage"))
    issn = journal.findtext("ISSN")
    require(all((year, volume, number, first, last, issn)), "Incomplete journal coordinates")
    verify_titles_and_year(tags, title, year)
    origin = "https://actamicro.ijournals.cn/actamicrocn/article"
    require(spec["url"] == f"{origin}/abstract/{article_id}"
            and spec["issue_url"] == f"{origin}/issue/{year}_{number}",
            "Publisher URL differs from the verified article or issue")
    keys = {"citation_doi": doi, "citation_id": article_id, "citation_firstpage": first,
            "citation_lastpage": last, "citation_volume": volume, "citation_issue": number,
            "citation_issn": issn}
    require(all(tags.metadata.get(k) == [v] for k, v in keys.items()), "Publisher coordinates differ")
    cards = [card for card in IssueCards(checked(root, spec["issue_page"])).cards
             if card["files"] == [article_id]]
    require(len(cards) == 1, "Expected one card for this publisher article")
    card = cards[0]
    linked = [link.path.lstrip("/").casefold() for link in card["links"]
              if link.hostname in {"dx.doi.org", "doi.org"}]
    position = " ".join("".join(card["position"]).split())
    require(linked == [doi] and f"{year}, {volume}({number}):{first}-{last}." in position,
            "Issue DOI or pagination differs on selected article")
    return dict(pmid=pmid, doi=doi, title=title, authors=authors, issn=issn, year=year, volume=volume,
                issue=number, first_page=first, last_page=last, article_id=article_id,
                publisher_url=spec["url"], issue_url=spec["issue_url"], tags_sha256=spec["tags"][1],
                issue_sha256=spec["issue_page"][1], pubmed_xml_member_sha256=spec["xml_sha256"])


def verify_positions(raw_path, publications, items):
    expected = {p: r for p, r in items.items() if r["pmid"] in publications}
    by_record = {}
    for pointer, row in expected.items():
        parts = pointer.split("/")
        require(len(parts) == 5 and parts[0] == "" and parts[2:4] == ["External links", "literature"]
                and parts[1].isdecimal() and parts[4].isdecimal()
                and row["record_pointer"] == "/" + parts[1] and row["native_role"] == "bibliography"
                and not row["v12_effective_doi"], "Expected an unresolved native bibliography item")
        by_record.setdefault(int(parts[1]), []).append((int(parts[4]), pointer, row))
    verified = []
    for index, record in iter_records(raw_path):
        for offset, pointer, row in by_record.get(index, ()):
            native = record["External links"]["literature"][offset]
            pmid = row["pmid"]
            require(str(native["Pubmed-ID"]) == pmid and not native.get("DOI") and
                    native_title_words(native["title"]) == native_title_words(publications[pmid]["title"])
                    and str(record["General"]["BacDive-ID"]) == row["v11_bacdive_id"],
                    f"BacDive citation at {pointer} differs")
            verified.append(dict(pointer=pointer, pmid=pmid, doi=publications[pmid]["doi"],
                                 record_id=row["v11_bacdive_id"], native_doi=native.get("DOI"),
                                 native_title=native["title"]))
    require({r["pointer"] for r in verified} == set(expected)
            and {r["pmid"] for r in verified} == set(publications), "Incomplete position verification")
    return verified


def project(work_bytes, item_bytes, publications, positions, pilot_pmid=None):
    works = indexed(rows_of(work_bytes), "doi")
    items = indexed(rows_of(item_bytes), "item_pointer")
    by_doi = {pub["doi"]: pub for pub in publications.values()}
    require(len(by_doi) == len(publications) and by_doi.keys().isdisjoint(works)
            and list(works) == sorted(works), "Expected distinct new DOI keys and an ordered v12 roster")
    require(all(row["v12_external_pmid"] not in publications for row in works.values()),
            "Target PMID already belongs to a predecessor work")
    additions = {row["pointer"]: row for row in positions}
    require(len(additions) == len(positions) and additions.keys() <= items.keys(),
            "Duplicate or missing source position")
    totals = Counter(row["doi"] for row in positions)
    require(totals.keys() == by_doi.keys() and
            additions.keys() == {p for p, r in items.items() if r["pmid"] in publications},
            "Incomplete target work or item set")
    work_header = tuple(next(iter(works.values())))
    item_header = tuple(next(iter(items.values())))
    require(set(work_header).isdisjoint(WORK13) and set(item_header).isdisjoint(ITEM13),
            "Successor columns already exist")
    work_rows = []
    pilot_works = []
    for doi in sorted(works.keys() | by_doi.keys()):
        if doi in works:
            old = works[doi]
            extra = [old[k] for k in WORK]
        else:
            old = new_work(work_header, doi)
            for key in work_header:
                if key.endswith(("membership", "source_routes")):
                    old[key] = "outside_v12"
            pub = by_doi[doi]
            extra = ["external_only", pub["pmid"], "0", str(totals[doi]),
                     "publisher_article_identity", digest(json_bytes(pub))]
        work_rows.append([*old.values(), *extra])
        if doi in by_doi and by_doi[doi]["pmid"] == pilot_pmid:
            pilot_works.append(work_rows[-1])
    item_rows = []
    pilot_items = []
    for pointer, old in items.items():
        extra = [old["v12_effective_doi"], old["v12_assignment_role"], old["v12_publisher_source_sha256"]]
        if pointer in additions:
            a = additions[pointer]
            require(old["pmid"] == a["pmid"] and not extra[0] and
                    old["native_role"] == "bibliography" and by_doi[a["doi"]]["pmid"] == old["pmid"],
                    "Conflicting predecessor item")
            extra = [a["doi"], "publisher_attested_bibliography", digest(json_bytes(by_doi[a["doi"]]))]
        item_rows.append([*old.values(), *extra])
        if pointer in additions and old["pmid"] == pilot_pmid:
            pilot_items.append(item_rows[-1])
    wt = as_tsv((*work_header, *WORK13), work_rows)
    it = as_tsv((*item_header, *ITEM13), item_rows)
    require(restore(wt, work_header, works) == work_bytes and restore(it, item_header) == item_bytes,
            "Bytewise predecessor recovery failed")
    assigned = Counter(r[item_header.index("native_role")] for r in item_rows if r[-3])
    summary = dict(doi_keys=len(work_rows), native_pmid_positions=len(item_rows),
                   assigned_by_role=assigned, unassigned=len(item_rows)-assigned.total(),
                   new_bibliography_positions=len(additions), new_doi_keys=len(by_doi),
                   predecessor_work_stream_sha256=digest(work_bytes), predecessor_item_stream_sha256=digest(item_bytes))
    output = {"doi-lookup-v13.tsv.gz": gzip_bytes(wt), "item-attributions-v13.tsv.gz": gzip_bytes(it),
              "readback.json": json_bytes(summary)}
    if pilot_pmid is not None:
        require(len(pilot_works) == 1 and pilot_items, "Missing projected pilot rows")
        output["verified-table-pilot.json"] = json_bytes(dict(
            predecessor_work_sha256=digest(work_bytes), predecessor_item_sha256=digest(item_bytes),
            work_tsv=as_tsv((*work_header, *WORK13), pilot_works).decode(),
            items_tsv=as_tsv((*item_header, *ITEM13), pilot_items).decode()))
    return output


def run(root, config, raw, out, phase):
    specs = config["articles"]
    verify_cohort(specs)
    selected = specs[:1] if phase == "pilot" else specs
    xml = checked(root, config["archive"])
    publications = {}
    with ZipFile(io.BytesIO(xml)) as archive:
        for spec in selected:
            page = archive.read(spec["xml_member"])
            require(digest(page) == spec["xml_sha256"], "Wrong PubMed XML response")
            records = ElementTree.fromstring(page).findall("./PubmedArticle")
            hits = [r for r in records if r.findtext("MedlineCitation/PMID") == spec["pmid"]]
            require(len(hits) == 1, "Expected one primary PMID")
            publications[spec["pmid"]] = verify_publication(root, spec, hits[0])
    work_bytes, item_bytes = [gzip.decompress(checked(root, config[label])) for label in ("works", "items")]
    positions = verify_positions(raw, publications, indexed(rows_of(item_bytes), "item_pointer"))
    for pmid in publications:
        require({r["pointer"] for r in positions if r["pmid"] == pmid} == EXPECTED_POSITIONS[pmid],
                "Native positions differ from the volume 55 cohort")
    pilot_pmid = specs[0]["pmid"]
    control = json_bytes(dict(article=publications[pilot_pmid],
                              positions=[r for r in positions if r["pmid"] == pilot_pmid]))
    result = {"verified-pilot.json": control, "publisher-identifiers.json": json_bytes(list(publications.values())),
              "native-position-attributions.json": json_bytes(positions)}
    projected = project(work_bytes, item_bytes, publications, positions, pilot_pmid)
    result["verified-table-pilot.json"] = projected["verified-table-pilot.json"]
    if phase == "full":
        require((out / "pilot" / "verified-pilot.json").read_bytes() == control,
                "Full comparison did not reproduce verified pilot")
        require((out / "pilot" / "verified-table-pilot.json").read_bytes() == result["verified-table-pilot.json"],
                "Full projection differs from the verified table pilot")
        result.update(projected)
    target = out / phase
    require(not target.exists(), "Output exists")
    with tempfile.TemporaryDirectory(dir=out) as temp:
        stage = Path(temp) / "ready"
        stage.mkdir(mode=0o700)
        for name, data in result.items():
            (stage / name).write_bytes(data)
        stage.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for key in ("root", "config", "raw", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    run(args.root, json.loads(args.config.read_bytes()), args.raw, args.out, args.phase)
