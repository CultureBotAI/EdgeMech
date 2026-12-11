"""Map LPSN September publication endpoints to the frozen BacDive citation index, 2026-12-11.

Read the original occurrence identities retained by the LPSN release comparison
and the DOI-keyed #816 source index. Save the DOI route, if available, for each
original. The single-PMID pilot exercises the reverse identifier join.
"""

import argparse
import gzip
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import read_json
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from verify_bacdive_med_completeness_20261210 import require

LPSN = ("lpsn-release-native-mentions-20261210/full-portable.json.gz",
        "36444c3bef43a98bd5984469917598aafc6ec8e6fa23e2b39834d6182adadaaf")
BACDIVE = ("bacdive-citation-source-index-20261210/all-final.json.gz",
           "f255e8b2f05a49797a3facbd02cf64e489446c1cad2ef346f300b0f09e9794d8")
ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def index_pmids(citations):
    """Retain every matched MED association, including repeated PMID across keys."""
    reverse = defaultdict(dict)
    for doi, citation in citations.items():
        if citation["group"] == "historical_med_match":
            for pair in citation["pairs"]:
                pmid = pair["pmid"]
                require(doi not in reverse[pmid], "Duplicate historical PMID/DOI pair")
                reverse[pmid][doi] = pair["status"]
    return reverse


def resolve(original, citations, pmids):
    kind, identifier = original["publication"].split(":", 1)
    kind = kind.lower()
    if kind == "doi":
        key = identifier.translate(ASCII_LOWER)
        matches = {key: None} if key in citations else {}
        route = "literal_doi" if matches else "no_literal_doi_match"
    elif kind == "pmid":
        matches = pmids.get(identifier, {})
        route = "matched_med_pair" if matches else "no_matched_med_pair"
    else:
        raise ValueError(f"Unexpected publication identifier {original['publication']}")
    bindings = [{"literal_doi": doi, "group": citations[doi]["group"], "med_pair_status": status,
                 "raw_mention_counts": citations[doi]["raw_mention_counts"]} for doi, status in sorted(matches.items())]
    row = {k: original[k] for k in ("ordinal", "occurrence_id", "row_sha256", "taxon", "publication")}
    return {**row, "route": route, "bindings": bindings}


def report(originals, citations, pmids):
    rows = [resolve(original, citations, pmids) for original in originals]
    by_route = Counter(row["route"] for row in rows)
    work_keys = {b["literal_doi"] for row in rows for b in row["bindings"]}
    return {"inputs": dict((LPSN, BACDIVE)), "originals": rows,
            "summary": {"originals": len(rows), "by_route": dict(by_route),
                        "distinct_matched_literal_doi_keys": len(work_keys),
                        "multiple_key_originals": sum(len(r["bindings"]) > 1 for r in rows)}}


def compressed(document):
    return gzip.compress(encoded(document), compresslevel=6, mtime=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--pilot-ordinal", type=int, required=True, help="One matched PMID original from the local handoff")
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    originals = read_json(args.root, LPSN)["originals"]
    citations = read_json(args.root, BACDIVE)["rows"]
    pmids = index_pmids(citations)
    pilot = report([r for r in originals if r["ordinal"] == args.pilot_ordinal], citations, pmids)
    require(len(pilot["originals"]) == 1, "Expected one physical PMID pilot")
    sample = pilot["originals"][0]
    require(sample["route"] == "matched_med_pair" and len(sample["bindings"]) == 1,
            "Pilot must resolve from a PMID to exactly one matched MED key")
    output = compressed(pilot)
    if args.verified_pilot:
        confirm_saved_pilot(args.verified_pilot, output)
        full = report(originals, citations, pmids)
        counts = full["summary"]["by_route"]
        require(len(originals) == len({r["ordinal"] for r in originals}) == 95530, "Different LPSN population")
        require(counts["literal_doi"] == 19954 and counts["no_literal_doi_match"] == 45688,
                "Original DOI-overlap counts differ from the independent #658 release census")
        require([r for r in full["originals"] if r["ordinal"] == args.pilot_ordinal] == [sample], "Full/pilot mismatch")
        output = compressed(full)
    publish(args.out, output, allow_identical=True)


if __name__ == "__main__":
    main()
