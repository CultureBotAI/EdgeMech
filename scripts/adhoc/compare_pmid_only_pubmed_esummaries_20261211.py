"""Compare native PMIDs lacking a MED DOI with typed PubMed ESummary identifiers.

2026-12-11, EdgeMech #321. Inputs are pinned local identifier reports and saved
ESummary responses. An explicit fetch flag permits anonymous PubMed ESummary
requests. Save the cohort, control, result and source-only archive privately.
"""

import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from archive_epmc_lite_identity_responses_20261211 import save_response_zip
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import ASCII_LOWER
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ENDPOINT = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
MED = ("bacdive-pmid-only-med-identity-20261211/full.json",
       "d1eadec68862f861bb81acd46227a420d3e84f06e4ebad094f47f07af3a4f8b2")
INVENTORY = ("pmid-only-393-m1-library-20261211/RETAINED-SOURCE-INVENTORY.md",
             "6076909cbf831a6a417961e126225a494130c26895c6579723bb5ed1021067e7")
CONTROL = ("rhea-10749-nine-pmid-20261211/ncbi-pilot.json",
           "a60f4baaa150852b796c410bbcca8ec04aab2251504225d7c7ad84deb8961f4c")
POSITIVE = "3151019"
NATIVE_ITEMS = "6bdb20085dac1d41e56597451589bdbd24e27739f8eb94f0545da36157286be6"
EXPECTED_DOI = "10.1002/prot.340040406"
DOI = re.compile(r"10\.[0-9]{4,9}/\S+")


class ProviderPageError(ValueError):
    """The provider marked the page itself as an error."""


def identifier_row(item, pmid):
    if not isinstance(item, dict) or item.get("uid") != pmid:
        return {"status": "uid_mismatch"}
    if "error" in item:
        return {"status": "provider_item_error", "error": item["error"]}
    identifiers = item.get("articleids")
    if not isinstance(identifiers, list) or not all(
        isinstance(v, dict) and isinstance(v.get("idtype"), str) for v in identifiers
    ):
        return {"status": "malformed_articleids"}
    native = [v.get("value") for v in identifiers if v["idtype"] == "pubmed"]
    if native != [pmid]:
        return {"status": "pubmed_articleid_mismatch", "pubmed_articleids": native}
    raw = [v.get("value") for v in identifiers if v["idtype"] == "doi"]
    keys = sorted({v.strip().translate(ASCII_LOWER) for v in raw
                   if isinstance(v, str) and DOI.fullmatch(v.strip())})
    malformed = any(not isinstance(v, str) or not DOI.fullmatch(v.strip()) for v in raw)
    status = "no_typed_doi"
    if malformed:
        status = "malformed_typed_doi"
    elif len(keys) > 1:
        status = "conflicting_typed_dois"
    elif keys:
        status = "one_typed_doi"
    return {"status": status, "uid": pmid, "pubmed_articleid": pmid,
            "doi_articleids": raw, "normalized_dois": keys}


def project_page(data, group):
    page = json.loads(data)
    require(isinstance(page, dict), "Expected a provider response object")
    if any(key.lower() in {"error", "errorlist"} for key in page):
        raise ProviderPageError("PubMed ESummary flagged this response as a page-level error")
    require(page["header"]["type"] == "esummary" and page["header"]["version"] == "0.3",
            "Unexpected ESummary response format")
    result = page["result"]
    ids = result["uids"]
    require(isinstance(ids, list) and all(isinstance(i, str) for i in ids)
            and len(ids) == len(set(ids)) and set(ids) <= set(group)
            and set(result) == {"uids", *ids}, "Unexpected ESummary response membership")
    return {pmid: identifier_row(result[pmid], pmid) if pmid in result
            else {"status": "not_returned"} for pmid in group}


def cohort(root):
    report = json.loads(checked_file(root / MED[0], MED[1]))
    require(report["source_items_sha256"] == NATIVE_ITEMS and len(report["by_pmid"]) == 1478,
            "Different native identifier provenance or MED cohort")
    checked_file(root / INVENTORY[0], INVENTORY[1])
    positive = project_page(checked_file(root / CONTROL[0], CONTROL[1]), [POSITIVE])[POSITIVE]
    require(positive["status"] == "one_typed_doi" and positive["normalized_dois"] == [EXPECTED_DOI],
            "Retained positive control differs")
    targets = []
    for pmid, case in report["by_pmid"].items():
        if case["status"] == "med_without_reported_doi":
            observations = case["med_doi_by_response_sha256"]
            require(re.fullmatch(r"[1-9][0-9]*", pmid) and observations
                    and not case["normalized_reported_dois"] and not case["malformed_doi_response_sha256"]
                    and all(v is None or isinstance(v, str) and not v.strip() for v in observations.values()),
                    "Cohort member has a MED DOI observation")
            targets.append(pmid)
    require(len(targets) == 1085 and POSITIVE not in targets, "Unexpected target cohort")
    return sorted(targets, key=int)


