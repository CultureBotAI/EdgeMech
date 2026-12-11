"""Plan and replay DOI Foundation agency lookups for frozen Crossref omissions.

EdgeMech #321, 2026-12-11. Consume an exact local Crossref report and retained
Which RA? JSON bodies. Emit agency or status observations only. Network access,
source acquisition, publication identity and census changes are outside this tool.
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SOURCE = "ebab0249df393e3a90621685af6cb9bbc13ca3c722a0afab37962e27b266e21c"
SERVICE = "https://doi.org/doiRA/"
PILOT = "10.5281/zenodo.18481984"


def make_plan(raw):
    source = json.loads(raw)
    selected = sorted(doi for doi, row in source["by_doi"].items() if row["state"] == "not_returned")
    require(digest(raw) == SOURCE and source["counts"] == {"crossref_registered": 45, "not_returned": 42}
            and len(source["by_doi"]) == 87 and len(selected) == 42 and PILOT in selected
            and source["outside_selection"] == [], "Different frozen Crossref cohort")
    remaining = [doi for doi in selected if doi != PILOT]
    groups = [[PILOT]] + [remaining[i:i + 8] for i in range(0, len(remaining), 8)]
    pages = []
    for i, group in enumerate(groups):
        url = SERVICE + ",".join(quote(doi, safe="/") for doi in group)
        pages.append({"page": i, "requested": group, "url": url})
    return {"schema": "finite-doi-ra-plan/v1", "crossref_source_sha256": SOURCE, "pages": pages}


def read_rows(raw, expected):
    items = json.loads(raw)
    require(isinstance(items, list), "Expected an array of agency or status records")
    rows = {}
    for index, item in enumerate(items):
        require(isinstance(item, dict) and isinstance(item.get("DOI"), str), "Missing response DOI")
        doi = item["DOI"].lower()
        require(doi in expected and doi not in rows, "Unexpected or repeated response DOI")
        agency, status = item.get("RA"), item.get("status")
        require(agency is None or isinstance(agency, str) and agency.strip(),
                "Malformed registration-agency value")
        require(status is None or isinstance(status, str) and status.strip(), "Malformed agency status")
        require(not (agency and status), "An agency and status coexist in one record")
        if agency:
            state = "agency_returned"
        elif status == "DOI does not exist":
            state = "doi_does_not_exist"
        elif status in {"Invalid DOI", "Invalid DOI syntax", "Invalid DOI format"}:
            state = "invalid_doi"
        else:
            state = "unknown_response"
        rows[doi] = {"state": state, "agency": agency, "raw_status": status, "result_index": index,
                     "returned_doi": item["DOI"]}
    for doi in expected:
        if doi not in rows:
            rows[doi] = {"state": "not_returned", "agency": None, "raw_status": None,
                         "result_index": None, "returned_doi": None}
    return rows


def check_page(body_dir, page, receipt):
    require(receipt["url"] == page["url"], "Response receipt URL differs from the selection")
    file = Path(receipt["path"])
    require(not file.is_absolute(), "Expected relative response path")
    directory = body_dir.resolve()
    target = (directory / file).resolve()
    target.relative_to(directory)
    raw = checked_file(target, receipt["sha256"])
    return {"page": page["page"], "url": page["url"], "requested": page["requested"],
            "sha256": digest(raw), "by_doi": read_rows(raw, page["requested"])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("plan", "pilot", "full"))
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--receipts", type=Path, help="Local JSON with a pages array of url, path and sha256")
    p.add_argument("--receipts-sha256")
    a = p.parse_args()
    plan = make_plan(checked_file(a.source, SOURCE))
    frozen = encoded(plan)
    if a.phase == "plan":
        publish(a.out / "plan.json", frozen, allow_identical=True)
        return
    require((a.out / "plan.json").read_bytes() == frozen and a.receipts and a.receipts_sha256,
            "Saved plan or response manifest missing")
    receipts = json.loads(checked_file(a.receipts, a.receipts_sha256))["pages"]
    pages = plan["pages"][:1] if a.phase == "pilot" else plan["pages"]
    require(isinstance(receipts, list) and len(receipts) == len(pages), "Wrong number of response pages")
    first = check_page(a.receipts.parent, pages[0], receipts[0])
    control = {"plan_sha256": digest(frozen), "page": first}
    require(first["by_doi"][PILOT]["result_index"] is not None, "Pilot DOI was not returned")
    if a.phase == "pilot":
        publish(a.out / "pilot.json", encoded(control), allow_identical=True)
        return
    require((a.out / "pilot.json").read_bytes() == encoded(control), "Saved pilot or response bytes differ")
    require(first["by_doi"][PILOT]["state"] == "agency_returned",
            "The selected pilot did not return a registration agency")
    evidence = [first, *(check_page(a.receipts.parent, page, receipt)
                         for page, receipt in zip(pages[1:], receipts[1:], strict=True))]
    by_doi = {doi: {**row, "page": page["page"], "response_sha256": page["sha256"]}
              for page in evidence for doi, row in page["by_doi"].items()}
    require(len(by_doi) == 42, "DOI cohort is incomplete")
    report = {"schema": "finite-doi-ra-replay/v1", "plan_sha256": digest(frozen),
              "pilot_sha256": digest(encoded(control)), "receipts_sha256": a.receipts_sha256,
              "by_doi": by_doi, "states": dict(Counter(r["state"] for r in by_doi.values())),
              "registration_agencies": dict(Counter(r["agency"] for r in by_doi.values()
                                                    if r["state"] == "agency_returned"))}
    publish(a.out / "full.json", encoded(report), allow_identical=True)


if __name__ == "__main__":
    main()
