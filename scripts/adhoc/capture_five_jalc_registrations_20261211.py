"""Capture one of five planned JaLC metadata responses (#321, 2026-12-11).

The operator verifies the stock disposition and positive source archive before
selecting the remaining public DOI requests.
"""

import argparse
import json
from pathlib import Path

from capture_seven_datacite_registrations_20261211 import capture_response
from plan_five_jalc_identities_20261211 import CONTROL, ENDPOINT, canonical_url
from replay_five_jalc_registrations_20261211 import PLAN, read, verified_control
from verify_bacdive_med_completeness_20261210 import checked_file, require


def collect(directory, number):
    works = json.loads(checked_file(directory / "plan.json", PLAN))["works"]
    work = works[number]
    require(work["number"] == number and work["url"] == canonical_url(work["doi"]) and works[0]["doi"] == CONTROL,
            "Different planned JaLC URL")
    if number:
        verified_control(directory, works[0])
        if number > 1:
            read(directory, works[number - 1])
    capture_response(directory, number, work["url"], "application/json")
    read(directory, work)


def routing_control(directory, number):
    require(number == 0, "The unencoded endpoint is only used for the routing control")
    plan = json.loads(checked_file(directory / "plan.json", "a0ec7df44bcab42139863cb6a4d702b7fd49df41848dce60c636aa8a768575b0"))
    work = plan["works"][number]
    require(work["doi"] == CONTROL and work["url"] == ENDPOINT + CONTROL, "Wrong routing control")
    capture_response(directory, number, work["url"], "application/json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("number", type=int, choices=range(5))
    parser.add_argument("--routing-control", action="store_true", help="Capture only the initial control's redirect")
    args = parser.parse_args()
    if args.routing_control:
        routing_control(args.directory, args.number)
    else:
        collect(args.directory, args.number)

