"""Compare #522 BacDive DOI–PMID pairs to Europe PMC MED metadata (#321, 2026-12-10).

Inputs: the pinned same-item roster and public MED search results. Outputs: private
per-batch responses and an offline-replayable table of reported identifier pairs.
"""

import argparse
import gzip
import hashlib
import json
import os
import tempfile
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from catalog_bacdive_dois_20261209 import ASCII_LOWER

ENDPOINT = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
ROSTER_SHA = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save_once(path, data):
    """Install complete bytes only; permit retries that reproduce an existing file."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            try:
                os.link(tmp, path)
            except FileExistsError:
                if path.read_bytes() != data:
                    raise ValueError(f"Output already exists with different bytes: {path}")
        finally:
            tmp.unlink(missing_ok=True)


def search_query(pmids):
    return "SRC:MED AND (" + " OR ".join("EXT_ID:" + pmid for pmid in pmids) + ")"


def parse(response, pmids):
    requested = set(pmids)
    if response.get("request", {}).get("queryString") != search_query(pmids):
        raise ValueError("Response query differs from requested PMIDs")
    items = response["resultList"]["result"]
    hits = response["hitCount"]
    if type(hits) is not int or not isinstance(items, list) or hits != len(items):
        raise ValueError("Incomplete Europe PMC result page")
    by_id = {}
    for item in items:
        pmid = item["id"]
        if item["source"] != "MED" or pmid not in requested or pmid in by_id:
            raise ValueError("Unexpected source, PMID or duplicate")
        if item.get("pmid") != pmid:
            raise ValueError("MED record PMID and primary ID differ")
        by_id[pmid] = item
    return by_id


def get_page(cache_dir, pmids, offline):
    query = search_query(pmids)
    path = cache_dir / (sha(query.encode()) + ".json")
    if path.exists() or offline:
        data = path.read_bytes()
        return parse(json.loads(data), pmids), sha(data)
    params = {"query": query, "format": "json", "resultType": "lite", "pageSize": len(pmids)}
    with urlopen(ENDPOINT + "?" + urlencode(params), timeout=60) as response:
        data = response.read()
    records = parse(json.loads(data), pmids)
    save_once(path, data)
    time.sleep(0.35)
    return records, sha(data)


def compare(doi, pmid, item):
    if item is None:
        return {"raw_doi": doi, "raw_pmid": pmid, "status": "PMID_NOT_RETURNED"}
    indexed = item.get("doi")
    if indexed is not None and not isinstance(indexed, str):
        raise ValueError("Unexpected Europe PMC DOI type")
    status = "INDEXED_DOI_ABSENT"
    if indexed and indexed.strip():
        status = "DOI_MATCH" if indexed.strip().translate(ASCII_LOWER) == doi else "DOI_DIFFERS"
    return {
        "raw_doi": doi,
        "raw_pmid": pmid,
        "status": status,
        "indexed_doi": indexed,
        "indexed_pmcid": item.get("pmcid"),
        "indexed_publication_type": item.get("pubType"),
        "index_reports_open_access": item.get("isOpenAccess"),
        "index_reports_in_pmc": item.get("inPMC"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only-pmid")
    parser.add_argument("--first-batch", action="store_true")
    parser.add_argument(
        "--batch-size", type=int, default=128, choices=range(1, 201), metavar="1–200"
    )
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    raw = args.roster.read_bytes()
    if sha(raw) != ROSTER_SHA:
        raise ValueError("Expected the verified #522 full roster")
    roster = json.loads(gzip.decompress(raw))["doi_keys"]
    by_pmid = {}
    for doi, entry in roster.items():
        for pmid in entry["same_item_pmids"]:
            if not pmid.isascii() or not pmid.isdecimal() or pmid != str(int(pmid)):
                raise ValueError("Unexpected source PMID")
            by_pmid.setdefault(pmid, []).append(doi)
    pmids = sorted(by_pmid, key=int)
    if args.only_pmid is not None:
        if args.only_pmid not in by_pmid:
            raise ValueError("PMID is outside the source roster")
        pmids = [args.only_pmid]
    if args.first_batch:
        pmids = pmids[: args.batch_size]
    if args.plan:
        print(json.dumps({"pmids": len(pmids), "batches": (len(pmids) - 1) // args.batch_size + 1}))
        return
    args.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    pages = []
    pairs = []
    for start in range(0, len(pmids), args.batch_size):
        group = pmids[start : start + args.batch_size]
        records, digest = get_page(args.cache, group, args.offline)
        pages.append({"query_sha256": sha(search_query(group).encode()), "response_sha256": digest})
        for pmid in group:
            pairs.extend(compare(doi, pmid, records.get(pmid)) for doi in sorted(by_pmid[pmid]))
    result = {
        "endpoint": ENDPOINT,
        "roster_sha256": ROSTER_SHA,
        "batch_size": args.batch_size,
        "pages": pages,
        "distinct_raw_keys": len({pair["raw_doi"] for pair in pairs}),
        "counts_by_pair": dict(Counter(pair["status"] for pair in pairs)),
        "pairs": pairs,
    }
    data = json.dumps(result, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    save_once(args.output, gzip.compress(data, mtime=0))
    print(json.dumps({"pairs": len(pairs), "counts": result["counts_by_pair"]}, sort_keys=True))


if __name__ == "__main__":
    main()
