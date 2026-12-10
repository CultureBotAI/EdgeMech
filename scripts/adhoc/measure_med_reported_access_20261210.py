"""Measure frozen Europe PMC availability metadata for exact BacDive DOI–PMID pairs.

Read #670's table, the authenticated LITE responses, #675's completeness
receipt and the two-host 16:04 UTC holdings measurement. Save a private
single-pair or full report, with no service requests. December 10, 2026.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, expected_pair, require

TABLE = "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da"
COMPLETENESS = "1b0501f2680945fef94004c9507381673557890200bc85aa3acc98c4f8a0bfab"
HOLDINGS = "cd3119d955bb36397c49e4d60331bc1b5ced79b599e71bb9ca2673aa3b671a1d"
PILOT_PMID = "33151460"
FLAGS = ("inEPMC", "inPMC", "hasPDF", "isOpenAccess")


def flags_and_links(item):
    flags = {name: item.get(name) for name in FLAGS}
    require(
        all(value in ("Y", "N", None) for value in flags.values()), "Unexpected availability flag"
    )
    ids = item.get("fullTextIdList", {}).get("fullTextId", [])
    require(
        isinstance(ids, list) and all(isinstance(v, str) and v for v in ids),
        "Invalid full-text IDs",
    )
    links = item.get("fullTextUrlList", {}).get("fullTextUrl", [])
    require(isinstance(links, list), "Invalid full-text link list")
    urls = []
    for link in links:
        require(
            isinstance(link, dict) and isinstance(link.get("url"), str) and link["url"],
            "Invalid full-text URL",
        )
        urls.append(link["url"])
    return {**flags, "pmcid": item.get("pmcid"), "full_text_ids": ids, "full_text_urls": urls}


def load_pairs(table, pages, only_pmid=None):
    input_by_pmid = defaultdict(list)
    for pair in table["pairs"]:
        input_by_pmid[pair["raw_pmid"]].append(pair)
    ordered = sorted(input_by_pmid, key=int)
    size = table["batch_size"]
    groups = [ordered[i : i + size] for i in range(0, len(ordered), size)]
    matched = []
    page_pins = []
    for ids, pins in zip(groups, table["pages"], strict=True):
        if only_pmid is not None and only_pmid not in ids:
            continue
        query = "SRC:MED AND (" + " OR ".join("EXT_ID:" + v for v in ids) + ")"
        query_key = digest(query.encode())
        require(query_key == pins["query_sha256"], "Unexpected enrolled query")
        page = json.loads(checked_file(pages / (query_key + ".json"), pins["response_sha256"]))
        require(page["request"]["queryString"] == query, "Request scope differs")
        items = {}
        for item in page["resultList"]["result"]:
            pmid = item["pmid"]
            require(
                item["source"] == "MED"
                and item["id"] == pmid
                and pmid in ids
                and pmid not in items,
                "Unexpected MED identity",
            )
            items[pmid] = item
        require(len(items) == page["hitCount"], "Incomplete response page")
        page_pins.append(pins)
        for pmid in ids if only_pmid is None else [only_pmid]:
            item = items.get(pmid)
            for pair in input_by_pmid[pmid]:
                doi = pair["raw_doi"]
                verified = expected_pair(doi, pmid, item)
                require(verified == pair, "Raw response and enrolled pair differ")
                if verified["status"] == "DOI_MATCH":
                    matched.append(
                        {
                            "doi": doi,
                            "pmid": pmid,
                            **flags_and_links(item),
                            "query_sha256": query_key,
                        }
                    )
    require(matched, "No exact DOI–PMID pair in the requested selection")
    return matched, page_pins


def summarize(pairs, resources):
    by_key = defaultdict(list)
    for pair in pairs:
        by_key[pair["doi"]].append(pair)
    fields = {}
    for name in FLAGS:
        group = Counter(row[name] or "missing" for row in pairs)
        fields[name] = {
            "pairs": dict(group),
            "keys_with_any_yes": sum(
                any(row[name] == "Y" for row in rows) for rows in by_key.values()
            ),
        }
    for name in ("pmcid", "full_text_ids", "full_text_urls"):
        fields[name] = {
            "pairs_with_value": sum(bool(row[name]) for row in pairs),
            "keys_with_value": sum(any(row[name] for row in rows) for rows in by_key.values()),
        }
    available = {doi: resources[doi] for doi in by_key.keys() & resources.keys()}
    holdings = {}
    for label, hosts in (("m1", ("m1",)), ("m5", ("m5",)), ("either", ("m1", "m5"))):
        counts = Counter()
        for doi, record in available.items():
            kinds = {member["kind"] for host in hosts for member in record[host]}
            if not kinds:
                continue
            counts["any_library_object"] += 1
            for kind in kinds:
                counts["kind_" + kind] += 1
            if kinds & {"pdf", "fulltext"}:
                counts["pdf_or_fulltext"] += 1
                if any(row["hasPDF"] == "Y" for row in by_key[doi]):
                    counts["held_body_and_reported_pdf"] += 1
            if "pdf" in kinds and any(row["hasPDF"] == "Y" for row in by_key[doi]):
                counts["held_pdf_and_reported_pdf"] += 1
        holdings[label] = dict(counts)
    joint = Counter(tuple(row[k] or "missing" for k in FLAGS) for row in pairs)
    return {
        "exact_pairs": len(pairs),
        "distinct_dois": len(by_key),
        "distinct_pmids": len({row["pmid"] for row in pairs}),
        "fields": fields,
        "joint_flags_by_pair": [
            {"flags": dict(zip(FLAGS, flags, strict=True)), "pairs": n}
            for flags, n in sorted(joint.items())
        ],
        "held_doi_counts": holdings,
    }


def report(table, pages, holdings, single):
    pairs, pins = load_pairs(table, pages, PILOT_PMID if single else None)
    represented = {row["doi"] for row in pairs}
    resources = holdings["resources"]
    return {
        "format": "archived-med-access/v1",
        "table_sha256": TABLE,
        "completeness_sha256": COMPLETENESS,
        "holdings_sha256": HOLDINGS,
        "phase": "pilot" if single else "full",
        "response_pages": pins,
        "pairs": pairs,
        "verified_holdings_by_doi": {
            doi: {host: resources[doi][host] for host in ("m1", "m5")}
            for doi in represented & resources.keys()
        },
        "summary": summarize(pairs, resources),
        "body_fetches": 0,
        "scientific_reviews_added": 0,
    }


def encoded(result):
    return gzip.compress(
        (
            json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode(),
        mtime=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("table", "pages", "holdings", "completeness", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--pilot", type=Path, help="Reproduce this complete pilot before processing all pairs"
    )
    args = parser.parse_args()
    table = json.loads(gzip.decompress(checked_file(args.table, TABLE)))
    proof = json.loads(checked_file(args.completeness, COMPLETENESS))
    require(
        proof["table_sha256"] == TABLE and proof["counts_by_pair"] == table["counts_by_pair"],
        "Independent scope differs",
    )
    holdings = json.loads(checked_file(args.holdings, HOLDINGS))
    pilot = report(table, args.pages, holdings, True)
    result = pilot
    if args.pilot is not None:
        require(
            args.pilot.read_bytes() == encoded(pilot), "Complete archived one-pair pilot differs"
        )
        result = report(table, args.pages, holdings, False)
        require(
            len(result["pairs"]) == proof["counts_by_pair"]["DOI_MATCH"],
            "Exact-pair denominator differs",
        )
        require(
            [r for r in result["pairs"] if r["pmid"] == PILOT_PMID] == pilot["pairs"],
            "Pilot differs in full report",
        )
    data = encoded(result)
    publish(args.out, data, allow_identical=True)
    print(digest(data), len(result["pairs"]))


if __name__ == "__main__":
    main()
