"""Plan and replay selected mEDRA article metadata for the 27 Which RA names.

Read verified agency and PubMed identity evidence, a local library snapshot and
saved direct response transfers. Write a private metadata projection and an
archive of verified source responses. EdgeMech #321, 2026-12-11.
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from archive_doi_ra_responses_20261211 import direct_transfer
from archive_epmc_lite_identity_responses_20261211 import save_response_zip
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

AGENCY = "1f93faf0850413dff5f5a0d008c9daaa9b66dd902bfc7baa34222325f4a61738"
NCBI = "072061589518f875d6b8fd99f2e037f9332ec362d021b4210b152e8217eb2421"
ROOT = "https://data.medra.org/"
MIME = "application/vnd.citationstyles.csl+json"
CSL_FIELDS = ("DOI", "title", "type", "author", "container-title", "container-title-short",
              "ISSN", "issued", "published", "volume", "issue", "page", "article-number",
              "publisher", "edition", "version", "relation", "original-title", "language")


def plan(agency_path, ncbi_path):
    agency = json.loads(checked_file(agency_path, AGENCY))
    ncbi = json.loads(checked_file(ncbi_path, NCBI))
    selected = sorted(k for k, v in agency["by_doi"].items()
                      if v["state"] == "agency_returned" and v["agency"] == "mEDRA")
    ids = {row["openalex_doi"]: row["pmid"] for row in ncbi["rows"]}
    require(len(selected) == len(ncbi["rows"]) == len(set(ids.values())) == 27
            and set(selected) == set(ids), "Agency and PMID selection differ")
    return {"agency_sha256": AGENCY, "ncbi_sha256": NCBI, "accept": MIME,
            "requests": [{"number": i, "doi": key, "pmid": ids[key], "url": ROOT + quote(key, safe="/")}
                         for i, key in enumerate(selected)]}


def audit_local(directory, cohort):
    status = json.loads((directory / "local-status.json").read_bytes())
    catalog_raw = (directory / "local-catalog.json").read_bytes()
    entries = json.loads(catalog_raw)
    require(status["status"] == "ok" and status["network_used"] is False
            and type(status["catalog_records"]) is int and status["catalog_records"] == len(entries),
            "Offline snapshot does not agree with catalogue")
    identifiers = {identifier
                   for req in cohort["requests"] for identifier in ("doi:" + req["doi"], "pmid:" + req["pmid"])}
    matches = {}
    for pin, record in entries.items():
        found = identifiers.intersection(s.lower() for s in record["identifiers"])
        if found:
            canonical = checked_file(Path(status["root"]) / "records" / (pin + ".json"), pin)
            require(encoded(json.loads(canonical)) == encoded(record), "Selected catalogue record differs")
            matches[pin] = {"identifiers": sorted(found), "kind": record["kind"],
                            "object_sha256": record["object_sha256"]}
    return {"source": "installed M1 library catalogue", "records": len(entries),
            "catalog_sha256": digest(catalog_raw), "selected_identifiers": len(identifiers),
            "canonical_record_matches": matches}


def read_csl(raw, doi):
    value = json.loads(raw)
    require(isinstance(value, dict), "Expected one CSL object")
    returned_doi = value.get("DOI")
    if isinstance(returned_doi, str) and returned_doi.strip() and returned_doi.casefold() != doi.casefold():
        return "different_doi", {key: value[key] for key in ("DOI", "type") if key in value}
    projection = {key: value[key] for key in CSL_FIELDS if key in value}
    if not all(isinstance(value.get(key), str) and value[key].strip() for key in ("DOI", "title", "type")):
        return "incomplete_registration_metadata", projection
    state = "article_metadata" if value["type"] == "article-journal" else "other_registered_type"
    return state, projection


def inspect_request(directory, req):
    i = req["number"]
    receipt, body, transfer = direct_transfer(directory, i, f"responses/{i}.json",
                                             req["url"], {200, 204, 400, 404, 406, 410})
    http_code = transfer["http_code"]
    receipt.update(planned_accept=MIME, doi=req["doi"], http_code=http_code,
                   response_content_type=transfer["content_type"])
    if http_code == 200:
        state, fields = read_csl(body, req["doi"])
    else:
        state, fields = "metadata_not_supplied_in_response", {}
    row = {"requested_doi": req["doi"], "openalex_linked_pmid": req["pmid"],
           "source_member": receipt["path"], "sha256": receipt["sha256"], "number": i,
           "state": state, "http_code": http_code, "source_fields": fields}
    return receipt, body, row


def positive_article(row):
    fields = row["source_fields"]
    authors, journal, issued = (fields.get(k) for k in ("author", "container-title", "issued"))
    dates = issued.get("date-parts") if isinstance(issued, dict) else None
    return (row["state"] == "article_metadata"
            and isinstance(authors, list) and bool(authors)
            and all(isinstance(a, dict) and any(isinstance(a.get(k), str) and a[k].strip()
                    for k in ("family", "literal", "given")) for a in authors)
            and isinstance(journal, str) and bool(journal.strip())
            and isinstance(dates, list) and bool(dates) and isinstance(dates[0], list)
            and bool(dates[0]) and type(dates[0][0]) is int and 1000 <= dates[0][0] <= 9999)


def run(phase, directory, cohort):
    plan_raw = encoded(cohort)
    plan_file = directory / "plan.json"
    if phase == "plan":
        publish(plan_file, plan_raw, allow_identical=True)
        publish(directory / "local-matches.json", encoded(audit_local(directory, cohort)), allow_identical=True)
        return
    require(plan_file.read_bytes() == plan_raw, "Saved mEDRA plan differs")
    first, body, row = inspect_request(directory, cohort["requests"][0])
    require(positive_article(row),
            "Expected a positive article DOI, title, author, journal and date")
    pilot = encoded({"plan_sha256": digest(plan_raw), "receipt": first, "row": row})
    if phase == "pilot":
        publish(directory / "pilot.json", pilot, allow_identical=True)
        return
    require((directory / "pilot.json").read_bytes() == pilot, "Pilot differs")
    receipts, rows, members = [first], [row], {first["path"]: body}
    for req in cohort["requests"][1:]:
        entry, body, row = inspect_request(directory, req)
        require(entry["started_at"] >= receipts[-1]["retrieved_at"], "Transfers are out of order")
        receipts.append(entry)
        rows.append(row)
        members[entry["path"]] = body
    manifest = encoded({"pages": receipts})
    summary = {"plan_sha256": digest(plan_raw), "pilot_sha256": digest(pilot),
               "manifest_sha256": digest(manifest), "rows": rows,
               "counts": dict(Counter(r["state"] for r in rows))}
    publish(directory / "full.json", encoded(summary), allow_identical=True)
    publish(directory / "manifest.json", manifest, allow_identical=True)
    members["manifest.json"] = manifest
    save_response_zip(members, directory / "medra-article-metadata.zip")
    provenance = {"provider": "mEDRA", "dataset": "Public registered article metadata",
                  "dataset_version": "", "retrieved_at": receipts[-1]["retrieved_at"],
                  "source_modified_at": None, "request": {"method": "GET", "parameters": {
                      "format": MIME, "query": "27 agency-confirmed DOI names"},
                      "body_sha256": None, "summary": "Public DOI content negotiation requests to mEDRA. "
                      "Exact requested names, URLs, UTC intervals and source digests are in the manifest."}}
    publish(directory / "SOURCE-PROVENANCE.json", encoded(provenance), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("plan", "pilot", "full"))
    for name in ("directory", "agency", "ncbi"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    run(args.phase, args.directory, plan(args.agency, args.ncbi))
