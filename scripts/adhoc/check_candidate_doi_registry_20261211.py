"""Fetch or replay Crossref registration metadata for BacDive-linked candidate DOIs.

2026-12-11, EdgeMech #321. Source is the pinned OpenAlex review of 1,083
PMIDs. Select missing DOI identifiers explicitly, check one real result, then
query the remaining groups. Save exact metadata pages and distinguish omissions
from returned registrations. This reader does not assign a DOI to an article.
"""

import argparse
import base64
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from archive_epmc_lite_identity_responses_20261211 import save_response_zip
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import ASCII_LOWER
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SOURCE = "1236c894074abde883d9ea6033fc79d2d0450f997beae01b7dc62fe2dd135d59"
FIELDS = ("DOI,type,title,original-title,container-title,publisher,ISSN,issued,published-print,"
          "published-online,volume,issue,page,article-number,relation")


def make_plan(source, selected, first):
    previous = json.loads(checked_file(source, SOURCE))
    pmids = {row["matches"][0]["doi"]: pmid for pmid, row in previous["by_pmid"].items()
             if row["status"] == "same_work_doi"}
    require(len(pmids) == 87, "Unexpected prior candidate cohort")
    require(selected and all(key in pmids and "," not in key for key in selected)
            and selected == sorted(set(selected)), "Invalid candidate selection")
    require(first in selected, "Pilot must be in the requested set")
    following = [key for key in selected if key != first]
    groups = [[first]] + [following[i:i + 12] for i in range(0, len(following), 12)]
    return {"source": SOURCE, "requested": groups, "pmids": pmids,
            "outside_selection": sorted(set(pmids) - set(selected)), "fields": FIELDS}


def request_url(group):
    return "https://api.crossref.org/works?" + urlencode({
        "filter": ",".join("doi:" + key for key in group), "select": FIELDS,
        "rows": len(group),
    })


def project(raw, group):
    page = json.loads(raw)
    require(page.get("status") == "ok" and page.get("message-type") == "work-list",
            "Unexpected Crossref response")
    message = page["message"]
    records = message["items"]
    require(isinstance(records, list) and type(message["total-results"]) is int
            and message["total-results"] == len(records), "Incomplete registration page")
    by_key = {}
    for i, record in enumerate(records):
        key = record["DOI"].translate(ASCII_LOWER)
        require(key in group and key not in by_key, "Unrequested or repeated DOI")
        require(isinstance(record.get("type"), str) and record["type"], "Missing work type")
        by_key[key] = {"state": "crossref_registered", "result_index": i, "record": record}
    return {key: by_key.get(key, {"state": "not_returned"}) for key in group}


def get_page(cache, group, fetch):
    url = request_url(group)
    path = cache / (digest(url.encode()) + ".json")
    if not path.exists():
        require(fetch, "Requested registration page is absent locally")
        with urlopen(url, timeout=45) as response:
            require(response.status == 200 and response.geturl() == url, "Unexpected transport")
            raw = response.read()
        project(raw, group)
        stored = {"url": url, "sha256": digest(raw), "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                  "body_b64": base64.b64encode(raw).decode("ascii")}
        publish(path, encoded(stored), allow_identical=True)
    stored = json.loads(path.read_bytes())
    require(set(stored) == {"url", "sha256", "retrieved_utc", "body_b64"}, "Unexpected source fields")
    raw = base64.b64decode(stored.pop("body_b64"), validate=True)
    require(stored["url"] == url and stored["sha256"] == digest(raw), "Source identity differs")
    require(datetime.fromisoformat(stored["retrieved_utc"]).utcoffset() == timezone.utc.utcoffset(None),
            "Expected UTC retrieval timestamp")
    return {**stored, "requested": group}, raw, project(raw, group)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--selected", type=Path, required=True)
    parser.add_argument("--first", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("plan", "pilot", "full"), required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    selected = args.selected.read_text(encoding="utf-8").splitlines()
    plan = make_plan(args.previous, selected, args.first)
    plan_bytes = encoded(plan)
    if args.phase == "plan":
        publish(args.out / "plan.json", plan_bytes, allow_identical=True)
        return
    confirm_saved_pilot(args.out / "plan.json", plan_bytes)
    cache = args.out / "responses"
    cache.mkdir(mode=0o700, exist_ok=True)
    groups = plan["requested"]
    receipt, raw, rows = get_page(cache, groups[0], args.fetch and args.phase == "pilot")
    require(rows[args.first]["state"] == "crossref_registered", "Positive pilot not returned")
    pilot = encoded({"plan_sha256": digest(plan_bytes), "receipt": receipt, "rows": rows})
    if args.phase == "pilot":
        publish(args.out / "pilot.json", pilot, allow_identical=True)
        return
    confirm_saved_pilot(args.out / "pilot.json", pilot)
    pages = [receipt]
    members = {"responses/" + receipt["sha256"] + ".json": raw}
    results = {key: {**row, "page": 0} for key, row in rows.items()}
    for i, group in enumerate(groups[1:], start=1):
        if args.fetch:
            time.sleep(2)
        receipt, raw, rows = get_page(cache, group, args.fetch)
        pages.append(receipt)
        members["responses/" + receipt["sha256"] + ".json"] = raw
        results.update({key: {**row, "page": i} for key, row in rows.items()})
    require(set(results) == set(selected), "Final selection differs")
    counts = Counter(row["state"] for row in results.values())
    report = {"plan_sha256": digest(plan_bytes), "pilot_sha256": digest(pilot), "pages": pages,
              "counts": dict(counts), "by_doi": results, "outside_selection": plan["outside_selection"]}
    publish(args.out / "full.json", encoded(report), allow_identical=True)
    members["manifest.json"] = encoded({"pages": pages})
    save_response_zip(members, args.out / "crossref-registration-responses.zip")


if __name__ == "__main__":
    main()
