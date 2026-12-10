"""Reopen exception-article pages and count available text by historical DOI role.

Inputs are the frozen offline enrollment, private Crossref and Europe PMC
results and original provider bytes. Output preserves all 125 literal keys and
all identity, access, abstract and source limits. No network. 2026-12-10.
"""

import argparse
import html
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_exception_article_inventory_20261210 import PINS, TEXT, encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import FIELDS, read_json
from measure_bacdive_exception_text_20261210 import ENROLLMENT, PILOT, lookup_url, observations, run
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def visible(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value or "")).split())


def title_key(value):
    text = unicodedata.normalize("NFKD", visible(value).casefold())
    return "".join(c for c in text if c.isalnum())


def registry_titles(root):
    records = read_json(root, PINS["registry"])["records"]
    result = {k: r["metadata"]["titles"] for k, r in records.items() if r["state"] == "resolved"}
    for row in read_json(root, PINS["corrected"])["rows"]:
        file = root / "bacdive-four-registry-misses-20261210" / (row["author"].lower() + "-crossref.json")
        page = json.loads(checked_file(file, row["registry_metadata_sha256"]))
        item, = (i for i in page["message"]["items"] if i["DOI"].lower() == row["indexed_final_doi"])
        result[row["indexed_final_doi"]] = item["title"]
    return result


def check_pages(report, enrollment, directory, expected, titles, *, pilot_only=False):
    provider = report["provider"]
    replay = run(provider, expected, enrollment, directory, PILOT, pilot_only, False)
    require(report == replay, "Provider report differs from offline replay")
    accepted = defaultdict(list)
    unmatched = []
    for part in report["pages"]:
        require(part["request"] == lookup_url(provider, part["keys"]), "Request mismatch")
        page = json.loads(checked_file(directory / part["file"], part["sha256"]))
        records = observations(provider, page, part["keys"])
        if provider == "epmc":
            for hit in page["resultList"]["result"]:
                if (hit.get("doi") or "").lower() not in part["keys"]:
                    unmatched.append({"source": hit.get("source"), "identifier": hit.get("id"),
                                      "returned_doi": hit.get("doi"), "page_sha256": part["sha256"]})
        for key, source, identifier, text in records:
            item = dict(source=source, identifier=identifier, page_sha256=part["sha256"])
            if provider == "epmc":
                hit, = (h for h in page["resultList"]["result"] if h.get("source") == source and h.get("id") == identifier
                        and (h.get("doi") or "").lower() == key)
                item["returned_doi"] = hit["doi"]
                item["returned_title"] = hit.get("title")
                item["registry_title_match"] = bool(title_key(hit.get("title"))) and any(
                    title_key(hit.get("title")) == title_key(t) for t in titles.get(key, []))
                item["med_identity_consistent"] = source != "MED" or (hit.get("pmid") == identifier and str(identifier).isdecimal())
            plain = visible(text)
            substantive = bool(plain and title_key(plain) not in {"abstract", "summary"} and any(c.isalpha() for c in plain))
            item.update(abstract_visible_characters=len(plain), abstract_sha256=digest(text.encode()) if substantive else None)
            accepted[key].append(item)
    return accepted, unmatched


