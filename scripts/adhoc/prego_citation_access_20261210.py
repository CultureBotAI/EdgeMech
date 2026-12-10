"""Join the September PREGO publication evidence to the dated BacDive DOI index.

Use the authenticated #786 occurrence table, #816 DOI index and the private
library's selected PMID 25414513 XML. Write citation metadata only. 2026-12-10.
"""

import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from index_bacdive_citation_sources_20261210 import MED_TEXT, confirm_saved_pilot
from verify_bacdive_med_completeness_20261210 import checked_file, require

PREGO = "39ad81ff7f10a2afbdb9d3380767228dd2daa229b5bd6a22dc6d8741785f1b47"
INDEX = "f255e8b2f05a49797a3facbd02cf64e489446c1cad2ef346f300b0f09e9794d8"
XML_RECORD = "25197ae80ef298246b7980b53e6793651301ce6da04495a47a98032a02630e73"
XML_OBJECT = "6a6c3f10c37314d264d67ac57b43c2c1a49a0e819c8a066e628897cb1dda19bb"
XML_PMID = "25414513"
PILOT = 17603218


def read_selected_xml(library):
    record = json.loads(checked_file(library / "records" / (XML_RECORD + ".json"), XML_RECORD))
    raw = checked_file(library / "objects" / "sha256" / XML_OBJECT[:2] / XML_OBJECT, XML_OBJECT)
    require("pmid:" + XML_PMID in record["identifiers"] and record["kind"] == "fulltext"
            and record["object_sha256"] == XML_OBJECT and len(raw) == record["size_bytes"] == 28030,
            "Selected XML differs from the registered article")
    return {"record_sha256": XML_RECORD, "object_sha256": XML_OBJECT, "size_bytes": len(raw),
            "identifiers": record["identifiers"], "host": "m1"}


def index_by_pmid(index):
    by_pmid = defaultdict(dict)
    for doi, article in index["rows"].items():
        if article["group"] == "historical_med_match":
            for pair in article["pairs"]:
                by_pmid[pair["pmid"]][doi] = pair
    return by_pmid


def report(originals, by_pmid, xml):
    articles, edges = {}, []
    with_pair = with_text = 0
    for original in originals:
        pmids = original["source_pmids"]
        declared = original["registered_bacdive_med_pairs"]
        require(bool(pmids) and set(declared) == set(pmids) and all(pmids), "Native PMID list differs")
        for pmid in pmids:
            pairs = by_pmid.get(pmid, {})
            require(sorted(pairs) == sorted(declared[pmid]), "Frozen PREGO and BacDive pair sets differ")
            if pmid not in articles:
                articles[pmid] = {"bacdive_med_dois": pairs,
                                  "selected_m1_fulltext": xml if pmid == XML_PMID else None,
                                  "observed_text": pmid == XML_PMID or any(
                                      p["status"] in MED_TEXT for p in pairs.values())}
        with_pair += any(declared.values())
        with_text += any(articles[p]["observed_text"] for p in pmids)
        edges.append({k: original[k] for k in ("ordinal", "occurrence_id", "row_sha256", "source_pmids")})
    return {"inputs": {"prego_occurrences": PREGO, "bacdive_index": INDEX, "selected_xml_record": XML_RECORD},
            "occurrences": edges, "by_native_pmid": articles,
            "distinct_occurrences": len(edges), "distinct_native_pmids": len(articles),
            "pmids_with_bacdive_pair": sum(bool(a["bacdive_med_dois"]) for a in articles.values()),
            "pmids_with_observed_text": sum(a["observed_text"] for a in articles.values()),
            "occurrences_with_bacdive_pair": with_pair, "occurrences_with_observed_text": with_text,
            "scientific_assessments_added": 0}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "library", "out"):
        cli.add_argument("--" + arg, required=True, type=Path)
    cli.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    source = json.loads(checked_file(args.root / "prego-publication-habitats-20261210/full-archive.json", PREGO))
    index_path = args.root / "bacdive-citation-source-index-20261210/all-final.json.gz"
    by_pmid = index_by_pmid(json.loads(gzip.decompress(checked_file(index_path, INDEX))))
    xml = read_selected_xml(args.library)
    rows = source["rows"]
    (one,) = (row for row in rows if row["ordinal"] == PILOT)
    pilot = gzip.compress(encoded(report([one], by_pmid, xml)), mtime=0)
    if args.verified_pilot:
        confirm_saved_pilot(args.verified_pilot, pilot)
        result = report(rows, by_pmid, xml)
        require(result["distinct_occurrences"] == source["selected"] == 5360
                and result["distinct_native_pmids"] == source["distinct_pmids"] == 1999
                and result["occurrences_with_bacdive_pair"] == source["originals_with_a_verified_bacdive_pair"]
                and result["pmids_with_bacdive_pair"] == source["distinct_pmids_in_verified_bacdive_pairs"],
                "Native evidence totals differ")
        payload = gzip.compress(encoded(result), mtime=0)
    else:
        payload = pilot
    publish(args.out, payload, allow_identical=True)


if __name__ == "__main__":
    main()
