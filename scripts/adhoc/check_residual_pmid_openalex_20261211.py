"""Check public OpenAlex work identifiers for residual native PMID citations (#321).

2026-12-11. Input is the pinned PubMed identifier report. Output is a private
per-PMID comparison and an archive of sparse public work metadata responses.
Use --fetch only for the individual pilot or the subsequent verified batch.
"""

import argparse
import base64
import json
import re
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

PREVIOUS = "0588096f066f658e2a9c365bb2492b38e6b8c75179bc2c473262106adc2e1ed3"
POSITIVE = "12630905"
CONTROL_DOI = "10.1042/ba20020077"
DOI_URL = re.compile(r"https://doi\.org/(10\.[0-9]{4,9}/\S+)", re.IGNORECASE | re.ASCII)
PMID_URL = re.compile(r"https?://pubmed\.ncbi\.nlm\.nih\.gov/([1-9][0-9]*)/?")


def cohort(previous):
    report = json.loads(checked_file(previous, PREVIOUS))
    ids = []
    for pmid, row in report["by_pmid"].items():
        if row["status"] == "no_typed_doi":
            require(pmid == row["uid"] == row["pubmed_articleid"] and not row["doi_articleids"]
                    and re.fullmatch(r"[1-9][0-9]*", pmid), "Unexpected residual identity")
            ids.append(pmid)
    require(len(ids) == 1083 and POSITIVE not in ids, "Residual cohort changed")
    return sorted(ids, key=int)


def request_url(ids):
    return "https://api.openalex.org/works?" + urlencode({
        "filter": "pmid:" + "|".join(ids), "select": "id,ids,doi,title,publication_year,biblio",
        "per_page": 100,
    })


def project(raw, requested):
    page = json.loads(raw)
    works = page["results"]
    require("error" not in page and isinstance(works, list) and type(page["meta"]["count"]) is int
            and page["meta"]["count"] == len(works), "Incomplete result page")
    by_pmid = {pmid: [] for pmid in requested}
    seen = set()
    for index, work in enumerate(works):
        ids = work["ids"]
        match = PMID_URL.fullmatch(ids.get("pmid") or "")
        require(match and match[1] in by_pmid, "Unexpected returned PMID")
        ident = work["id"]
        require(ident == ids.get("openalex") and re.fullmatch(r"https://openalex\.org/W[0-9]+", ident)
                and ident not in seen, "Work identity differs or repeats")
        seen.add(ident)
        raw_doi = work["doi"]
        typed_doi = ids.get("doi")
        parsed = DOI_URL.fullmatch(raw_doi) if isinstance(raw_doi, str) else None
        doi = parsed[1].translate(ASCII_LOWER) if parsed and typed_doi == raw_doi else None
        by_pmid[match[1]].append({"work": ident, "result_index": index, "doi": doi,
                                  "work_doi": raw_doi, "typed_doi": typed_doi})
    output = {}
    for pmid, matches in by_pmid.items():
        status = "not_returned"
        if len(matches) > 1:
            status = "multiple_works"
        elif matches:
            row = matches[0]
            if row["doi"]:
                status = "same_work_doi"
            elif row["typed_doi"] is None and row["work_doi"] is None:
                status = "no_doi"
            else:
                status = "inconsistent_or_unparsed_doi"
        output[pmid] = {"status": status, "matches": matches}
    return output


def get_page(directory, ids, fetch):
    url = request_url(ids)
    path = directory / (digest(url.encode()) + ".json")
    if not path.exists():
        require(fetch, "No saved response for this request")
        with urlopen(url, timeout=45) as response:
            require(response.status == 200 and response.geturl() == url, "Unexpected transport")
            raw = response.read()
        record = {"url": url, "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                  "sha256": digest(raw), "body_b64": base64.b64encode(raw).decode("ascii")}
        publish(path, encoded(record), allow_identical=True)
    record = json.loads(path.read_bytes())
    require(set(record) == {"url", "retrieved_utc", "sha256", "body_b64"},
            "Unexpected cached response fields")
    raw = base64.b64decode(record.pop("body_b64"), validate=True)
    require(record["url"] == url and record["sha256"] == digest(raw), "Saved response differs")
    require(datetime.fromisoformat(record["retrieved_utc"]).utcoffset() == timezone.utc.utcoffset(None),
            "Expected a UTC source timestamp")
    return {**record, "requested": ids}, raw, project(raw, ids)


def observe_work_ids(seen, projected):
    for row in projected.values():
        for match in row["matches"]:
            ident = match["work"]
            require(ident not in seen, "Work ID appears on multiple request pages")
            seen.add(ident)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=["plan", "pilot", "full"], required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    ids = cohort(args.previous)
    groups = [[ids[0], POSITIVE], *[ids[i:i + 75] for i in range(1, len(ids), 75)]]
    plan = encoded({"previous": PREVIOUS, "target_count": len(ids), "requested": groups,
                    "positive_control": POSITIVE, "expected_control_doi": CONTROL_DOI})
    if args.phase == "plan":
        publish(args.out / "plan.json", plan, allow_identical=True)
        return
    confirm_saved_pilot(args.out / "plan.json", plan)
    cache = args.out / "responses"
    cache.mkdir(mode=0o700, exist_ok=True)
    receipt, raw, projected = get_page(cache, groups[0], args.phase == "pilot" and args.fetch)
    seen_works = set()
    observe_work_ids(seen_works, projected)
    control = projected.pop(POSITIVE)
    require(control["status"] == "same_work_doi" and control["matches"][0]["doi"] == CONTROL_DOI,
            "Off-cohort positive DOI control failed")
    pilot = encoded({"plan_sha256": digest(plan), "receipt": receipt, "target": projected,
                     "control": control})
    if args.phase == "pilot":
        publish(args.out / "pilot.json", pilot, allow_identical=True)
        return
    confirm_saved_pilot(args.out / "pilot.json", pilot)
    pages = [receipt]
    members = {"responses/" + receipt["sha256"] + ".json": raw}
    results = {pmid: {**row, "page": 0} for pmid, row in projected.items()}
    for number, group in enumerate(groups[1:], start=1):
        if args.fetch:
            time.sleep(1)
        receipt, raw, projected = get_page(cache, group, args.fetch)
        observe_work_ids(seen_works, projected)
        pages.append(receipt)
        members["responses/" + receipt["sha256"] + ".json"] = raw
        results.update({pmid: {**row, "page": number} for pmid, row in projected.items()})
    require(set(results) == set(ids), "Unexpected final cohort")
    report = encoded({"plan_sha256": digest(plan), "pilot_sha256": digest(pilot),
                      "counts": dict(Counter(row["status"] for row in results.values())),
                      "by_pmid": results, "pages": pages})
    publish(args.out / "full.json", report, allow_identical=True)
    members["manifest.json"] = encoded({"pages": pages})
    save_response_zip(members, args.out / "openalex-work-identifiers.zip")


if __name__ == "__main__":
    main()
