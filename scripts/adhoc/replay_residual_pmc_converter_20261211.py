"""Replay saved official PMC ID Converter JSON against the frozen 80-pair plan.

2026-12-11, EdgeMech #321. The operator supplies exact response hashes and the
raw bodies. Each receipt binds the plan, source bytes and echoed request IDs.
No network access or article processing. The separate positive is outside the 80.
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PLAN = "96cb11a6a9f803dbf2f26d094eb2bacc3a7cd0697156d67eb2eec3c6edcb2dc0"
POSITIVE = {"pmcid": "PMC8513621", "pmid": "34379583", "doi": "10.1099/ijsem.0.004924"}


def pmid_text(token):
    return str(token) if type(token) is int or isinstance(token, str) else ""


def parse_response(raw, expected):
    data = json.loads(raw)
    require(data.get("status") == "ok" and isinstance(data.get("records"), list), "Unsuccessful converter response")
    request = data["request"]
    ids = request["ids"]
    if isinstance(ids, str):
        ids = ids.split(",")
    require(isinstance(ids, list) and sorted(ids) == sorted(expected), "Echoed request IDs differ")
    require(request.get("idtype", "pmcid") == "pmcid", "Unexpected echoed ID type")
    rows = {}
    for i, record in enumerate(data["records"]):
        identifier = record.get("requested-id", record.get("pmcid"))
        require(identifier in expected and identifier not in rows, "Unexpected or duplicate response ID")
        row = {"pmcid": identifier, "expected_pmid": expected[identifier], "result_index": i}
        if record.get("status") == "error":
            require(record.get("doi") is None, "Unexpected DOI value on an identifier error")
            row.update(state="identifier_error", error=record.get("errmsg"))
        else:
            require(record.get("status", "ok") == "ok" and record.get("pmcid") == identifier,
                    "Response PMCID differs from the requested ID")
            observed = pmid_text(record.get("pmid"))
            doi = record.get("doi")
            require(doi is None or isinstance(doi, str) and re.fullmatch(r"10\.\d{4,9}/\S+", doi, re.I),
                    "Unexpected DOI representation")
            if observed != expected[identifier]:
                state = "pmid_missing_or_differs"
            elif doi:
                state = "pair_with_doi"
            else:
                state = "pair_without_doi"
            row.update(state=state, returned_pmid=observed or None, returned_doi=doi,
                       doi_field_present="doi" in record)
        rows[identifier] = row
    for pmc in expected.keys() - rows.keys():
        rows[pmc] = {"pmcid": pmc, "expected_pmid": expected[pmc], "state": "not_returned"}
    return rows


def response_receipt(path, sha, expected):
    require(path is not None and sha, "Response path and SHA-256 required")
    return {"plan_sha256": PLAN, "response_sha256": sha,
            "rows": parse_response(checked_file(path, sha), expected)}


def require_pilot(receipt):
    (row,) = receipt["rows"].values()
    require(row["state"] in {"pair_with_doi", "pair_without_doi"}, "Control PMCID and PMID must both be returned")
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot", "positive", "full"])
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    for name in ("pilot", "positive", "remaining"):
        p.add_argument("--" + name + "-response", type=Path)
        p.add_argument("--" + name + "-sha256")
    a = p.parse_args()
    plan = json.loads(checked_file(a.plan, PLAN))
    by_id = {v["pmcid"]: v["pmid"] for v in plan["rows"]}
    require(POSITIVE["pmcid"] not in by_id, "External positive overlaps cohort")
    control = plan["converter_pilot_pmcid"]
    pilot = response_receipt(a.pilot_response, a.pilot_sha256, {control: by_id[control]})
    row = require_pilot(pilot)
    if a.phase == "pilot":
        publish(a.out / "converter-pilot.json", encoded(pilot), allow_identical=True)
        return
    require((a.out / "converter-pilot.json").read_bytes() == encoded(pilot), "Saved pilot differs")
    positive = None
    if a.phase == "positive" or row["state"] == "pair_without_doi" or a.positive_response is not None:
        positive = response_receipt(a.positive_response, a.positive_sha256, {POSITIVE["pmcid"]: POSITIVE["pmid"]})
        control_doi = require_pilot(positive).get("returned_doi")
        require(control_doi and control_doi.lower() == POSITIVE["doi"], "Separate positive-control DOI differs")
        if a.phase == "positive":
            publish(a.out / "converter-external-positive.json", encoded(positive), allow_identical=True)
            return
        require((a.out / "converter-external-positive.json").read_bytes() == encoded(positive),
                "Saved external positive differs")
    expected = {pmc: by_id[pmc] for pmc in plan["remainder_pmcids"]}
    remaining = response_receipt(a.remaining_response, a.remaining_sha256, expected)
    rows = pilot["rows"] | remaining["rows"]
    require(rows.keys() == by_id.keys(), "Reported cohort differs")
    report = {"plan_sha256": PLAN, "pilot_receipt_sha256": digest(encoded(pilot)),
              "remaining_response_sha256": a.remaining_sha256, "rows": rows,
              "external_positive_receipt_sha256": digest(encoded(positive)) if positive else None,
              "counts": dict(Counter(r["state"] for r in rows.values()))}
    publish(a.out / "converter-full.json", encoded(report), allow_identical=True)


if __name__ == "__main__":
    main()
