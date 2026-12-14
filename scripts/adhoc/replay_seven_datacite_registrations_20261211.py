"""Plan and replay seven public DataCite DOI resource records (EdgeMech #321, 2026-12-11).

Input includes an existing seven-work citation map and a local PubMed response
archive. Collection is separate. Only registration and publication fields are projected.
"""

import argparse
import io
import json
from pathlib import Path
from zipfile import ZipFile

from archive_doi_ra_responses_20261211 import direct_transfer
from archive_epmc_lite_identity_responses_20261211 import save_response_zip
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

MAP = "83eb16cc81d46fa0e040070b77e3305527ab71cf4c234f871bd55b422fc299fe"
NCBI = "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24"
CACHED = "128d1f7c8c7b6fb30e0e478a8c92df7b234a91b0d060f3875f73348001f86cb7"
CATALOG = "82fac30a4a43e61ab5a6794588bfc1a8b68afd7384547a0d9a36b92921039501"
CONTROL = "10.5281/zenodo.18481984"
FIELDS = ("doi", "titles", "creators", "publisher", "publicationYear", "types", "language", "container",
          "identifiers", "alternateIdentifiers", "relatedIdentifiers", "relatedItems", "dates", "rightsList", "version",
          "url", "state", "registered", "updated", "sizes", "formats")
PUBMED_FIELDS = ("uid", "title", "vernaculartitle", "authors", "fulljournalname", "source", "pubdate",
                 "volume", "issue", "pages", "issn", "essn")


def candidate_plan(root, out, *, agency, control, count, endpoint, catalog_sha, only_control=False):
    works = json.loads(checked_file(root / "nonmedra-15-census-coverage-20261211/full.json", MAP))["works"]
    earlier = json.loads(checked_file(root / "openalex87-retained-registry-check-20261211/reviewed/full.json", CACHED))
    catalog = json.loads(checked_file(out / "catalog.json", catalog_sha))
    selected = sorted((k for k in works if works[k]["agency"] == agency), key=lambda k: (k != control, k))
    require(len(selected) == count and selected[0] == control and set(selected) <= set(earlier["unmatched_dois"]),
            "Different agency cohort or earlier retained response")
    if only_control:
        selected = selected[:1]
    raw = checked_file(root / "bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip", NCBI)
    entries = []
    with ZipFile(io.BytesIO(raw)) as archive:
        pages = json.loads(archive.read("manifest.json"))["pages"]
        for number, doi in enumerate(selected):
            uid = works[doi]["pmid"]
            page, = (p for p in pages if uid in p["requested"])
            body = archive.read(page["member"])
            require(digest(body) == page["sha256"] and len(body) == page["bytes"], "Different PubMed page")
            item = json.loads(body)["result"][uid]
            require(item["uid"] == uid and [i["value"] for i in item["articleids"] if i["idtype"] == "pubmed"] == [uid]
                    and not any(i["idtype"] == "doi" for i in item["articleids"]), "Different PubMed identity")
            matches = [sha for sha, row in catalog.items() if set(row["identifiers"]) & {"doi:" + doi, "pmid:" + uid}]
            entries.append({"number": number, "doi": doi, "url": endpoint + doi,
                            "pmid": uid, "pubmed": {k: item[k] for k in PUBMED_FIELDS}, "pubmed_member": page["member"],
                            "pubmed_sha256": digest(body), "pubmed_pointer": "/result/" + uid, "catalog_matches": matches})
    return {"source_map_sha256": MAP, "pubmed_archive_sha256": NCBI, "earlier_check_sha256": CACHED,
            "catalog_sha256": catalog_sha, "works": entries}


def plan(root, out):
    return candidate_plan(root, out, agency="DataCite", control=CONTROL, count=7,
                          endpoint="https://api.datacite.org/dois/", catalog_sha=CATALOG)


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def named_entries(entries, fields):
    return isinstance(entries, list) and any(
        isinstance(entry, dict) and any(nonblank(entry.get(key)) for key in fields) for entry in entries
    )


def read(out, work):
    index, doi = work["number"], work["doi"]
    receipt, raw, transfer = direct_transfer(out, index, f"responses/{index}.json", work["url"], {200, 404, 410})
    status = transfer["http_code"]
    attributes = {}
    if status == 200:
        require(isinstance(transfer["content_type"], str) and "json" in transfer["content_type"].lower(),
                "Expected a JSON registration")
        data = json.loads(raw)["data"]
        attributes = data["attributes"]
        require(data["type"] == "dois" and data["id"].lower() == attributes["doi"].lower() == doi,
                "Registered DOI differs")
    if index == 0:
        types = attributes.get("types")
        year = attributes.get("publicationYear")
        require(doi == CONTROL and status == 200 and named_entries(attributes.get("titles"), ("title",))
                and named_entries(attributes.get("creators"), ("name", "familyName", "givenName"))
                and isinstance(types, dict) and nonblank(types.get("resourceTypeGeneral"))
                and type(year) is int and 1000 <= year <= 9999 and nonblank(attributes.get("publisher")),
                "Expected full positive DataCite metadata control")
    return {**work, **receipt, "http_status": status, "attributes": {k: attributes[k] for k in FIELDS if k in attributes}}, raw


def run(phase, root, out):
    planned = plan(root, out)
    plan_bytes = encoded(planned)
    if phase == "plan":
        publish(out / "plan.json", plan_bytes, allow_identical=True)
        return
    checked_file(out / "plan.json", digest(plan_bytes))
    control, first = read(out, planned["works"][0])
    pilot = encoded({"plan_sha256": digest(plan_bytes), "rows": [control]})
    first_members = {"manifest.json": pilot, "responses/0.json": first}
    pilot_archive = out / "pilot-source.zip"
    if phase == "pilot":
        save_response_zip(first_members, pilot_archive)
        publish(out / "pilot.json", pilot, allow_identical=True)
        return
    checked_file(out / "pilot.json", digest(pilot))
    with ZipFile(pilot_archive) as archive:
        require(archive.namelist() == sorted(first_members) and all(archive.read(k) == v for k, v in first_members.items()),
                "Pilot source archive contents differ")
    rows, members = [control], {"responses/0.json": first}
    for work in planned["works"][1:]:
        row, content = read(out, work)
        require(row["started_at"] >= rows[-1]["retrieved_at"], "Requests overlap or are out of sequence")
        rows.append(row)
        members[row["path"]] = content
    summary = encoded({"plan_sha256": digest(plan_bytes), "pilot_sha256": digest(pilot), "rows": rows})
    manifest = encoded({"provider": "DataCite", "retrieved_at": rows[-1]["retrieved_at"],
                        "requests": [{k: r[k] for k in ("number", "doi", "url", "path", "started_at", "retrieved_at",
                                                        "http_status", "bytes", "sha256")} for r in rows]})
    members["manifest.json"] = manifest
    save_response_zip(members, out / "datacite-seven-registrations.zip")
    publish(out / "manifest.json", manifest, allow_identical=True)
    publish(out / "full.json", summary, allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["plan", "pilot", "full"])
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.phase, args.root, args.out)
