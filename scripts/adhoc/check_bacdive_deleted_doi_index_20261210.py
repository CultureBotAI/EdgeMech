"""Check DOI-level summary availability for the fixed deleted-PMID exceptions.

Retain private bibliographic response receipts, raw-body and abstract hashes.
Use each literal DOI as the lookup key. December 2026 BacDive exception audit.
"""

import argparse
import json
import time
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from bacdive_exception_article_inventory_20261210 import abstract_digest, encoded, title_key
from bacdive_private_report_20261210 import publish
from bacdive_same_item_pmids_20261209 import items, pmid_fields
from catalog_bacdive_dois_20261209 import doi_literals
from measure_bacdive_exception_text_20261210 import ENROLLMENT
from verify_bacdive_citation_sidecars_20261208 import iter_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FIRST = "10.1094/pdis-08-20-1824-pdn"
API = "https://api.semanticscholar.org/graph/v1/paper/"


class LiveIndexResponseError(Exception):
    """A bounded receipt for a response that cannot supply bibliographic metadata."""

    def __init__(self, request, status, kind, observed):
        super().__init__(kind)
        self.details = {"request": request, "http_status": status, "error_type": kind,
                        "observed_bytes": len(observed), "observed_sha256": digest(observed)}


def raw_citations(path, targets):
    citations = {k: [] for k in targets}
    for index, record in iter_records(path):
        for role, locator, obj, fields in items(record, index):
            if role != "bibliography_doi":
                continue
            for field in fields:
                for _, _, _, doi in doi_literals(str(obj.get(field, ""))):
                    if doi not in citations:
                        continue
                    pmids, _ = pmid_fields(obj, locator)
                    citations[doi].append({"pointer": locator, "title": obj.get("title"), "pmids": sorted(pmids)})
    for doi, witnesses in citations.items():
        require(any(w["title"] and targets[doi] in w["pmids"] for w in witnesses),
                f"Missing same-item raw citation for {doi}")
    return citations


def compare(receipt, citations):
    matches = [w for w in citations if title_key(w["title"]) and title_key(w["title"]) == title_key(receipt["title"])]
    return {**receipt, "bibliography": citations, "raw_title_match": bool(matches)}


def lookup(doi, directory, online):
    address = API + "DOI:" + quote(doi, safe="/") + "?fields=title,externalIds,publicationDate,abstract"
    dest = directory / (digest(address.encode()) + ".json")
    if not dest.exists():
        require(online, "Missing offline DOI receipt")
        request = Request(address, headers={"User-Agent": "EdgeMech-Citation-Audit/1.0", "Accept": "application/json"})
        try:
            response = urlopen(request, timeout=40)
        except HTTPError as exc:
            response = exc
        with response:
            status = response.status
            try:
                raw = response.read()
            except IncompleteRead as exc:
                raise LiveIndexResponseError(address, status, "incomplete_response", exc.partial) from exc
        try:
            hit = json.loads(raw) if status == 200 else {}
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise LiveIndexResponseError(address, status, "invalid_json", raw) from exc
        if not isinstance(hit, dict) or not isinstance(hit.get("externalIds") or {}, dict) or not isinstance(
            hit.get("abstract") or "", str
        ):
            raise LiveIndexResponseError(address, status, "invalid_record_shape", raw)
        ids = hit.get("externalIds") or {}
        summary = hit.get("abstract") or ""
        receipt = dict(request=address, status=status, response_sha256=digest(raw),
                       response_bytes=len(raw), doi=ids.get("DOI"), reported_pmid=ids.get("PubMed"),
                       title=hit.get("title"), paper_id=hit.get("paperId"), publication_date=hit.get("publicationDate"),
                       abstract_characters=len(summary.strip()),
                       abstract_sha256=abstract_digest(summary))
        publish(dest, encoded(receipt))
    receipt = json.loads(dest.read_bytes())
    require(receipt["request"] == address, "Different DOI receipt")
    return {**receipt, "receipt_sha256": digest(dest.read_bytes()),
            "exact_doi": str(receipt["doi"]).lower() == doi}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("enrollment", "cache", "out", "raw"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    source = json.loads(checked_file(args.enrollment, ENROLLMENT))
    keys = {k: r["historical_pmid"] for k, r in source["rows"].items() if r.get("listed_deleted") is True}
    require(len(keys) == 24 and FIRST in keys, "Unexpected deleted-PMID cohort")
    selected = keys if args.verified_pilot else {FIRST: keys[FIRST]}
    citations = raw_citations(args.raw, selected)
    first = {FIRST: compare(lookup(FIRST, args.cache, args.online and not args.verified_pilot), citations[FIRST])}
    if args.verified_pilot:
        require(first == json.loads(args.verified_pilot.read_bytes()), "Pilot receipt differs")
        require(first[FIRST]["exact_doi"] and first[FIRST]["raw_title_match"] and first[FIRST]["abstract_sha256"],
                "A verified exact DOI and a substantive abstract are required before expansion")
        for doi in sorted(set(keys) - {FIRST}):
            if args.online:
                time.sleep(2)
            first[doi] = compare(lookup(doi, args.cache, args.online), citations[doi])
            if first[doi]["status"] in (401, 403, 429) or first[doi]["status"] >= 500:
                raise ValueError(f"Index declined request; receipt retained for {doi}")
    publish(args.out, encoded(first), allow_identical=True)


if __name__ == "__main__":
    main()