def reconcile(root, source, cross, epmc, deleted_lookup, directory, *, core_pilot_only=False):
    rows = source["rows"]
    pending = {r["work"] for r in rows.values() if not r["already_has_text"]}
    titles = registry_titles(root)
    c, _ = check_pages(cross, source, directory / "crossref", pending, titles)
    no_core_search = {r["work"] for r in rows.values() if r.get("prior_doi_index") == []}
    had_abstract = {k for k, hits in c.items() if any(h["abstract_sha256"] for h in hits)}
    core_eligible = pending - no_core_search - had_abstract
    e, unmatched = check_pages(epmc, source, directory / "europe-pmc", core_eligible, titles,
                               pilot_only=core_pilot_only)
    direct = read_json(root, FIELDS)["doi_mention_counts"]
    publisher_note = "2d119f3c3fbc7e43deb51d0bafee54834cb48fd66f44f4bb190d5001921114bf"
    checked_file(directory / "NOMENCLATURE-PUBLISHER-READBACK.md", publisher_note)
    require(set(deleted_lookup) == {k for k, r in rows.items() if r.get("listed_deleted") is True},
            "Wrong deleted-PMID lookup population")
    counts, roles = defaultdict(Counter), defaultdict(Counter)
    result = {}
    for literal, row in rows.items():
        key = row["work"]
        core = e.get(key, [])
        deleted_hit = deleted_lookup.get(literal, {})
        if deleted_hit:
            receipt = directory / "semantic-scholar" / (digest(deleted_hit["request"].encode()) + ".json")
            reopened = json.loads(checked_file(receipt, deleted_hit["receipt_sha256"]))
            require(all(deleted_hit[k] == v for k, v in reopened.items()), "Deleted-DOI receipt differs")
            exact_deleted = str(reopened["doi"]).lower() == literal
            matching_titles = [w for w in deleted_hit["bibliography"]
                               if w["title"] and title_key(w["title"]) == title_key(reopened["title"])
                               and row["historical_pmid"] in w["pmids"]]
            require(exact_deleted == deleted_hit["exact_doi"] and bool(matching_titles) == deleted_hit["raw_title_match"],
                    "Different deleted-DOI citation attribution")
        qualified = [h for h in core if h["registry_title_match"] and h["med_identity_consistent"]
                     and (not row["trusted_pmid"] or h["source"] != "MED" or row["trusted_pmid"] == h["identifier"])]
        if row["already_has_text"]:
            status = "prior_text"
        elif key in had_abstract:
            status = "new_crossref_abstract"
        elif any(h["abstract_sha256"] for h in qualified):
            status = "new_core_abstract"
        elif any(h["abstract_sha256"] for h in core):
            status = "candidate_abstract_identity_unresolved"
        elif literal == "10.1099/00207713-37-4-465":
            status = "publisher_abstract_passage_read_no_local_article"
        elif deleted_hit.get("exact_doi") and deleted_hit["raw_title_match"] and deleted_hit["abstract_sha256"]:
            status = "index_abstract_measured_no_local_article"
        elif deleted_hit.get("abstract_sha256"):
            status = "candidate_abstract_identity_unresolved"
        elif key in core_eligible and key not in epmc["rows"]:
            status = "awaiting_doi_core_lookup"
        else:
            status = "no_text_located_in_checked_sources"
        counts[row["group"]][status] += 1
        field = direct.get(literal, {}).get("unique_field_link", 0)
        roles["has_record_local_field_reference" if field else "no_record_local_field_reference"][status] += 1
        held = sorted({h["kind"] for h in row["holdings"] if h["state"] == "verified_local_bytes" and h["kind"] in TEXT})
        result[literal] = {**row, "historical_pmid": row.get("historical_pmid"), "access_status": status,
                           "held_text_kinds": held,
                           "record_local_field_mentions": field, "crossref_matches": c.get(key, []),
                           "new_core_matches": core, "new_core_checked": key in epmc["rows"],
                           "deleted_pmid_doi_lookup": deleted_hit or None,
                           "publisher_readback_sha256": publisher_note if literal == "10.1099/00207713-37-4-465" else None}
    require(len(result) == 125, "Literal population")
    return {"rows": result, "by_cohort": counts, "by_field_attachment": roles,
            "source_inputs": {**source["prior_source_sha256"], "enrollment": ENROLLMENT,
                              "raw_field_roles": FIELDS[1]},
            "unattributed_core_candidates": unmatched, "new_scientific_assessments": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "directory", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--crossref-sha256", required=True)
    parser.add_argument("--epmc-sha256", required=True)
    parser.add_argument("--deleted-sha256", required=True)
    parser.add_argument("--core-pilot-only", action="store_true",
                        help="Produce an interim accounting with the pending DOI checks named explicitly")
    args = parser.parse_args()
    directory = args.directory
    source = json.loads(checked_file(directory / "enrollment.json", ENROLLMENT))
    cross = json.loads(checked_file(directory / "cross-full.json", args.crossref_sha256))
    epmc_file = "epmc-one.json" if args.core_pilot_only else "epmc-full.json"
    epmc = json.loads(checked_file(directory / epmc_file, args.epmc_sha256))
    deleted = json.loads(checked_file(directory / "s2-full.json", args.deleted_sha256))
    result = reconcile(args.root, source, cross, epmc, deleted, directory, core_pilot_only=args.core_pilot_only)
    result["source_inputs"].update(crossref=args.crossref_sha256, europe_pmc=args.epmc_sha256,
                                   deleted_doi_index=args.deleted_sha256)
    publish(args.out, encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
