"""Locate PMCID-bearing exact BacDive DOI keys in the 19:04 two-host inventory, 2026-12-10.

Reads #748's archived metadata, the pinned holdings, and M1's retained PDFs/full text.
Writes a private index. Constructed landing addresses and literal source URLs have separate fields.
"""

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from bacdive_private_report_20261210 import publish
from measure_med_reported_access_20261210 import checked_file, digest, encoded, require

MED = "edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01"
HOLDINGS = "fee349a9080c23b73a20dc94d45f552dab43aa71175d7ff866a1599063f49f5c"
CONTROL = "10.1128/msphere.00237-17"
BODY = {"pdf", "fulltext"}
PMC = re.compile(r"PMC[1-9][0-9]*")
REPOSITORIES = {
    "www.ebi.ac.uk": r"/europepmc/webservices/rest/(PMC[1-9][0-9]*)/fullTextXML",
    "pmc.ncbi.nlm.nih.gov": r"/articles/(PMC[1-9][0-9]*)/?",
    "www.ncbi.nlm.nih.gov": r"/pmc/articles/(PMC[1-9][0-9]*)/?",
    "europepmc.org": r"/articles/(PMC[1-9][0-9]*)/?",
}


def registered_locator(url, identifiers):
    """Return a literal source URL only for a recognized exact, credential-free repository address."""
    parsed = urlsplit(url)
    pattern = REPOSITORIES.get(parsed.netloc)
    if pattern is None:
        return "other_source", None
    match = re.fullmatch(pattern, parsed.path)
    if parsed.scheme not in {"http", "https"} or parsed.query or parsed.fragment or not match:
        return "other_repository_address", None
    if match[1] not in identifiers:
        return "unmatched_repository_id", None
    return "literal_address_of_enrolled_pmcid", url


def bodies(members):
    return [r for r in members if r["kind"] in BODY]


def local_records(library, doi, ids, members):
    records = []
    for member in bodies(members):
        rh, oh = member["record_sha256"], member["object_sha256"]
        raw = json.loads(checked_file(library / "records" / (rh + ".json"), rh))
        require(
            "doi:" + doi in raw["identifiers"]
            and raw["object_sha256"] == oh
            and raw["kind"] == member["kind"]
            and raw["size_bytes"] == member["size_bytes"],
            "M1 canonical DOI, role or object differs",
        )
        data = checked_file(library / "objects/sha256" / oh[:2] / oh, oh)
        require(len(data) == member["size_bytes"], "Different body size")
        role, url = registered_locator(raw["source_url"], ids)
        records.append({**member, "registered_address_role": role, "literal_repository_url": url})
    return records


def index_group(doi, pairs, old, new, library):
    ids = sorted({p["pmcid"] for p in pairs if p["pmcid"]})
    require(all(PMC.fullmatch(v) for v in ids), "Invalid PMCID")
    source = local_records(library, doi, ids, new.get("m1", []))
    held = {host: bool(bodies(new.get(host, []))) for host in ("m1", "m5")}
    earlier = any(bodies(old.get(host, [])) for host in held)
    flags = {
        "distinct_doi_keys": True,
        "explicit_lite_url": any(p["full_text_urls"] for p in pairs),
        "full_text_id_list": any(p["full_text_ids"] for p in pairs),
        "different_full_text_identifiers": any(
            set(p["full_text_ids"]) != ({p["pmcid"]} if p["pmcid"] else set()) for p in pairs
        ),
        "in_epmc": any(p["inEPMC"] == "Y" for p in pairs),
        "in_pmc": any(p["inPMC"] == "Y" for p in pairs),
        "oa": any(p["isOpenAccess"] == "Y" for p in pairs),
        "pdf_flag": any(p["hasPDF"] == "Y" for p in pairs),
        "oa_and_pdf_same_pair": any(p["hasPDF"] == "Y" and p["isOpenAccess"] == "Y" for p in pairs),
        "body_1604_either": earlier,
        "body_1904_m1": held["m1"],
        "body_1904_m5": held["m5"],
        "body_1904_either": any(held.values()),
        "body_1904_both": all(held.values()),
        "gained_body_since_1604": not earlier and any(held.values()),
        "lost_body_since_1604": earlier and not any(held.values()),
        "literal_id_matched_m1_body_source_url": any(r["literal_repository_url"] for r in source),
    }
    record = {
        "doi": doi,
        "pmcids": ids,
        "archived_med_pairs": [
            {
                k: p[k]
                for k in (
                    "pmid",
                    "pmcid",
                    "full_text_ids",
                    "full_text_urls",
                    "inEPMC",
                    "inPMC",
                    "hasPDF",
                    "isOpenAccess",
                    "query_sha256",
                )
            }
            for p in pairs
        ],
        "derived_pmc_landing_urls": [f"https://pmc.ncbi.nlm.nih.gov/articles/{v}/" for v in ids],
        "old_either_body": earlier,
        "verified_m1_bodies": source,
        "snapshot_m5_bodies": bodies(new.get("m5", [])),
    }
    return record, flags


def comparison(med, current, library, only):
    groups = defaultdict(list)
    for pair in med["pairs"]:
        if not only or pair["doi"] == only:
            groups[pair["doi"]].append(pair)
    require(
        groups and (only or len(groups) == med["summary"]["distinct_dois"]),
        "Incorrect DOI selection",
    )
    totals = {"with_pmcid": Counter(), "without_pmcid": Counter()}
    records, carrier_keys = [], defaultdict(set)
    for doi, pairs in sorted(groups.items()):
        old = med["verified_holdings_by_doi"].get(doi, {})
        new = current["resources"].get(doi, {})
        record, flags = index_group(doi, pairs, old, new, library)
        ids = record["pmcids"]
        bucket = totals["with_pmcid" if ids else "without_pmcid"]
        bucket.update({k: int(v) for k, v in flags.items()})
        bucket["exact_pairs"] += len(pairs)
        for v in ids:
            carrier_keys[v].add(doi)
        if ids or flags["body_1904_either"] or flags["body_1604_either"]:
            records.append(record)
    return {
        "archived_med_sha256": MED,
        "holdings_1604_sha256": med["holdings_sha256"],
        "holdings_1904_sha256": HOLDINGS,
        "only_doi": only,
        "record_scope": "DOI keys with a PMCID or a verified body at either dated snapshot",
        "doi_keys": len(groups),
        "distinct_pmcids": len(carrier_keys),
        "pmcids_with_multiple_doi_keys": sum(len(v) > 1 for v in carrier_keys.values()),
        "summary": totals,
        "records": records,
        "article_requests": 0,
        "scientific_reviews_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("med", "holdings", "library", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    med = json.loads(gzip.decompress(checked_file(args.med, MED)))
    current = json.loads(checked_file(args.holdings, HOLDINGS))
    pilot = comparison(med, current, args.library, CONTROL)
    require(
        len(pilot["records"]) == 1
        and pilot["summary"]["with_pmcid"]["literal_id_matched_m1_body_source_url"] == 1,
        "Expected a real repository-source control",
    )
    result = pilot
    if args.pilot is not None:
        require(args.pilot.read_bytes() == encoded(pilot), "Saved single-key comparison differs")
        result = comparison(med, current, args.library, None)
        require(
            [r for r in result["records"] if r["doi"] == CONTROL] == pilot["records"],
            "Control changed in full",
        )
        result["verified_pilot_sha256"] = digest(encoded(pilot))
    data = encoded(result)
    publish(args.out, data)
    print(digest(data), len(data), result["doi_keys"])


if __name__ == "__main__":
    main()
