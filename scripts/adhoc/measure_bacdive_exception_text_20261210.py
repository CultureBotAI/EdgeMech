"""Retrieve abstract fields for the fixed 99/26 citation exceptions, December 2026.

Read pinned offline evidence. Make anonymous serial DOI requests only for the
remaining works, keeping raw response pages private. Reopen the saved one-work
result before a larger run. Never retrieve a paper body or change the DOI.
"""

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bacdive_exception_article_inventory_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import ENDPOINT, checked_file, digest, require

ENROLLMENT = "ea3a848c0cb3ed7cab23c0b6788a388107d4dad05f3fba54631552fb8816c1c0"
CROSSREF = "https://api.crossref.org/works"
PILOT = "10.1007/s00284-020-01893-9"


def lookup_url(provider, keys):
    if provider == "crossref":
        params = {"filter": ",".join("doi:" + k for k in keys), "select": "DOI,type,abstract", "rows": len(keys)}
        return CROSSREF + "?" + urlencode(params)
    query = " OR ".join('DOI:"' + k + '"' for k in keys)
    return ENDPOINT + "?" + urlencode({"query": query, "resultType": "core", "format": "json", "pageSize": 250})


def observations(provider, page, keys):
    if provider == "crossref":
        require(page.get("status") == "ok" and page.get("message-type") == "work-list", "Crossref status")
        items = page["message"]["items"]
        require(page["message"]["total-results"] == len(items) == len(keys), "Incomplete Crossref page")
        selected = {i["DOI"].lower() for i in items}
        require(selected == set(keys), "Crossref DOI mismatch")
        return [(i["DOI"].lower(), i["type"], None, i.get("abstract")) for i in items]
    items = page["resultList"]["result"]
    query = " OR ".join('DOI:"' + k + '"' for k in keys)
    require(page["request"]["queryString"] == query, "Different CORE request")
    require(page["hitCount"] == len(items) and str(page["request"]["resultType"]).lower() == "core",
            "Incomplete CORE response")
    return [(i["doi"].lower(), i.get("source"), i.get("id"), i.get("abstractText"))
            for i in items if i.get("doi") and i["doi"].lower() in keys]


def read_page(provider, keys, cache, live):
    address = lookup_url(provider, keys)
    file = cache / (digest(address.encode()) + ".json")
    if file.exists():
        raw = file.read_bytes()
    else:
        require(live, f"Missing offline page {file.name}")
        request = Request(address, headers={"User-Agent": "EdgeMech-Citation-Audit/1.0", "Accept": "application/json"})
        with urlopen(request, timeout=60) as response:
            require(response.status == 200 and response.geturl().split("?")[0] == address.split("?")[0],
                    "Unexpected provider response")
            raw = response.read()
        observations(provider, json.loads(raw), keys)
        publish(file, raw)
    require(raw == file.read_bytes(), "Persisted page differs")
    return observations(provider, json.loads(raw), keys), {"request": address, "file": file.name,
                                                          "sha256": digest(raw), "keys": keys}


def run(provider, eligible, enrollment, cache, pilot, single, live):
    require(eligible and pilot in eligible, "Unenrolled or redundant pilot")
    keys = [pilot] if single else [pilot, *sorted(set(eligible) - {pilot})]
    batches = [[pilot]] + [keys[j:j + 8] for j in range(1, len(keys), 8)]
    output, pages = {}, []
    expected = {r["work"]: r["trusted_pmid"] for r in enrollment["rows"].values()}
    for batch in batches:
        data, pin = read_page(provider, batch, cache, live)
        pages.append(pin)
        for doi in batch:
            hits = []
            for key, source, identifier, text in data:
                if doi != key or (provider == "epmc" and source == "MED" and expected[doi]
                                  and identifier != expected[doi]):
                    continue
                raw_text = text.encode() if isinstance(text, str) and text.strip() else None
                hits.append(dict(source=source, identifier=identifier, abstract_characters=len(text) if raw_text else 0,
                                 abstract_sha256=digest(raw_text) if raw_text else None))
            output[doi] = {"matches": hits, "page_sha256": pin["sha256"]}
        if live and len(batches) > 1 and batch != batches[-1]:
            time.sleep(1)
    return {"provider": provider, "scope": "single" if single else "full", "pilot": pilot, "rows": output,
            "pages": pages, "enrollment_sha256": ENROLLMENT, "scientific_assessments_added": 0}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("enrollment", "cache", "out"):
        cli.add_argument("--" + key, required=True, type=Path)
    cli.add_argument("--provider", required=True, choices=("crossref", "epmc"))
    cli.add_argument("--pilot", default=PILOT)
    cli.add_argument("--verified-pilot", type=Path)
    cli.add_argument("--crossref-full", type=Path)
    cli.add_argument("--crossref-sha256")
    cli.add_argument("--online", action="store_true")
    args = cli.parse_args()
    enrollment = json.loads(checked_file(args.enrollment, ENROLLMENT))
    eligible = {r["work"] for r in enrollment["rows"].values() if not r["already_has_text"]}
    if args.provider == "epmc":
        cross = json.loads(checked_file(args.crossref_full, args.crossref_sha256))
        require(cross["scope"] == "full" and cross["provider"] == "crossref" and
                cross["enrollment_sha256"] == ENROLLMENT and set(cross["rows"]) == eligible, "Incomplete prior lookup")
        # The prior DOI-specific LITE source returned zero records for 25 historical exceptions.
        eligible -= {r["work"] for r in enrollment["rows"].values() if r.get("prior_doi_index") == []}
        eligible -= {k for k, row in cross["rows"].items() if any(m["abstract_sha256"] for m in row["matches"])}
    if args.verified_pilot:
        original = json.loads(args.verified_pilot.read_bytes())
        expected = run(args.provider, eligible, enrollment, args.cache, args.pilot, True, False)
        require(original == expected, "The saved real pilot differs")
    result = run(args.provider, eligible, enrollment, args.cache, args.pilot, not args.verified_pilot, args.online)
    if args.verified_pilot:
        require(result["rows"][args.pilot] == original["rows"][args.pilot], "Final pilot mismatch")
    publish(args.out, encoded(result), allow_identical=True)
    print(json.dumps(Counter("abstract" if any(m["abstract_sha256"] for m in row["matches"]) else "no_abstract_retrieved"
                             for row in result["rows"].values())))


if __name__ == "__main__":
    main()
