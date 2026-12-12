"""Append one publisher-identified native bibliography work to the v11 streams (2026-12-12).

For the v12 EdgeMech PR. Inputs are pinned work/item tables, a native-position inventory,
and a reviewed publisher decision with its retained article, issue, MED and PubMed records.
The pilot writes the one actual work and item. Full replay preserves the old table bytes.
"""

import argparse
import gzip
import json
import re
import tempfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

from append_cnki_journal_attributions_20261211 import restore
from append_corroborated_openalex_dois_20261211 import rows_of
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from apply_publisher_doi_correction_v11_20261212 import JournalPage, indexed
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import digest, require

WORK = ("v12_membership", "v12_external_pmid", "v12_pmid_only_numbered_reference_items",
        "v12_pmid_only_bibliography_items", "v12_source_routes", "v12_publisher_source_sha256")
ITEM = ("v12_effective_doi", "v12_assignment_role", "v12_publisher_source_sha256")
PRIOR_WORK = tuple(f.replace("v12_", "v11_", 1) for f in WORK[:-1])
ROUTE = "publisher_article_identity"


def title_words(value):
    """Tokenize titles to accommodate index punctuation and bracketed translations."""
    return re.findall(r"\w+", value.casefold())


class PublisherArticle(JournalPage):
    """Keep author-list translations separate when validating publisher metadata."""

    def __init__(self, content):
        self.author_tags = {}
        self.titles_by_language = {}
        super().__init__(content)

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        fields = dict(attrs)
        name = fields.get("name")
        language = (fields.get("xml:lang") or fields.get("lang") or "").casefold().split("-")[0]
        if tag == "meta" and name == "citation_title":
            self.titles_by_language.setdefault(language, []).append(fields.get("content") or "")
        if tag == "meta" and name in {"citation_authors", "citation_author"} and fields.get("content"):
            self.author_tags.setdefault(language, {}).setdefault(name, []).append(fields["content"])

    def verify_authors(self, authors):
        tags = self.author_tags.get("en", self.author_tags.get("", {}))
        lists = [re.split(r"\s*(?:[,;]|\band\b)\s*", value) for value in tags.get("citation_authors", [])]
        if "citation_author" in tags:
            lists.append(tags["citation_author"])
        expected = [title_words(author) for author in authors]
        require(expected and lists and all([title_words(author) for author in names] == expected for names in lists),
                "Publisher author list differs or is missing")