def page_bytes(directory, group, fetch):
    url = ENDPOINT + "?" + urlencode({"db": "pubmed", "id": ",".join(group), "retmode": "json"})
    filename = digest(url.encode()) + ".json"
    raw_path = directory / filename
    note_path = directory / (filename + ".receipt")
    if note_path.exists():
        receipt = json.loads(note_path.read_bytes())
        require(set(receipt) == {"url", "requested", "file", "bytes", "sha256", "retrieved_utc"}
                and receipt["url"] == url and receipt["requested"] == group and receipt["file"] == filename,
                "Stored request differs")
        stamp = datetime.fromisoformat(receipt["retrieved_utc"])
        require(stamp.utcoffset() == timezone.utc.utcoffset(None), "Unexpected acquisition time")
        data = checked_file(raw_path, receipt["sha256"])
        require(type(receipt["bytes"]) is int and len(data) == receipt["bytes"], "Response size differs")
    else:
        require(fetch and not raw_path.exists(), "Missing request receipt or unbound response")
        with urlopen(url, timeout=60) as answer:
            require(answer.status == 200 and answer.geturl() == url, "Unexpected ESummary transport")
            data = answer.read()
        receipt = {"url": url, "requested": group, "file": filename, "bytes": len(data),
                   "sha256": digest(data), "retrieved_utc": datetime.now(timezone.utc).isoformat()}
        publish(raw_path, data)
        publish(note_path, encoded(receipt))
    return receipt, data, project_page(data, group)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("plan", "pilot", "full"), required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    targets = cohort(args.root)
    plan = encoded({"target_pmids": targets, "first_target": targets[0],
                    "off_cohort_control": POSITIVE, "expected_control_doi": EXPECTED_DOI,
                    "med_selection_status": "med_without_reported_doi",
                    "native_citation_items_sha256": NATIVE_ITEMS,
                    "med_report_sha256": MED[1], "retained_inventory_sha256": INVENTORY[1],
                    "positive_source_sha256": CONTROL[1]})
    if args.phase == "plan":
        publish(args.out / "plan.json", plan, allow_identical=True)
        return
    confirm_saved_pilot(args.out / "plan.json", plan)
    directory = args.out / "responses"
    directory.mkdir(mode=0o700, exist_ok=True)
    pilot_ids = [targets[0], POSITIVE]
    receipt, raw, observations = page_bytes(directory, pilot_ids, args.phase == "pilot" and args.fetch)
    positive = observations.pop(POSITIVE)
    require(positive.get("normalized_dois") == [EXPECTED_DOI] and positive["status"] == "one_typed_doi"
            and observations[targets[0]].get("pubmed_articleid") == targets[0],
            "First target or separately enrolled positive control failed")
    pilot = encoded({"plan_sha256": digest(plan), "receipt": receipt,
                     "target": observations, "off_cohort_positive": positive})
    if args.phase == "pilot":
        publish(args.out / "pilot.json", pilot, allow_identical=True)
        return
    confirm_saved_pilot(args.out / "pilot.json", pilot)
    receipts = [receipt]
    members = {"responses/" + receipt["file"]: raw}
    rows = {pmid: {**row, "response_sha256": receipt["sha256"]} for pmid, row in observations.items()}
    for i in range(1, len(targets), 100):
        group = targets[i:i + 100]
        if args.fetch:
            time.sleep(1)
        try:
            receipt, raw, observed = page_bytes(directory, group, args.fetch)
        except (KeyError, TypeError, ValueError, URLError, TimeoutError) as exc:
            checkpoint = encoded({"pilot_sha256": digest(pilot), "completed_pages": receipts,
                                  "completed_targets": rows, "failed_group": group,
                                  "failure": type(exc).__name__,
                                  "http_status": exc.code if isinstance(exc, HTTPError) else None,
                                  "later_groups_not_attempted": targets[i + len(group):]})
            publish(args.out / ("partial-" + digest(checkpoint) + ".json"), checkpoint,
                    allow_identical=True)
            raise
        receipts.append(receipt)
        members["responses/" + receipt["file"]] = raw
        rows.update({pmid: {**row, "response_sha256": receipt["sha256"]} for pmid, row in observed.items()})
    require(set(rows) == set(targets) and POSITIVE not in rows, "Different final cohort")
    result = encoded({"plan_sha256": digest(plan), "pilot_sha256": digest(pilot),
                      "pages": receipts, "by_pmid": rows,
                      "counts": dict(Counter(r["status"] for r in rows.values())),
                      "distinct_unambiguous_dois": sorted({r["normalized_dois"][0] for r in rows.values()
                                                          if r["status"] == "one_typed_doi"})})
    publish(args.out / "full.json", result, allow_identical=True)
    members["manifest.json"] = encoded({"pages": [{**r, "member": "responses/" + r["file"]} for r in receipts]})
    archive = save_response_zip(members, args.out / "ncbi-pubmed-esummary-responses.zip")
    print(json.dumps({"report_sha256": digest(result), "archive": archive}, sort_keys=True))


if __name__ == "__main__":
    main()
