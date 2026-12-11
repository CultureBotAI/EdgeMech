"""Extract the cited article's bibliographic fields from a pinned PMC OAI record.

Input is PMC GetRecord metadataPrefix=pmc_fm XML and the expected publication
identifiers. Print a JSON projection for source-accounting issue #321, 2026-12-11.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

OAI = "{http://www.openarchives.org/OAI/2.0/}"
ENDPOINT = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"


def one(node, path):
    matches = node.findall(path)
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one {path}, found {len(matches)}")
    return matches[0]


def text(node):
    return " ".join("".join(node.itertext()).split())


def extract(raw, expected_sha, pmid, pmcid):
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError("PMC XML digest differs")
    if not re.fullmatch(r"[1-9][0-9]*", pmid) or not re.fullmatch(r"PMC[1-9][0-9]*", pmcid):
        raise ValueError("Invalid PMID or PMCID")
    root = ET.fromstring(raw)
    if root.tag != OAI + "OAI-PMH":
        raise ValueError("Expected a PMC OAI-PMH envelope")
    request = one(root, OAI + "request")
    oai_id = "oai:pubmedcentral.nih.gov:" + pmcid[3:]
    if (request.text != ENDPOINT or request.attrib != {"verb": "GetRecord",
            "metadataPrefix": "pmc_fm", "identifier": oai_id}):
        raise ValueError("Unexpected OAI request identity or representation")
    record = one(one(root, OAI + "GetRecord"), OAI + "record")
    header = one(record, OAI + "header")
    if header.get("status") == "deleted" or one(header, OAI + "identifier").text != oai_id:
        raise ValueError("Expected the live OAI record header for the supplied PMCID")
    article = one(one(record, OAI + "metadata"), "{*}article")
    if not re.fullmatch(r"\{https?://jats\.nlm\.nih\.gov/ns/archiving/1\.[0-4]/?\}article", article.tag):
        raise ValueError("Expected the PMC JATS journal archiving namespace")
    if article.find("{*}body") is not None:
        raise ValueError("Expected front-matter-only XML")
    ns = article.tag.removesuffix("article")
    front = one(article, ns + "front")
    journal = one(front, ns + "journal-meta")
    meta = one(front, ns + "article-meta")
    ids = {}
    for element in meta.findall(ns + "article-id"):
        kind = element.get("pub-id-type")
        value = text(element)
        if not kind or not value:
            raise ValueError("Unlabeled or empty direct article identifier")
        ids.setdefault(kind, []).append(value)
    if ids.get("pmcid") != [pmcid] or ids.get("pmid") != [pmid]:
        raise ValueError("JATS article identifiers conflict with expected pair")
    authors = []
    for contributor in meta.findall(f"{ns}contrib-group/{ns}contrib"):
        if contributor.get("contrib-type") == "author":
            for name in contributor.findall(ns + "name"):
                authors.append({k: text(n) for k in ("given-names", "surname")
                                if (n := name.find(ns + k)) is not None})
    return {
        "response_sha256": expected_sha, "oai_identifier": oai_id, "metadata_prefix": "pmc_fm",
        "article_ids": ids, "article_title": text(one(one(meta, ns + "title-group"), ns + "article-title")),
        "authors": authors, "journal_titles": [text(n) for n in journal.findall(f"{ns}journal-title-group/{ns}journal-title")],
        "issns": [{"type": n.get("pub-type"), "value": text(n)} for n in journal.findall(ns + "issn")],
        "dates": [{"type": n.get("pub-type"), **{k: text(v) for k in ("year", "month", "day")
                  if (v := n.find(ns + k)) is not None}} for n in meta.findall(ns + "pub-date")],
        "coordinates": {k: [text(n) for n in meta.findall(ns + k)] for k in
                        ("volume", "issue", "fpage", "lpage", "elocation-id")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--pmid", required=True)
    parser.add_argument("--pmcid", required=True)
    args = parser.parse_args()
    print(json.dumps(extract(args.xml.read_bytes(), args.sha256, args.pmid, args.pmcid),
                     sort_keys=True, ensure_ascii=False, indent=2))