class IssueCards(HTMLParser):
    """Extract bibliography from the article cards, excluding abstract and body text."""

    def __init__(self, html):
        super().__init__()
        self.cards = []
        self.card = None
        self.li_depth = 0
        self.position = False
        self.feed(html.decode("utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "li":
            if self.card is not None:
                self.li_depth += 1
            elif "article_line" in classes:
                self.card = {"files": [], "links": [], "position": []}
                self.li_depth = 1
        if self.card is None:
            return
        if tag == "input" and attrs.get("name") == "FileNO":
            self.card["files"].append(attrs.get("value"))
        if tag == "p":
            self.position = "article_position" in classes
        if tag == "a" and self.position:
            self.card["links"].append(urlsplit(attrs.get("href") or ""))

    def handle_endtag(self, tag):
        if tag == "p":
            self.position = False
        if tag == "li" and self.card is not None:
            self.li_depth -= 1
            if self.li_depth == 0:
                self.cards.append(self.card)
                self.card = None
                self.position = False

    def handle_data(self, data):
        if self.position and self.card is not None:
            self.card["position"].append(data)


def verified_source(source):
    raw = source("decision")
    decision = json.loads(raw)
    doi, pmid = decision["doi"], decision["pmid"]
    require(re.fullmatch(r"10\.\d{4,9}/\S+", doi) and doi == doi.casefold()
            and pmid.isascii() and pmid.isdecimal(), "Invalid work identifiers")
    article, issue = source("article"), source("issue")
    require(digest(article) == decision["publisher_article"]["sha256"] and
            digest(issue) == decision["publisher_issue"]["sha256"], "Publisher page pins differ")
    pages = decision["pages"].replace("–", "-")
    first, last = pages.split("-")
    page = PublisherArticle(article)
    page.verify_authors(decision["authors"])
    meta = page.metadata
    expected = {"citation_doi": doi, "citation_issn": decision["print_issn"],
                "citation_volume": decision["volume"], "citation_issue": decision["issue"],
                "citation_firstpage": first, "citation_lastpage": last}
    require(all(meta.get(k) == [v] for k, v in expected.items())
            and decision["title"] in meta.get("citation_title", []), "Article metadata differs")
    cards = [c for c in IssueCards(issue).cards if c["files"] == [decision["publisher_article_id"]]]
    require(len(cards) == 1, "Missing or repeated issue article card")
    card = cards[0]
    position = " ".join("".join(card["position"]).split())
    coords = f"{decision['year']}, {decision['volume']}({decision['issue']}):{pages}."
    dois = [link.path.lstrip("/").casefold() for link in card["links"]
            if link.hostname in ("doi.org", "dx.doi.org")]
    require(coords in position and dois == [doi], "DOI or pagination differs on that issue card")
    pubmed = ElementTree.fromstring(b"<record>" + source("pubmed_elements") + b"</record>")
    med = json.loads(source("med"))
    require(pubmed.findtext("PMID") == med["id"] == pmid and med["source"] == "MED"
            and pubmed.findtext("ArticleIdList/ArticleId[@IdType='pubmed']") == pmid,
            "Index PMID differs")
    typed = [e.text for e in pubmed.findall(".//ArticleId[@IdType='doi']")]
    typed += [e.text for e in pubmed.findall(".//ELocationID[@EIdType='doi']")]
    require(all(v and v.casefold() == doi for v in typed) and
            (not med.get("doi") or med["doi"].casefold() == doi),
            "Conflicting typed DOI on the indexed article")
    require(title_words(pubmed.findtext("ArticleTitle", "")) == title_words(decision["title"])
            == title_words(med["title"])
            and [n.text for n in pubmed.findall("LastName")] ==
            [author.split()[-1] for author in decision["authors"]], "Title or author order differs")
    require(pubmed.findtext("Journal/ISSN") == decision["print_issn"]
            and pubmed.findtext("Journal/JournalIssue/Volume") == med["journalVolume"] == decision["volume"]
            and pubmed.findtext("Journal/JournalIssue/Issue") == med["issue"] == decision["issue"]
            and pubmed.findtext("Journal/JournalIssue/PubDate/Year") == med["pubYear"] == str(decision["year"])
            and (pubmed.findtext("Pagination/StartPage"), pubmed.findtext("Pagination/EndPage")) ==
            (first, last) and med["pageInfo"] == pages, "Indexed work coordinates differ")
    native = json.loads(source("raw_item"))
    item = native["native_item"]
    require(native["native_role"] == "bibliography" and
            str(item["Pubmed-ID"]) == pmid and not item.get("DOI") and
            title_words(item["title"]) == title_words(decision["title"]),
            "Native item does not match the work")
    return doi, pmid, digest(raw), native


def new_work(header, doi):
    values = dict.fromkeys(header, "")
    for key in header:
        if key.endswith(("_mentions", "_items")):
            values[key] = "0"
        if key.endswith(("membership", "source_routes")):
            values[key] = "outside_v11"
        if key in ("m1_held", "m1_abstract", "m1_body", "m5_held", "m5_abstract", "m5_body"):
            values[key] = "NA"
    values["doi"] = doi
    return values


def run(root, config, out, phase):
    def source(label):
        return checked(root, config["files"][label])

    doi, pmid, decision_pin, raw = verified_source(source)
    work_bytes, item_bytes = (gzip.decompress(source(k)) for k in ("works", "items"))
    works, items = indexed(rows_of(work_bytes), "doi"), indexed(rows_of(item_bytes), "item_pointer")
    inventory = indexed(json.loads(gzip.decompress(source("native_inventory")))["rows"], "item")
    pointer = raw["item_pointer"]
    require(items.keys() == inventory.keys() and list(works) == sorted(works),
            "Inventory membership or roster ordering differs")
    for key, row in items.items():
        position = inventory[key]
        require(position["pmids"] == [row["pmid"]] and position["source_role"] == row["native_role"]
                and str(position["bacdive_id"]) == row["v11_bacdive_id"]
                and row["record_pointer"] == "/" + key.split("/")[1], "Native coordinate differs")
    require([key for key, row in items.items() if row["pmid"] == pmid] == [pointer],
            "Expected one native position for target PMID")
    target = items[pointer]
    require(str(raw["bacdive_id"]) == target["v11_bacdive_id"] and target["native_role"] == "bibliography"
            and not target["v11_effective_doi"] and not inventory[pointer]["doi_tokens_elsewhere_on_this_item"],
            "Target is not an unresolved native bibliography position")
    work_header, item_header = tuple(next(iter(works.values()))), tuple(target)
    require(not (set(work_header) & set(WORK) or set(item_header) & set(ITEM)),
            "Successor columns already present")
    prior = works.get(doi)
    before = Counter((r["v11_effective_doi"], r["native_role"]) for r in items.values()
                     if r["v11_effective_doi"])
    require(all(key in works and role in ("reference", "bibliography") for key, role in before),
            "Unrecognized effective DOI or native role")
    for key, row in works.items():
        require(int(row[PRIOR_WORK[2]]) == before[key, "reference"]
                and int(row[PRIOR_WORK[3]]) == before[key, "bibliography"],
                "Predecessor work and item counts disagree")
    require(all(row["v11_external_pmid"] != pmid for row in works.values())
            and (prior is None or prior["v11_membership"] == "literal_only"),
            "Existing external assignment requires separate adjudication")
    source_row = prior if prior is not None else new_work(work_header, doi)
    routes = prior["v11_source_routes"] + "+" + ROUTE if prior is not None else ROUTE
    added_work = [*source_row.values(), "both" if prior is not None else "external_only",
                  pmid, "0", "1", routes, decision_pin]
    added_item = [*target.values(), doi, "publisher_attested_bibliography", decision_pin]
    wh, ih = (*work_header, *WORK), (*item_header, *ITEM)
    pilot = {"doi-lookup.tsv.gz": gzip_bytes(as_tsv(wh, [added_work])),
             "item-attributions.tsv.gz": gzip_bytes(as_tsv(ih, [added_item]))}
    if phase == "pilot":
        return pilot
    require(all((out / "pilot" / k).read_bytes() == v for k, v in pilot.items()),
            "Actual pilot differs from full replay")
    wkeys = sorted(works.keys() | {doi})
    wt = as_tsv(wh, (added_work if k == doi else
                     [*works[k].values(), *(works[k][f] for f in PRIOR_WORK), ""] for k in wkeys))
    it = as_tsv(ih, (added_item if k == pointer else
                     [*row.values(), row["v11_effective_doi"], "", ""] for k, row in items.items()))
    require(restore(wt, work_header, works) == work_bytes and restore(it, item_header) == item_bytes,
            "Byte-exact predecessor recovery failed")
    roles = Counter(row["native_role"] for row in items.values() if row["v11_effective_doi"])
    roles["bibliography"] += 1
    summary = {"doi": doi, "pmid": pmid, "native_item": pointer, "existing_work": prior is not None,
               "distinct_doi_keys": len(wkeys), "native_pmid_only_items": len(items),
               "assigned_by_role": roles, "unresolved_pmid_only_items": len(items) - roles.total(),
               "v11_work_stream_sha256": digest(work_bytes), "v11_item_stream_sha256": digest(item_bytes),
               "v12_work_stream_sha256": digest(wt), "v12_item_stream_sha256": digest(it)}
    return {"doi-lookup-v12.tsv.gz": gzip_bytes(wt), "item-attributions-v12.tsv.gz": gzip_bytes(it),
            "readback.json": (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    for arg in ("root", "config", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    target = args.out / args.phase
    if target.exists():
        parser.error("Output directory exists")
    blobs = run(args.root, json.loads(args.config.read_bytes()), args.out, args.phase)
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        stage = Path(tmp) / "ready"
        stage.mkdir(mode=0o700)
        for name, data in blobs.items():
            (stage / name).write_bytes(data)
        stage.rename(target)


if __name__ == "__main__":
    main()
