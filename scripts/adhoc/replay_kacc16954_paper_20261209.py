"""Replay one BacDive field-linked paper for KACC 16954 (EdgeMech, 2026-12-09).

Read the verified 25-case bindings and original PubMed XML. Write the abstract
and a private, occurrence-bound quote receipt for the scientific reviewer.
"""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from prepare_bacdive_citation_20261208 import save_once

OCCURRENCE = "urn:kg-microbe:occurrence:v1:a284406b2da3a38aa42592c89d99870857db14e39547c16d4220b8fd34631522"
DOI = "10.1099/ijsem.0.000893"
PMID = "26763907"
PUBMED_XML_SHA256 = "e221d66b665945f91fd0cee27c533d0e5cf414b2fb4a54f017af683084852b79"
QUOTE = "The type strain is 5GH18-14T (\u2009=\u2009KACC 16954T\u2009=\u2009JCM 30862T)."


def read_accepted_xml(pubmed):
    raw = pubmed.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PUBMED_XML_SHA256:
        raise ValueError("PubMed XML differs from the independently acquired record")
    return raw


def replay(bindings, pubmed, directory):
    data = bindings.read_bytes()
    if hashlib.sha256(data).hexdigest() != "3f9754acfab9ea6de45dd8d2cccce4b9e105b76727e7ee9d87f8e213382030bf":
        raise ValueError("Expected the independently checked 25-case DOI binding bundle")
    case, = (item for item in json.loads(data)["cases"] if item["occurrence_id"] == OCCURRENCE)
    linked, = (lead for lead in case["doi_locators"]
               if lead["normalized_doi"] == DOI and lead["association"] == "field_linked_reference")
    raw = read_accepted_xml(pubmed)
    article, = ET.fromstring(raw).findall("./PubmedArticle")
    if (article.findtext("./MedlineCitation/PMID") != PMID
            or article.findtext("./PubmedData/ArticleIdList/ArticleId[@IdType='doi']") != DOI):
        raise ValueError("PubMed article identifiers differ from the target")
    node, = article.findall("./MedlineCitation/Article/Abstract/AbstractText")
    abstract = "".join(node.itertext())
    if abstract.count(QUOTE) != 1 or "Lysobacter terricola sp. nov. is proposed." not in abstract:
        raise ValueError("Taxon name or exact unique quotation cannot be replayed")
    text = abstract.encode("utf-8")
    save_once(directory / "pmid-26763907-abstract.txt", text)
    start = abstract.index(QUOTE)
    result = {
        "occurrence_id": OCCURRENCE, "sidecar_sha256": case["sidecar_sha256"],
        "field": linked, "doi": DOI, "pmid": PMID, "inspected_extent": "abstract",
        "source_url": "https://pubmed.ncbi.nlm.nih.gov/26763907/",
        "raw_xml_sha256": hashlib.sha256(raw).hexdigest(), "abstract_sha256": hashlib.sha256(text).hexdigest(),
        "abstract_xml_path": "./MedlineCitation/Article/Abstract/AbstractText",
        "quotation": QUOTE, "character_span": [start, start + len(QUOTE)],
        "paper_finding": "The authors identify KACC 16954 and JCM 30862 as deposits of the type strain "
                         "for their proposed species Lysobacter terricola.",
        "pending": ["Release-bound NCBI taxon ID", "Applicability of subclass_of to these node types",
                    "Endpoint categories and versioned definitions", "Independent scientific review and save"],
        "release_binding": case["release_binding"], "scientific_review_credit": 0,
    }
    save_once(directory / "kacc16954-paper-replay.json",
              (json.dumps(result, sort_keys=True, ensure_ascii=False) + "\n").encode())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("bindings", "pubmed", "directory"):
        parser.add_argument("--" + arg, type=Path, required=True)
    print(json.dumps(replay(**vars(parser.parse_args())), sort_keys=True, ensure_ascii=False))
