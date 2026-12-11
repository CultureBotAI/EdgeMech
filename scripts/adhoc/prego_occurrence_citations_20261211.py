"""Resolve one September PREGO occurrence to its saved citation evidence, 2026-12-11.

Inputs are the private #786, #823 and #837 reports. Output is private metadata
for the selected release row. An optional local source is verified independently.
"""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import read_json
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from prego_citation_access_20261210 import PREGO
from prego_native_med_core_20261210 import NATIVE
from verify_bacdive_med_completeness_20261210 import digest, require

LINEAGE = ("prego-publication-habitats-20261210/full-archive.json", PREGO)
ADDITIONAL = ("prego-native-med-core-20261210/full.json.gz",
              "5fdc492a0ba5c0306750f91f3486cfbf01c97add4a584d67b3f21e53a3242b73")
IDENTITY = ("ordinal", "occurrence_id", "row_sha256", "source_pmids")


def ordinal_rows(rows):
    index = {row["ordinal"]: row for row in rows}
    require(len(index) == len(rows), "Repeated release ordinal")
    return index


def citation(pmid, previous, added, pages):
    pairs = previous["bacdive_med_dois"]
    sources = []
    for doi, pair in pairs.items():
        require(pair["pmid"] == pmid and pair["status"] == "EXACT_ABSTRACT", "Unmatched BacDive MED pair")
        for sha in pair["core_response_sha256"]:
            sources.append({"format": "med_core", "sha256": sha, "abstract_sha256": pair["abstract_sha256"],
                            "doi": doi})
    selected = previous["selected_m1_fulltext"]
    if selected:
        require("pmid:" + pmid in selected["identifiers"], "Library article identity differs")
        sources.append({"format": "jats", "sha256": selected["object_sha256"],
                        "record_sha256": selected["record_sha256"], "identifiers": selected["identifiers"]})
    if added:
        require(added["status"] == "TEXT", "Additional article lacks measured text")
        fmt = {"Europe PMC JATS XML, article front matter": "jats", "Europe PMC MED CORE JSON": "med_core",
               "europe_pmc_med_core": "med_core"}[added["format"]]
        sha = added["source_sha256"]
        if "path_relative_to_B" in added:
            path = added["path_relative_to_B"]
        else:
            page = pages[sha]
            require(pmid in page["requested"], "PMID outside retained query")
            path = "prego-native-med-core-20261210/responses/" + page["response_file"]
        sources.append({"format": fmt, "sha256": sha, "relative_source_path": path, "doi": added["doi"],
                        "pmcid": added["pmcid"], "abstract_sha256": added["abstract_sha256"]})
    require(bool(sources), "No enrolled source for the selected PMID")
    return {"native_pmid": pmid, "bacdive_med_dois": sorted(pairs), "sources": sources}


def one_case(row, earlier_row, additional_row, previous, additional, pages):
    for key in IDENTITY:
        require(row[key] == earlier_row[key] == additional_row[key], "Release identity or ordered PMIDs differ")
    citations = []
    for pmid in dict.fromkeys(row["source_pmids"]):
        article = citation(pmid, previous[pmid], additional.get(pmid), pages)
        require(article["bacdive_med_dois"] == sorted(row["registered_bacdive_med_pairs"][pmid]),
                "BacDive pair differs from original")
        citations.append(article)
    return {"release": row, "citations": citations, "source_files_reopened": [],
            "report_sha256": [LINEAGE[1], NATIVE[1], ADDITIONAL[1]], "scientific_assessments_added": 0}


def verify_source(raw, case):
    sha = digest(raw)
    matched = []
    for article in case["citations"]:
        pmid = article["native_pmid"]
        for src in article["sources"]:
            if sha != src["sha256"]:
                continue
            if src["format"] == "jats":
                front = ET.fromstring(raw).find("./front/article-meta")
                require(front is not None and [e.text for e in front.findall("article-id[@pub-id-type='pmid']")]
                        == [pmid], "JATS article PMID differs")
                if "abstract_sha256" in src:
                    paragraph, = front.findall("./abstract/p")
                    # XPath normalize-space preserves nonbreaking spaces.
                    abstract = re.sub(r"[ \t\r\n]+", " ", "".join(paragraph.itertext())).strip(" ")
            else:
                found = json.loads(raw)["resultList"]["result"]
                item, = [i for i in found if i.get("source") == "MED" and i.get("id") == i.get("pmid") == pmid]
                abstract = item["abstractText"]
            if "abstract_sha256" in src:
                require(digest(abstract.encode()) == src["abstract_sha256"], "Abstract fingerprint differs")
            matched.append(pmid)
    require(bool(matched), "File is outside the selected occurrence's citation evidence")
    return {"sha256": sha, "size_bytes": len(raw), "matched_native_pmids": list(dict.fromkeys(matched))}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--ordinal", type=int, required=True)
    cli.add_argument("--source", type=Path, action="append", default=[])
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--audit-with-pilot", type=Path, help="Reopen this exact case output first, then audit enrollment")
    args = cli.parse_args()
    lineage = ordinal_rows(read_json(args.root, LINEAGE)["rows"])
    prior = read_json(args.root, NATIVE)
    extra = read_json(args.root, ADDITIONAL)
    earlier_rows = ordinal_rows(prior["occurrences"])
    extra_rows = ordinal_rows(extra["occurrences"])
    require(lineage.keys() == earlier_rows.keys() == extra_rows.keys(), "Ordinal populations differ")
    pages = {page["sha256"]: page for page in extra["query_pages"]}

    def lookup(ordinal):
        require(ordinal in lineage, "Unknown PREGO release ordinal")
        return one_case(lineage[ordinal], earlier_rows[ordinal], extra_rows[ordinal],
                        prior["by_native_pmid"], extra["articles"], pages)

    case = lookup(args.ordinal)
    case["source_files_reopened"] = [verify_source(path.read_bytes(), case) for path in args.source]
    if args.audit_with_pilot:
        require(bool(args.source), "Enrollment audit needs a pilot with source bytes")
        confirm_saved_pilot(args.audit_with_pilot, encoded(case))
        pmids = set()
        mentions = 0
        for ordinal in lineage:
            ids = lookup(ordinal)["release"]["source_pmids"]
            pmids.update(ids)
            mentions += len(ids)
        case = {"report_sha256": case["report_sha256"], "pilot_sha256": digest(encoded(case)),
                "distinct_originals_with_source_locators": len(lineage), "distinct_native_pmids": len(pmids),
                "native_pmid_mentions": mentions, "scientific_assessments_added": 0}
    publish(args.out, encoded(case), allow_identical=True)


if __name__ == "__main__":
    main()
