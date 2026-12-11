"""Index bibliographic locators in the frozen PubMed ESummary responses for #321.

2026-12-11. Inputs are the saved 1,085-PMID identifier report and its exact
source archive. Write private metadata for its 1,083 targets without typed DOI.
The output retains source fields for checking future candidate work identities.
"""

import argparse
import json
import re
from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals
from check_residual_pmid_openalex_20261211 import PREVIOUS, cohort
from compare_pmid_only_pubmed_esummaries_20261211 import identifier_row
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ARCHIVE = "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24"
BIBLIOGRAPHIC_FIELDS = ("title", "pubdate", "volume", "issue", "pages", "issn",
                        "essn", "fulljournalname", "elocationid")


def source_row(item, pmid, expected):
    raw_hash = expected["response_sha256"]
    projection = identifier_row(item, pmid)
    require(expected == {**projection, "response_sha256": raw_hash}
            and projection["status"] == "no_typed_doi", "Prior PMID projection differs")
    fields = {name: item[name] for name in BIBLIOGRAPHIC_FIELDS}
    require(all(isinstance(text, str) for text in fields.values()), "Non-text publication metadata")
    other_ids = [entry for entry in item["articleids"] if entry["idtype"] != "pubmed"]
    locations = [("elocationid", fields["elocationid"])]
    for i, entry in enumerate(item["articleids"]):
        require(isinstance(entry["value"], str), "Non-text article identifier")
        if entry["idtype"] != "pubmed":
            locations.append((f"articleids/{i}/value", entry["value"]))
    literal_leads = [{"field": field, "raw": literal, "key": key}
                     for field, value in locations for literal, _, _, key in doi_literals(value)]
    return {"uid": pmid, "source_sha256": raw_hash, "fields": fields,
            "other_articleids": other_ids, "doi_lexemes_in_locators": literal_leads}


def read_rows(archive, selected, previous):
    pages = json.loads(archive.read("manifest.json"))["pages"]
    by_digest = {page["sha256"]: page for page in pages}
    require(len(by_digest) == len(pages), "Repeated source page digest")
    wanted = {}
    for pmid in selected:
        wanted.setdefault(previous[pmid]["response_sha256"], []).append(pmid)
    rows = {}
    for sha, ids in wanted.items():
        page = by_digest[sha]
        raw = archive.read(page["member"])
        require(digest(raw) == sha and len(raw) == page["bytes"], "Source member differs")
        response = json.loads(raw)["result"]
        for pmid in ids:
            require(page["requested"].count(pmid) == 1 and response["uids"].count(pmid) == 1,
                    "Missing or duplicate request/response UID")
            rows[pmid] = source_row(response[pmid], pmid, previous[pmid])
    return rows


def summarize(rows):
    types = Counter()
    explicit_pmcs = set()
    location_pmids = []
    for pmid, row in rows.items():
        types.update({v["idtype"] for v in row["other_articleids"]})
        for value in row["other_articleids"]:
            if value["idtype"] == "pmc" and re.fullmatch(r"PMC[1-9][0-9]*", value["value"]):
                explicit_pmcs.add(pmid)
        if row["doi_lexemes_in_locators"]:
            location_pmids.append(pmid)
    return {"pmids": len(rows), "pmids_by_other_id_type": dict(sorted(types.items())),
            "pmids_with_pmc_locator": len(explicit_pmcs),
            "pmids_with_nonempty_elocationid": sum(bool(r["fields"]["elocationid"]) for r in rows.values()),
            "pmids_with_doi_lexeme_in_locators": sorted(location_pmids, key=int)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=["pilot", "full"])
    args = parser.parse_args()
    ids = cohort(args.previous)
    previous = json.loads(checked_file(args.previous, PREVIOUS))["by_pmid"]
    with ZipFile(BytesIO(checked_file(args.archive, ARCHIVE))) as archive:
        first = read_rows(archive, ids[:1], previous)
        pilot = encoded({"source_archive": ARCHIVE, "previous": PREVIOUS, "rows": first})
        if args.phase == "pilot":
            publish(args.out / "pilot.json", pilot, allow_identical=True)
            return
        confirm_saved_pilot(args.out / "pilot.json", pilot)
        rows = read_rows(archive, ids, previous)
    require(rows[ids[0]] == first[ids[0]] and set(rows) == set(ids), "Residual cohort differs")
    report = {"source_archive": ARCHIVE, "previous": PREVIOUS, "pilot_sha256": digest(pilot),
              "summary": summarize(rows), "by_pmid": rows}
    publish(args.out / "full.json", encoded(report), allow_identical=True)


if __name__ == "__main__":
    main()
