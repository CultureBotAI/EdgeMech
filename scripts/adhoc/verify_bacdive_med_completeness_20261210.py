"""Independently reconcile the retained #670 MED table with #522 and cached pages.

Inputs are local only. Emit aggregate completeness counts and provenance hashes.
Run one known PMID and reopen its result before using the complete source roster.
"""

import argparse
import gzip
import hashlib
import json
import re
import string
from collections import Counter, defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once

ROSTER_SHA = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"
ENDPOINT = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
FIELDS = {"indexed_doi": "doi", "indexed_pmcid": "pmcid", "indexed_publication_type": "pubType",
          "index_reports_open_access": "isOpenAccess", "index_reports_in_pmc": "inPMC"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def checked_file(path, expected):
    blob = path.read_bytes()
    require(digest(blob) == expected, "File content differs from the enrolled digest")
    return blob


def expected_pair(doi, pmid, member):
    expected = {"raw_doi": doi, "raw_pmid": pmid}
    if member is None:
        return {**expected, "status": "PMID_NOT_RETURNED"}
    for output, source in FIELDS.items():
        value = member.get(source)
        require(value is None or isinstance(value, str), "Unexpected nested provider metadata")
        expected[output] = value
    observed = (expected["indexed_doi"] or "").strip().translate(LOWER)
    status = "INDEXED_DOI_ABSENT"
    if observed:
        status = "DOI_MATCH" if observed == doi else "DOI_DIFFERS"
    return {**expected, "status": status}


def check(roster, table, cache, single=None, *, first_page=False):
    sources = defaultdict(set)
    for doi, entry in roster["doi_keys"].items():
        for pmid in entry["same_item_pmids"]:
            require(re.fullmatch(r"[1-9][0-9]*", pmid), "Invalid source PMID")
            if single is None or single == pmid:
                sources[pmid].add(doi)
    ids = sorted(sources, key=int)
    if first_page:
        ids = ids[:128]
        sources = {pmid: sources[pmid] for pmid in ids}
    require(ids and table["roster_sha256"] == ROSTER_SHA and table["endpoint"] == ENDPOINT,
            "Empty selection, changed source or wrong provider")
    require(type(table["batch_size"]) is int and table["batch_size"] == 128, "Expected the retained default acquisition")
    reported = table["counts_by_pair"]
    require(type(table["distinct_raw_keys"]) is int and isinstance(reported, dict)
            and all(type(n) is int and n > 0 for n in reported.values()), "Malformed integer counts")
    groups = [ids[i:i + 128] for i in range(0, len(ids), 128)]
    require(len(table["pages"]) == len(groups), "Missing or extra query page")
    recorded = {}
    for pair in table["pairs"]:
        key = pair["raw_pmid"], pair["raw_doi"]
        require(key not in recorded, "Duplicate DOI-PMID result")
        recorded[key] = pair
    statuses = Counter()
    found = missing = pmc = 0
    for ids_on_page, pins in zip(groups, table["pages"], strict=True):
        query = "SRC:MED AND (" + " OR ".join("EXT_ID:" + pmid for pmid in ids_on_page) + ")"
        key = digest(query.encode())
        require(pins["query_sha256"] == key, "Query does not cover the expected ordered PMID block")
        page = json.loads(checked_file(cache / (key + ".json"), pins["response_sha256"]))
        request = page["request"]
        require(request["queryString"] == query and request["resultType"] in ("LITE", "lite")
                and request["cursorMark"] == "*" and type(request["pageSize"]) is int
                and request["pageSize"] == len(ids_on_page), "Wrong provider request scope")
        observed = {}
        items = page["resultList"]["result"]
        require(isinstance(items, list), "Provider results must be a JSON array")
        for item in items:
            pmid = item["id"]
            require(item["source"] == "MED" and item["pmid"] == pmid
                    and pmid in ids_on_page and pmid not in observed, "Unexpected provider identity")
            observed[pmid] = item
        require(type(page["hitCount"]) is int and page["hitCount"] == len(observed), "Incomplete provider response")
        for pmid in ids_on_page:
            if pmid in observed:
                found += 1
                pmc += bool(observed[pmid].get("pmcid"))
            else:
                missing += 1
            for doi in sources[pmid]:
                row = expected_pair(doi, pmid, observed.get(pmid))
                require(recorded.pop((pmid, doi), None) == row, "Expected source pair or index fields differ")
                statuses[row["status"]] += 1
    distinct_keys = len(set().union(*sources.values()))
    require(not recorded and table["distinct_raw_keys"] == distinct_keys and reported == dict(statuses),
            "Unexpected pairs, distinct DOI count or category totals")
    return {"distinct_source_dois": distinct_keys, "distinct_requested_pmids": len(ids),
            "distinct_returned_pmids": found, "distinct_absent_pmids": missing, "distinct_pmids_with_pmcid": pmc,
            "unique_source_pairs": sum(statuses.values()), "counts_by_pair": dict(statuses), "verified_pages": len(groups)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "table", "cache", "output"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--table-sha256", required=True)
    subset = cli.add_mutually_exclusive_group()
    subset.add_argument("--only-pmid")
    subset.add_argument("--first-page", action="store_true", help="Verify the first 128 requested PMIDs")
    args = cli.parse_args()
    source = json.loads(gzip.decompress(checked_file(args.roster, ROSTER_SHA)))
    table = json.loads(gzip.decompress(checked_file(args.table, args.table_sha256)))
    counts = check(source, table, args.cache, args.only_pmid, first_page=args.first_page)
    out = {**counts, "roster_sha256": ROSTER_SHA, "table_sha256": args.table_sha256,
           "format": "bacdive-med-offline-completeness/v1", "scientific_assessments_added": 0}
    save_once(args.output, encoded(out))


if __name__ == "__main__":
    main()
