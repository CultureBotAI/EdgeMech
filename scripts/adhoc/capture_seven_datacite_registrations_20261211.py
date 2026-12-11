"""Capture only the seven planned public DataCite GETs, one source record per call (#321, 2026-12-11)."""

import argparse
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from replay_seven_datacite_registrations_20261211 import read
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PLAN = "c127b4dcf8e31d24d95bf6a4ebe8acd4286ebde8d904c7cf8aa17fd7de5a3626"
METRICS = ('{"url":"%{url}","url_effective":"%{url_effective}","method":"%{method}",'
           '"num_redirects":%{num_redirects},"http_code":%{http_code},"size_download":%{size_download},'
           '"exitcode":%{exitcode},"content_type":"%{content_type}"}\n')


def timestamp():
    return (datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") + "\n").encode()


def collect(out, number):
    plan = json.loads(checked_file(out / "plan.json", PLAN))
    work = plan["works"][number]
    require(work["number"] == number and work["url"] == "https://api.datacite.org/dois/" + work["doi"],
            "Different planned URL")
    if number > 0:
        control, raw = read(out, plan["works"][0])
        pilot = encoded({"plan_sha256": PLAN, "rows": [control]})
        checked_file(out / "pilot.json", digest(pilot))
        with ZipFile(out / "pilot-source.zip") as archive:
            require(archive.namelist() == ["manifest.json", "responses/0.json"] and archive.read("manifest.json") == pilot
                    and archive.read("responses/0.json") == raw,
                    "Pilot archive differs")
        if number > 1:
            read(out, plan["works"][number - 1])
    capture_response(out, number, work["url"], "application/vnd.api+json")
    read(out, work)


def capture_response(out, number, url, media_type):
    """Save one caller-selected bibliographic response with its direct transfer receipt."""
    (out / "responses").mkdir(exist_ok=True, mode=0o700)
    publish(out / f"started-{number}.utc", timestamp())
    with (out / f"responses/{number}.json").open("xb") as body:
        with (out / f"transfer-{number}.json").open("xb") as receipt:
            # curl writes the raw HTTP body to stdout and the separate selected transfer fields to stderr.
            run = subprocess.run(["/usr/bin/curl", "--disable", "--silent", "--show-error", "--proto", "=https",
                                  "--max-time", "60", "--max-redirs", "0", "--header", "Accept: " + media_type,
                                  "--write-out", "%{stderr}" + METRICS, "--url", url],
                                 stdout=body, stderr=receipt, check=False)
    publish(out / f"ended-{number}.utc", timestamp())
    require(run.returncode == 0, "Registration request failed; captured transfer is retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("number", type=int, choices=range(7))
    args = parser.parse_args()
    collect(args.directory, args.number)
