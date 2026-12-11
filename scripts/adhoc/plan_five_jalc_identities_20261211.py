"""Prepare the five retained JaLC DOI-PMID pairs before source lookup (EdgeMech #321, 2026-12-11)."""

import argparse
from pathlib import Path

from archive_doi_ra_responses_20261211 import direct_transfer
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from replay_seven_datacite_registrations_20261211 import candidate_plan
from verify_bacdive_med_completeness_20261210 import digest, require

CONTROL = "10.18999/nagjms.57.1-2.69"
ENDPOINT = "https://api.japanlinkcenter.org/dois/"
CATALOG = "96110c168ea81a9453e8296d59813c910617db297d9fe6860e6d2105eb103ece"


def canonical_url(doi):
    return ENDPOINT + doi.replace("/", "%252F")


def initial_plan(root, directory):
    return candidate_plan(root, directory, agency="JaLC", control=CONTROL, count=5, endpoint=ENDPOINT, catalog_sha=CATALOG)


def plan(root, out):
    planned = initial_plan(root, out.parent)
    receipt, redirect, _ = direct_transfer(out.parent, 0, "responses/0.json", ENDPOINT + CONTROL, {302})
    require(digest(redirect) == "1df57e8fcb3a7fd410d6efbea6845387293d6e4318d03500bc607f88023ba9d6"
            and f'href="{canonical_url(CONTROL)}"'.encode() in redirect, "Different canonical control URL")
    planned["control_redirect"] = receipt
    for work in planned["works"]:
        work["url"] = canonical_url(work["doi"])
    return planned


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--initial", action="store_true", help="Reopen the pre-redirect five-DOI request plan")
    args = parser.parse_args()
    planned = initial_plan(args.root, args.out) if args.initial else plan(args.root, args.out)
    publish(args.out / "plan.json", encoded(planned), allow_identical=True)

