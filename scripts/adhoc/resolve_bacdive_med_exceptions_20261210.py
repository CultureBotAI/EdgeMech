"""Recheck the 26 identifier exceptions from EdgeMech #670, 2026-12-10.

Inputs: frozen MED table and public citation metadata. Output: distinct source and
index identifiers, with per-request byte hashes. No paper contents or ratings.
"""

import argparse
import gzip
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from catalog_bacdive_dois_20261209 import ASCII_LOWER
from check_bacdive_pubmed_identities_20261210 import ENDPOINT, sha
from prepare_bacdive_citation_20261208 import save_once

FULL = "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da"
NCBI = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
CROSSREF = "https://api.crossref.org/works"


def pubmed_summary(payload, pmid):
    result = payload["result"]
    if result["uids"] != [pmid] or set(result) != {"uids", pmid}:
        raise ValueError("Summary response is for a different PMID")
    item = result[pmid]
    if item.get("uid") != pmid:
        raise ValueError("Unexpected PubMed summary identifier")
    if item.get("error") == "cannot get document summary":
        return {"reported_error": item["error"]}
    if "error" in item:
        raise ValueError("Unexpected PubMed error, preserve the raw pair for a retry")
    return {
        "doi": [value["value"] for value in item["articleids"] if value["idtype"] == "doi"],
        "record_status": item.get("recordstatus"),
        "pub_status": item.get("pubstatus"),
    }


def doi_records(payload, query, doi):
    rows = payload["resultList"]["result"]
    requested = payload["request"]
    if (
        requested["queryString"] != query
        or requested.get("resultType") not in {"lite", "LITE"}
        or requested.get("cursorMark") != "*"
        or type(requested.get("pageSize")) is not int or requested["pageSize"] != 100
        or requested.get("sort") != "" or requested.get("synonym") is not False
        or type(payload["hitCount"]) is not int
        or not isinstance(rows, list)
        or len(rows) != payload["hitCount"]
    ):
        raise ValueError("Incomplete or different Europe PMC DOI query")
    results = []
    for row in rows:
        if row.get("doi", "").translate(ASCII_LOWER) != doi:
            raise ValueError("Provider returned a different DOI")
        if row["source"] == "MED" and row.get("pmid") != row["id"]:
            raise ValueError("Conflicting identifiers in MED record")
        results.append({key: row.get(key) for key in ("source", "id", "doi", "pmid", "pmcid")})
    return results


def registered_work(payload, doi):
    message = payload["message"]
    items = message["items"]
    total = message["total-results"]
    if (
        payload["status"] != "ok" or payload["message-type"] != "work-list"
        or type(total) is not int or total not in (0, 1)
        or not isinstance(items, list) or len(items) != total
    ):
        raise ValueError("Invalid DOI registry response")
    if not items:
        return None
    item = items[0]
    if item["DOI"].translate(ASCII_LOWER) != doi:
        raise ValueError("Registry returned a different DOI")
    return {"doi": item["DOI"], "type": item["type"], "published": item.get("published")}


def acquisition_ids(row, summary, doi_hits):
    """The raw DOI is the lookup key; only a corroborated PMID may substitute."""
    doi, pmid = row["raw_doi"], row["raw_pmid"]
    reported_dois = {d.translate(ASCII_LOWER) for d in summary.get("doi", [])}
    original_indexed = row.get("indexed_doi")
    if original_indexed:
        reported_dois.add(original_indexed.translate(ASCII_LOWER))
    matches = any(hit["source"] == "MED" and hit["pmid"] == pmid for hit in doi_hits)
    verified = reported_dois == {doi} or (not reported_dois and matches)
    return {"doi": doi, "interchangeable_pmid": pmid if verified else None}


def record(cache, endpoint, params, parse, online):
    url = endpoint + "?" + urlencode(params)
    path = cache / (sha(url.encode()) + ".json")
    if path.exists() or not online:
        data = path.read_bytes()
        value = parse(json.loads(data))
    else:
        with urlopen(url, timeout=60) as response:
            data = response.read()
        value = parse(json.loads(data))
        save_once(path, data)
        time.sleep(0.4)
    return {"url": url, "sha256": sha(data), "result": value}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("table", "cache", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--only-pmid")
    parser.add_argument("--online", action="store_true", help="Fetch missing metadata once")
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    raw = args.table.read_bytes()
    if sha(raw) != FULL:
        raise ValueError("Expected the frozen full #670 table")
    rows = [row for row in json.loads(gzip.decompress(raw))["pairs"] if row["status"] != "DOI_MATCH"]
    if args.only_pmid:
        rows = [row for row in rows if row["raw_pmid"] == args.only_pmid]
        if len(rows) != 1:
            raise ValueError("Expected one selected exception")
    if args.plan:
        print(f"{len(rows)} source pairs, three bibliographic metadata lookups per pair")
        return
    out = []
    for row in rows:
        pmid, doi = row["raw_pmid"], row["raw_doi"]
        summary = record(
            args.cache, NCBI, {"db": "pubmed", "id": pmid, "retmode": "json"},
            lambda payload, pmid=pmid: pubmed_summary(payload, pmid), args.online,
        )
        query = f'DOI:"{doi}"'
        matches = record(
            args.cache, ENDPOINT,
            {"query": query, "resultType": "lite", "format": "json", "pageSize": 100},
            lambda payload, query=query, doi=doi: doi_records(payload, query, doi), args.online,
        )
        registry = record(
            args.cache, CROSSREF,
            {"filter": "doi:" + doi, "rows": 1, "select": "DOI,type,published"},
            lambda payload, doi=doi: registered_work(payload, doi), args.online,
        )
        out.append({
            "original": row, "pubmed_by_raw_pmid": summary, "epmc_by_raw_doi": matches,
            "registry_by_raw_doi": registry,
            "acquisition_identifiers": acquisition_ids(row, summary["result"], matches["result"]),
        })
    result = {"table_sha256": FULL, "rows": out, "scientific_reviews_added": 0}
    save_once(args.output, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    main()
