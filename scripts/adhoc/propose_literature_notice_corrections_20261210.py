"""Construct the two separately verified primary-article proposals for #754, 2026-12-10.

Read the frozen original-level audit, title map and four public PubMed records.
Keep both studies' prior resolution and relative notice metadata in a private overlay.
"""

import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import nonblind_six_axis_coverage_20261209 as core
from prepare_bacdive_citation_20261208 import encoded, save_once

FULL = "d31f562aca4f2ab0b2fd6b86e0a205b4dabb388b8c8c1e9d89c5469cbd142086"
TITLES = "6166e8fc5d0b9ff490253af425b5cd73e7dc09158a0ce0925553f82852804e9d"
MED = {"gaffney-correction-med.xml": "f7bdb160e765f7137ec46af51cd0081981dd2576c610500952d1b31392e47b50",
       "remaining-three-med.xml": "5af25d4ba902b03bc3a71382d3901b891f844288cbf8cd0209aaf2af4a212c72"}
CROSSREF = "1d12eabf9cf4d40d2c684972e848cdf743472aa429dd3d2edba1f65e82fea75e"


def words(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def metadata(path, pin):
    root = ET.fromstring(core.pinned(path, pin))
    for item in root.findall("PubmedArticle"):
        article = item.find("MedlineCitation/Article")
        doi = item.findall('PubmedData/ArticleIdList/ArticleId[@IdType="doi"]')
        core.require(len(doi) == 1, "Missing or ambiguous PubMed DOI")
        yield {
            "pmid": item.findtext("MedlineCitation/PMID"),
            "doi": doi[0].text.lower(),
            "title": "".join(article.find("ArticleTitle").itertext()),
            "relations": [{"type": r.get("RefType"), "pmid": r.findtext("PMID")}
                          for r in item.findall("MedlineCitation/CommentsCorrectionsList/CommentsCorrections")],
        }


def primary_for(row, notice, all_articles):
    native = words(row["native_reference"])
    core.require(not re.search(r"\b(corrigendum|erratum)\b", native),
                 "Source itself cites a correction")
    core.require(words(notice["title"]).startswith("corrigendum") and
                 row["historical_candidate_doi"] == notice["doi"], "Not the enrolled notice")
    matches = [a for a in all_articles if a["doi"] != notice["doi"] and words(a["title"]) in native
               and words(a["title"]) in words(notice["title"])]
    core.require(len(matches) == 1, "Primary-study title missing or ambiguous")
    primary = matches[0]
    if row["independently_identified_original_doi"]:
        core.require(primary["doi"] == row["independently_identified_original_doi"], "Registry primary differs")
    registered = [r["pmid"] for r in notice["relations"] if r["type"] == "ErratumFor"]
    if registered:
        core.require(registered == [primary["pmid"]] and {"type": "ErratumIn", "pmid": notice["pmid"]} in primary["relations"],
                     "Registered correction relation is inconsistent")
    return primary


def build(root, only):
    by_doi = {article["doi"]: article for path, pin in MED.items() for article in metadata(root / path, pin)}
    title_map = json.loads(core.pinned(root / "title-corroboration-full.json", TITLES))
    original_map = json.loads(core.pinned(root / "full-qualified.json", FULL))
    crossref = json.loads(core.pinned(root / "gaffney-crossref.json", CROSSREF))["message"]
    changes = []
    for row in title_map["rows"]:
        doi = row["historical_candidate_doi"]
        if row["disposition"] != "historical_candidate_is_correction" or (only is not None and doi != only):
            continue
        notice = by_doi[doi]
        primary = primary_for(row, notice, by_doi.values())
        identities = [{"ordinal": r["ordinal"], "occurrence_id": r["occurrence_id"], "row_sha256": r["row_sha256"],
                       "native_citation_sha256": r["native_citation_sha256"]} for r in original_map["rows"]
                      if r["route"] == "historical_candidate" and doi in r["doi_keys"]]
        core.require(len(identities) == row["historical_assigned_occurrences"], "Affected population differs")
        change = {"historical_candidate": notice, "proposed_primary": primary, "native_reference": row["native_reference"],
                  "originals": identities, "historical_matched_title": row["historical_matched_title"]}
        if crossref["DOI"].lower() == doi:
            change["crossref_relation"] = crossref.get("relation")
            change["crossref_update_to"] = crossref.get("update-to")
        changes.append(change)
    core.require(len(changes) == (2 if only is None else 1), "Unexpected correction inventory")
    return {"only_notice": only, "proposals": changes, "new_scientific_assessments": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one-notice")
    mode.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    if args.pilot:
        pilot = json.loads(args.pilot.read_bytes())
        core.require(isinstance(pilot["only_notice"], str) and build(args.root, pilot["only_notice"]) == pilot,
                     "Complete correction pilot does not reproduce")
    data = encoded(build(args.root, args.one_notice))
    save_once(args.out, data)
    core.private_readback(args.out, data)
    print(core.sha(data))


if __name__ == "__main__":
    main()
