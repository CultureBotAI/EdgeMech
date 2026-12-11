"""Prepare local receipts and archive seven DOI Foundation responses, #321, 2026-12-11.

Inputs are a pinned plan, response bodies, curl write-out records and UTC end
times. The archive contains only the response bodies and a request manifest.
"""

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from archive_epmc_lite_identity_responses_20261211 import save_response_zip
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from replay_residual_doi_registration_agencies_20261211 import PILOT, read_rows
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PLAN = "8b9724bcbe3e72dbd98e97b90bf4222f3649c4e58cf501925764096b3aef22e1"


def utc(path):
    value = path.read_text().strip()
    parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    require(parsed.strftime("%Y-%m-%dT%H:%M:%SZ") == value, "Expected canonical UTC")
    return value


def direct_transfer(directory, index, path, url, statuses):
    """Reopen a retained direct curl transfer and its UTC interval."""
    body = (directory / path).read_bytes()
    transfer = json.loads((directory / f"transfer-{index}.json").read_bytes())
    require(transfer["url"] == transfer["url_effective"] == url and transfer["method"] == "GET"
            and type(transfer["num_redirects"]) is int and transfer["num_redirects"] == 0
            and type(transfer["http_code"]) is int and transfer["http_code"] in statuses
            and type(transfer["size_download"]) is int and transfer["size_download"] == len(body)
            and transfer["exitcode"] == 0 and type(transfer["exitcode"]) is int,
            "Transfer receipt does not match the planned URL and saved response")
    started = utc(directory / f"started-{index}.utc")
    ended = utc(directory / f"ended-{index}.utc")
    require(started <= ended, "Response ended before request start")
    receipt = {"url": url, "path": path, "sha256": digest(body), "bytes": len(body),
               "started_at": started, "retrieved_at": ended}
    return receipt, body, transfer


def read_page(directory, page):
    index = page["page"]
    receipt, body, _ = direct_transfer(directory, index, f"responses/{index}.json",
                                       page["url"], {200})
    rows = read_rows(body, page["requested"])
    if index == 0:
        require(rows[PILOT]["state"] == "agency_returned", "Positive control lacks an agency")
    receipt["requested"] = page["requested"]
    return receipt, body, rows


def run(phase, directory):
    pages = json.loads(checked_file(directory / "plan.json", PLAN))["pages"]
    first, first_body, first_rows = read_page(directory, pages[0])
    pilot = encoded({"pages": [first]})
    if phase == "pilot":
        publish(directory / "pilot-receipts.json", pilot, allow_identical=True)
        return
    require((directory / "pilot-receipts.json").read_bytes() == pilot,
            "Saved pilot receipt differs")
    saved_control = (directory / "pilot.json").read_bytes()
    require(saved_control == encoded({"plan_sha256": PLAN, "page": {
            **pages[0], "sha256": first["sha256"], "by_doi": first_rows}}),
            "Offline pilot replay differs from source")
    receipts = [first]
    members = {first["path"]: first_body}
    source_rows = [first_rows]
    for page in pages[1:]:
        entry, body, rows = read_page(directory, page)
        require(entry["started_at"] >= receipts[-1]["retrieved_at"], "Requests are out of order")
        receipts.append(entry)
        members[entry["path"]] = body
        source_rows.append(rows)
    manifest = encoded({"pages": receipts})
    if phase == "full":
        publish(directory / "full-receipts.json", manifest, allow_identical=True)
        return
    require((directory / "full-receipts.json").read_bytes() == manifest,
            "Saved response manifest differs")
    by_doi = {doi: {**row, "page": number, "response_sha256": receipts[number]["sha256"]}
              for number, rows in enumerate(source_rows) for doi, row in rows.items()}
    expected = {"schema": "finite-doi-ra-replay/v1", "plan_sha256": PLAN,
                "receipts_sha256": digest(manifest), "pilot_sha256": digest(saved_control),
                "by_doi": by_doi, "states": dict(Counter(r["state"] for r in by_doi.values())),
                "registration_agencies": dict(Counter(r["agency"] for r in by_doi.values()
                                                      if r["state"] == "agency_returned"))}
    require((directory / "full.json").read_bytes() == encoded(expected),
            "Offline full replay differs from the seven source responses")
    members["manifest.json"] = manifest
    save_response_zip(members, directory / "doi-ra-responses.zip")
    provenance = {"provider": "DOI Foundation", "dataset": "DOI registration agency lookup",
                  "dataset_version": "", "retrieved_at": max(r["retrieved_at"] for r in receipts),
                  "source_modified_at": None, "request": {"method": "GET", "parameters": {
                      "format": "json", "query": "Registration agencies for 42 DOI names"},
                      "body_sha256": None, "summary": "Seven anonymous DOI Foundation Which RA requests. "
                      "The archive manifest gives the exact URLs, response digests and retrieval times."}}
    publish(directory / "SOURCE-PROVENANCE.json", encoded(provenance), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full", "archive"))
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    run(args.phase, args.directory)
