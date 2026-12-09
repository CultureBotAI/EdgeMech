"""Reopen the one named strain and its original species description, 2026-12-09.

Inputs are the private occurrence receipt, pinned raw JSON and PMID 27958192
PubMed XML. Save a private identity-only locator and the article abstract for
registration in the user's private literature catalog. No paper text goes in Git.
"""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from check_bacdive_shape_keywords_20261209 import require
from link_bacdive_cell_shape_citations_20261209 import RAW_SHA, checked, digest, encoded, iter_records, save_once


PILOT = "2a5e245c435f1cd577416b822b01a99a992a16d0c0c37bf0885a861e2d86e872"
XML = "9affa64dfce2cc64e9bf2ca2c46da11cb72e7f7b8c57d1cd942955d1400d44a9"
DOI = "10.1099/ijsem.0.001411"
PMID = "27958192"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=27958192&retmode=xml"


def deposit_spans(literal):
    spans = []
    offset = 0
    for part in literal.split(","):
        token = part.strip()
        require(token, "Empty collection deposit")
        start = offset + len(part) - len(part.lstrip())
        spans.append({"value": token, "start_char": start, "end_char": start + len(token)})
        offset += len(part) + 1
    return spans


def verify(args):
    pilot = json.loads(checked(args.pilot, PILOT))
    source = ET.fromstring(checked(args.pubmed_xml, XML))
    [paper] = source.findall("PubmedArticle")
    pmid = paper.findtext("MedlineCitation/PMID")
    doi = paper.findtext("PubmedData/ArticleIdList/ArticleId[@IdType='doi']")
    require((pmid, doi) == (PMID, DOI) and pilot["identity_evidence"]["reference_entry"]["doi_occurrences"][0]
            ["normalized_doi"] == doi, "Article and source-reference identity differ")
    locator = "MedlineCitation/Article/Abstract/AbstractText"
    [node] = paper.findall(locator)
    abstract = "".join(node.itertext())
    [strain] = [r for i, r in iter_records(args.raw) if i == pilot["record_index"]]
    require(strain["General"]["BacDive-ID"] == pilot["bacdive_id"] and pilot["raw_sha256"] == RAW_SHA,
            "Raw strain identity differs")
    classification = strain["Name and taxonomic classification"]
    name = classification["species"]
    designation = classification["strain designation"]
    require(classification["type strain"] == "yes" and digest(name.encode()) ==
            pilot["identity_evidence"]["released_species_label_sha256"], "Strain name or status differs")
    spans = deposit_spans(strain["External links"]["culture collection no."])
    deposits = [entry["value"] for entry in spans]
    require(len(deposits) == len(set(deposits)) == 2, "The pilot requires two distinct source deposits")
    # The authors mark the strain and deposits with superscript T. In the PubMed
    # abstract these appear as a trailing T. Require the complete final sentence.
    sentence = abstract[abstract.rindex("The type strain of "):]
    expected = f"The type strain of {name} is {designation}T (=" + "=".join(d + "T" for d in deposits) + ")."
    require(sentence == expected and abstract.count(expected) == 1, "Paper designation or deposit identity differs")
    start = len(abstract) - len(sentence)
    prefix = "/" + str(pilot["record_index"])
    fields = prefix + "/Name and taxonomic classification/"
    private = {"pilot_sha256": PILOT, "release_occurrence": pilot["occurrence_id"], "doi": doi, "pmid": pmid,
               "source_url": "https://pubmed.ncbi.nlm.nih.gov/27958192/", "source_xml_sha256": XML,
               "source_xml_url": EFETCH,
               "article_locator": "/PubmedArticleSet/PubmedArticle/" + locator,
               "text_version": "authors' abstract indexed by PubMed", "start_char": start, "end_char": len(abstract),
               "short_identity_sentence": sentence, "raw_sha256": RAW_SHA, "raw_record_index": pilot["record_index"],
               "raw_name": {"pointer": fields + "species", "value": name},
               "raw_designation": {"pointer": fields + "strain designation", "value": designation},
               "raw_type_status": {"pointer": fields + "type strain", "value": classification["type strain"]},
               "raw_deposits": {"pointer": prefix + "/External links/culture collection no.", "tokens": spans},
               "raw_designation_and_both_deposits_match": True, "paper_scope": "named type strain and deposit equivalence",
               "numeric_ncbi_assignment_source": "BacDive", "review_status": "queued", "scientific_review_credit": 0,
               "paper_rights": "unknown", "abstract_sha256": digest(abstract.encode())}
    for name, data in (("abstract.txt", abstract.encode()), ("taxonomic-paper-readback.json", encoded(private))):
        output = args.directory / name
        save_once(output, data)
        checked(output, digest(data))
    print(digest(encoded(private)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pilot", "pubmed-xml", "raw", "directory"):
        parser.add_argument("--" + name, type=Path, required=True)
    verify(parser.parse_args())
