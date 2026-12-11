"""Replay the canonical registrations for five JaLC DOI candidates (EdgeMech #321, 2026-12-11).

The one genuine metadata control is recomputed and reopened before any later
request or full projection. The ZIP holds the original metadata bodies and manifest.
"""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile

from archive_doi_ra_responses_20261211 import direct_transfer
from archive_epmc_lite_identity_responses_20261211 import save_response_zip
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from plan_five_jalc_identities_20261211 import CONTROL
from replay_seven_datacite_registrations_20261211 import named_entries, nonblank
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PLAN = "65db392bad70a8557fc30f4249641edddc4b634facf2eaef2c267e402ec1e708"
FIELDS = ("doi", "ra", "url", "content_type", "content_language", "article_type", "resource_type", "siteId", "site_name",
          "title_list", "creator_list", "publisher_list", "edition", "relation_list", "alternate_identifier_list",
          "journal_id_list", "journal_title_name_list", "volume", "issue", "first_page", "last_page", "date",
          "publication_date", "updated_date", "degree", "dissertation", "degree_info", "degree_list", "book_info")


def read(directory, work):
    number = work["number"]
    receipt, raw, transfer = direct_transfer(directory, number, f"responses/{number}.json", work["url"], {200, 404, 410})
    status = transfer["http_code"]
    state, attributes = "metadata_unavailable", {}
    if status == 200:
        require(isinstance(transfer["content_type"], str) and "json" in transfer["content_type"].lower(),
                "Expected JSON from the official DOI metadata endpoint")
        response = json.loads(raw)
        attributes = response["data"]
        require(response["status"] == "OK" and response["apiType"] == "doi"
                and isinstance(attributes, dict) and attributes.get("ra") == "JaLC"
                and nonblank(attributes.get("doi")) and attributes["doi"].casefold() == work["doi"],
                "Unexpected registration agency, status or DOI")
        state = ("registration_with_title" if named_entries(attributes.get("title_list"), ("title",))
                 else "registration_without_title")
    if number == 0:
        require(work["doi"] == CONTROL and state == "registration_with_title" and nonblank(attributes.get("content_type"))
                and any(named_entries(c.get("names"), ("last_name", "first_name", "name"))
                        for c in attributes.get("creator_list", []) if isinstance(c, dict))
                and named_entries(attributes.get("publisher_list"), ("publisher_name",)), "Incomplete JaLC control")
    return dict(work, **{k: v for k, v in receipt.items() if k != "url"}, http_status=status, state=state,
                fields={k: attributes[k] for k in FIELDS if k in attributes}), raw


def control_data(directory, work):
    row, raw = read(directory, work)
    pilot = encoded({"plan_sha256": PLAN, "rows": [row]})
    return row, pilot, {"manifest.json": pilot, "responses/0.json": raw}


def verified_control(directory, work):
    row, pilot, members = control_data(directory, work)
    checked_file(directory / "pilot.json", digest(pilot))
    with ZipFile(directory / "pilot-source.zip") as archive:
        require(archive.namelist() == sorted(members) and all(archive.read(k) == v for k, v in members.items()),
                "Different pilot source archive")
    return row, pilot, members["responses/0.json"]


def run(directory, phase):
    planned = json.loads(checked_file(directory / "plan.json", PLAN))
    works = planned["works"]
    if phase == "pilot":
        _, pilot, members = control_data(directory, works[0])
        save_response_zip(members, directory / "pilot-source.zip")
        publish(directory / "pilot.json", pilot, allow_identical=True)
        return
    control, pilot, raw = verified_control(directory, works[0])
    members, rows = {"responses/0.json": raw}, [control]
    for work in works[1:]:
        row, content = read(directory, work)
        require(row["started_at"] >= rows[-1]["retrieved_at"], "Responses overlap or are out of sequence")
        members[row["path"]] = content
        rows.append(row)
    manifest = encoded({"provider": "JaLC", "retrieved_at": rows[-1]["retrieved_at"],
                        "control_redirect": planned["control_redirect"],
                        "requests": [{k: r[k] for k in ("number", "doi", "url", "path", "started_at",
                                                        "retrieved_at", "http_status", "bytes", "sha256")} for r in rows]})
    members["manifest.json"] = manifest
    save_response_zip(members, directory / "jalc-five-registrations.zip")
    publish(directory / "manifest.json", manifest, allow_identical=True)
    publish(directory / "full.json", encoded({"plan_sha256": PLAN, "pilot_sha256": digest(pilot), "rows": rows}),
            allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    run(args.directory, args.phase)

