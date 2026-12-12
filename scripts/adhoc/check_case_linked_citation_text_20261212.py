"""Compare the 38 case-linked works' complete titles with retained PubMed reference text.

EdgeMech #321, 2026-12-12. Inputs are the frozen case-linked plan and 996-work
EFetch ZIP. Output is a metadata-only pilot or per-native-item lead inventory.
Run pilot then full with the same --root and --out. No source requests.
"""

import argparse
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from bacdive_private_report_20261210 import publish
from check_retained_cited_reference_identifiers_20261212 import (
    checked,
    digest,
    encode,
    identity,
    standalone_dois,
)

PLAN = {"path": "case-linked-bibliographic-query-plan-43-20261212/verified/query-plan-full.json",
        "sha256": "e049ffc4b2ff6bfa64a8ca0b1a27ae24d457b7f5fc115219c5dcc639d034e0de"}
ARCHIVE = {"path": "pubmed-996-primary-article-identifiers-20261211/pubmed-996-efetch.zip",
           "sha256": "e573924457d3f5365148c7522f7a575a649c8a3a8ecd27a101a496b215e609b1"}


def normalized(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def page(archive, pages, n):
    raw = archive.read(f"responses/page-{n:02}.xml")
    if len(raw) != pages[n]["bytes"] or digest(raw) != pages[n]["sha256"]:
        raise ValueError("Changed response")
    root = ET.fromstring(raw)
    if root.tag != "PubmedArticleSet":
        raise ValueError("Expected a PubMed article set")
    return root


def article_titles(article):
    result = {}
    for field, tag in (("title", "ArticleTitle"), ("vernacular_title", "VernacularTitle")):
        node = article.find(f"MedlineCitation/Article/{tag}")
        result[field] = normalized("".join(node.itertext()) if node is not None else "")
    return result


def compare(root, member, titles):
    totals = {"reference_elements": 0, "nonempty_citations": 0}
    hits = []
    for a, article in enumerate(root.findall("PubmedArticle")):
        owner = article.findtext("MedlineCitation/PMID")
        for j, group in enumerate(article.findall("PubmedData//ReferenceList")):
            for k, ref in enumerate(group.findall("Reference")):
                totals["reference_elements"] += 1
                citation = ref.find("Citation")
                source = "".join(citation.itertext()) if citation is not None else ""
                text = normalized(source)
                totals["nonempty_citations"] += bool(text)
                for uid, terms in titles.items():
                    fields = sorted(field for field, term in terms.items() if term and f" {term} " in f" {text} ")
                    if fields:
                        ids = ref.findall("ArticleIdList/ArticleId")
                        hits.append({"target_pmid": uid, "matched_title_fields": fields, "member": member,
                                     "host_pmid": owner, "location": [a, j, k],
                                     "citation_sha256": digest(source.encode()),
                                     "cited_pmids": identity(ids, "IdType", "pubmed"),
                                     "typed_dois": identity(ids, "IdType", "doi"),
                                     "citation_doi_strings": standalone_dois(source)})
    return totals, hits


def run(root, out, phase):
    out.mkdir(parents=True, mode=0o700, exist_ok=True)
    control_id = "18646406"
    with zipfile.ZipFile(io.BytesIO(checked(root, ARCHIVE))) as archive:
        pages = json.loads(archive.read("manifest.json"))["responses"]
        if len(pages) != 11 or sorted(archive.namelist()) != sorted(
            ["manifest.json", *(f"responses/page-{n:02}.xml" for n in range(len(pages)))]
        ):
            raise ValueError("Different archived response set")
        primary = page(archive, pages, 7)
        article, = [a for a in primary.findall("PubmedArticle") if a.findtext("MedlineCitation/PMID") == control_id]
        title = "".join(article.find("MedlineCitation/Article/ArticleTitle").itertext())
        titles = {control_id: {"title": normalized(title)}}
        totals, hits = compare(page(archive, pages, 9), 9, titles)
        if not any(h["location"] == [46, 0, 12] and h["host_pmid"] == "23400108"
                   and h["cited_pmids"] == [control_id] for h in hits):
            raise ValueError("Known cited work was not recovered from complete title text")
        pilot = encode({"source": ARCHIVE, "primary_member": 7, "primary_pmid": control_id,
                        "title_sha256": digest(title.encode()), "reference_counts": totals, "hits": hits})
        if phase == "pilot":
            publish(out / "pilot.json", pilot, allow_identical=True)
            return
        if (out / "pilot.json").read_bytes() != pilot:
            raise ValueError("Persisted control differs")
        plan = json.loads(checked(root, PLAN))
        ordinary = [r for r in plan["rows"] if r["request_scope"] == "planned"]
        titles = {}
        result = {}
        by_page = {}
        for row in ordinary:
            uid = row["pmid"]
            native, = row["native_items"]
            if uid in result or native["pmid"] != uid or native["source_role"] != "bibliography":
                raise ValueError("Different original item identity")
            terms = {f: normalized(row["efetch"][f]) for f in ("title", "vernacular_title")}
            if not terms["title"]:
                raise ValueError("Missing primary title")
            titles[uid] = terms
            by_page.setdefault(row["efetch_member"], []).append(row)
            result[uid] = {"native_item": native, "efetch_sha256": row["efetch_sha256"],
                           "compared_title_fields": sorted(f for f in terms if terms[f]), "leads": []}
        if len(result) != 38:
            raise ValueError("Different ordinary plan cohort")
        member_counts = []
        for n in range(len(pages)):
            source = page(archive, pages, n)
            articles = source.findall("PubmedArticle")
            for row in by_page.pop(f"responses/page-{n:02}.xml", []):
                uid = row["pmid"]
                article = articles[row["efetch_article_zero_based"]]
                if (row["efetch_sha256"] != pages[n]["sha256"]
                        or article.findtext("MedlineCitation/PMID") != uid
                        or article_titles(article) != titles[uid]):
                    raise ValueError("Target article identity or archived title differs")
            totals, hits = compare(source, n, titles)
            member_counts.append({"member": n, "sha256": pages[n]["sha256"], **totals})
            for hit in hits:
                result[hit["target_pmid"]]["leads"].append(hit)
        if by_page:
            raise ValueError("Target title refers to a missing archived page")
    publish(out / "full.json", encode({"sources": [ARCHIVE, PLAN], "pilot_sha256": digest(pilot),
            "members": member_counts, "works": result, "new_doi_assignments": 0}), allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["pilot", "full"])
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    run(args.root, args.out, args.phase)
