"""Plan three CNKI identity checks from retained bibliographic sources, EdgeMech #321, 2026-12-11.

Read the pinned agency page, native-item table, saved catalog and ESummary archive.
Write a private first-item control and three-row plan. URLs are unvisited source hints.
"""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from replay_seven_datacite_registrations_20261211 import candidate_plan
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

CATALOG = "96110c168ea81a9453e8296d59813c910617db297d9fe6860e6d2105eb103ece"
AGENCIES = "doi-42-ra-source-20261211/full.json"
AGENCY_SHA = "1f93faf0850413dff5f5a0d008c9daaa9b66dd902bfc7baa34222325f4a61738"
ITEMS = "portable-medra-doi-20261211/item-attributions-v5.tsv.gz"
ITEM_SHA = "8fc0e23982831f4f3ade13186aa68c2ce54f33e9cb6093b8440dbe86e41bacfb"
MAP = "nonmedra-15-census-coverage-20261211/full.json"
PAIRS = (("10.13227/j.hjkx.2014.10.039", "25693402"), ("10.13343/j.cnki.wsxb.20150500", "29738195"),
         ("10.13423/j.cnki.cjcmi.007658", "26927383"))


def plan(root, only_control):
    out = root / "jalc-5-registration-identities-20261211"
    result = candidate_plan(root, out, agency="CNKI", control=PAIRS[0][0], count=len(PAIRS),
                            endpoint="https://doi.org/", catalog_sha=CATALOG, only_control=only_control)
    expected = PAIRS[:1] if only_control else PAIRS
    require([(r["doi"], r["pmid"]) for r in result["works"]] == list(expected), "CNKI identity ordering differs")
    mapped = json.loads(checked_file(root / MAP, result["source_map_sha256"]))["works"]
    agencies = json.loads(checked_file(root / AGENCIES, AGENCY_SHA))["by_doi"]
    table = gzip.decompress(checked_file(root / ITEMS, ITEM_SHA)).decode()
    rows = list(csv.DictReader(io.StringIO(table), delimiter="\t"))
    for work in result["works"]:
        doi, uid = work["doi"], work["pmid"]
        cited = agencies[doi]
        member = f"doi-42-ra-source-20261211/responses/{cited['page']}.json"
        response = json.loads(checked_file(root / member, cited["response_sha256"]))
        idx = cited["result_index"]
        require(cited["state"] == "agency_returned" and cited["agency"] == "CNKI" and cited["returned_doi"] == doi
                and type(idx) is int and 0 <= idx < len(response)
                and response[idx] == {"DOI": doi, "RA": "CNKI"}, "Official agency source differs")
        native, = mapped[doi]["native_items"]
        item, = (r for r in rows if r["pmid"] == uid)
        require(native["role"] == item["native_role"] == "bibliography"
                and native["item_pointer"] == item["item_pointer"] and native["record_pointer"] == item["record_pointer"]
                and item["pubmed_response_sha256"] == work["pubmed_sha256"] and item["pubmed_status"] == "no_typed_doi"
                and item["openalex_status"] == "same_work_doi" and item["openalex_candidate_doi"] == doi
                and item["v5_confirmed_doi"] == "", "Native citation or candidate attribution differs")
        work.update(
            doi_agency={"agency": "CNKI", "member": member, "sha256": cited["response_sha256"], "result_index": idx,
                        "individual_lookup_hint": "https://doi.org/doiRA/" + doi},
            pubmed_url=f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
            native_item={k: item[k] for k in ("record_pointer", "item_pointer", "native_role")},
            openalex_candidate={k: item[k] for k in ("openalex_work", "openalex_page_sha256", "result_index")},
        )
    result.update(native_items_sha256=ITEM_SHA, agency_projection_sha256=AGENCY_SHA,
                  status="pending_independent_journal_or_registration_metadata")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    first = plan(args.root, True)
    pilot = encoded(first)
    path = args.out / "plan-pilot.json"
    if args.phase == "pilot":
        publish(path, pilot, allow_identical=True)
        return
    checked_file(path, digest(pilot))
    result = plan(args.root, False)
    require(result["works"][:1] == first["works"], "Full control differs")
    result["verified_pilot_sha256"] = digest(pilot)
    publish(args.out / "plan.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
