"""Compare new DSMZ DOI literals with Crossref and Europe PMC MED, 2026-12-10.

Read the pinned current-reference results, original DOI inventory and private
catalogue snapshot. Persist request/response metadata before each offline replay.
"""

import argparse
import gzip
import html
import json
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

CURRENT = "7240896de3e6c365b49df321adad69bb99b772f2609229c8e952d4208fdbd39c"
JOINED = "4c0967b89ad1e4843a1351a88d13f83af0aac45400b9c077df61ced98b44108b"
ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
STOCK = "04db12f82107a56ee3778c1b679fc1564888ebd275ab6df75c09b45cf83be1fc"
PILOT = "10.1099/ijs.0.001420-0"
SAVED_PILOT = "af2eb1050991190f4cc3c4d033510a87e42f7b4c4376a8541931031382afdd0c"
SOURCE_PINS = {
    1: "59c186d2c09c84ce00d11b73497152b650a91ff9b2854dc3b188ec484ff4903e",
    55: "8f9c725bd1917b9feba075941361835ffc1328ded462c058bb1abbe1620ccdbe",
}
PROVIDERS = {
    "crossref": "https://api.crossref.org/works",
    "epmc_med": "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
}


def url_for(provider, keys):
    if provider == "crossref":
        params = {
            "filter": ",".join("doi:" + k for k in keys),
            "select": "DOI,type,title",
            "rows": 200,
        }
    else:
        terms = " OR ".join(f'DOI:"{k}"' for k in keys)
        params = {
            "query": f"SRC:MED AND ({terms})",
            "resultType": "lite",
            "format": "json",
            "pageSize": 200,
        }
    return PROVIDERS[provider] + "?" + urlencode(params)


def parse(provider, data, keys):
    obj = json.loads(data)
    if provider == "crossref":
        require(
            obj["message-type"] == "work-list" and obj["status"] == "ok",
            "Unexpected registry response",
        )
        entries, count = obj["message"]["items"], obj["message"]["total-results"]
    else:
        entries, count = obj["resultList"]["result"], obj["hitCount"]
    require(
        isinstance(entries, list) and type(count) is int and count == len(entries),
        "Incomplete or wrongly typed provider results",
    )
    by_key = defaultdict(list)
    for row in entries:
        if provider == "crossref":
            key = row["DOI"].lower()
            require(
                row["type"] and isinstance(row["title"], list) and len(row["title"]) == 1,
                "Invalid registry title or type",
            )
            item = {"doi": row["DOI"], "resource_type": row["type"], "title": row["title"][0]}
        else:
            key = row["doi"].lower()
            require(
                row["source"] == "MED" and row["id"] == row["pmid"] and row["pmid"].isdigit(),
                "Unexpected MED record identity",
            )
            item = {"doi": row["doi"], "pmid": row["pmid"], "title": row["title"]}
        require(
            key in keys and isinstance(item["title"], str) and item["title"].strip(),
            "Provider returned an unexpected identity",
        )
        require(item not in by_key[key], "Duplicate exact provider result")
        by_key[key].append(item)
    return by_key


def page(folder, provider, keys, network):
    url = url_for(provider, keys)
    stem = provider + "-" + digest(url.encode())
    info = folder / (stem + ".json")
    body = folder / (stem + ".response")
    if not info.exists():
        require(network, "Missing retained request")
        request = Request(
            url,
            headers={
                "User-Agent": "EdgeMech-bibliographic-audit/1.0",
                "Accept": "application/json",
            },
        )
        with urlopen(request, timeout=50) as response:
            require(
                response.status == 200 and response.geturl() == url,
                "Unexpected provider response URL/status",
            )
            data = response.read(2_000_001)
        require(len(data) <= 2_000_000, "Unexpectedly large response")
        parse(provider, data, keys)
        receipt = {
            "url": url,
            "provider": provider,
            "input_dois": keys,
            "bytes": len(data),
            "sha256": digest(data),
            "received_utc": datetime.now(timezone.utc).isoformat(),
        }
        publish(body, data, allow_identical=True)
        publish(info, encoded(receipt))
        time.sleep(0.4)
    receipt = json.loads(info.read_bytes())
    require(
        receipt["url"] == url and receipt["input_dois"] == keys and receipt["provider"] == provider,
        "Retained request differs",
    )
    data = checked_file(body, receipt["sha256"])
    require(len(data) == receipt["bytes"], "Wrong retained size")
    return parse(provider, data, keys), receipt


def normalize_title(value):
    text = re.sub(r"<[^>]+>", "", html.unescape(value))
    return " ".join(text.casefold().split()).rstrip(".")


def classify(registry, med):
    if len(registry) > 1 or len(med) > 1:
        return "MULTIPLE_IDENTITIES"
    if registry and med:
        return (
            "REGISTERED_MED_TITLE_AGREES"
            if normalize_title(registry[0]["title"]) == normalize_title(med[0]["title"])
            else "REGISTERED_MED_TITLES_DIFFER"
        )
    if registry:
        return "REGISTERED_NO_MED_RESULT"
    return "MED_ONLY" if med else "NEITHER_EXACT_LOOKUP_RETURNED"


def local(name, sha):
    return json.loads(checked_file(name, sha))


def audit(args):
    expected = local(args.verified_pilot, SAVED_PILOT) if args.verified_pilot else None
    source = local(args.base / "bacdive-current-reference-3527-20261210/full.json", CURRENT)
    joined = local(args.base / "bacdive-current-reference-3527-20261210/joined-full.json", JOINED)
    require(joined["current_lookup_sha256"] == CURRENT, "Current lookup dependency differs")
    roster = checked_file(
        args.base / "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz", ROSTER
    )
    typed = set(gzip.decompress(roster).decode().splitlines())
    all_keys = {r["unique_doi"] for r in source["references"].values()}
    residual = sorted(all_keys - typed)
    require(
        len(typed) == 84671
        and len(all_keys) == 3527
        and len(residual) == 55
        and PILOT == residual[0],
        "Unexpected population",
    )
    keys = residual[:1] if args.pilot else residual
    stock = local(args.stock, STOCK)
    roles = defaultdict(list)
    dataset = defaultdict(list)
    for row in joined["rows"]:
        cell = row["dataset_article_doi"]
        if cell in keys:
            dataset[cell].append({"ordinal": row["ordinal"], "tier": row["dataset_tier"]})
        for k in set(row["current_candidate_dois"]).intersection(keys):
            roles[k].append(
                {
                    "ordinal": row["ordinal"],
                    "occurrence_id": row["occurrence_id"],
                    "row_sha256": row["row_sha256"],
                    "family": row["family"],
                    "current_resolution": row["current_resolution"],
                    "dataset_tier": row["dataset_tier"],
                    "dataset_article_doi": cell,
                    "strict_article_agreement": row["current_equals_strict_dataset_article"],
                    "own_frozen_bibliography": row["current_candidate_bibliography_on_own_record"][
                        k
                    ],
                }
            )
    resources = defaultdict(list)
    for sha, record in stock.items():
        for k in set(keys).intersection(
            v[4:].lower() for v in record["identifiers"] if v.startswith("doi:")
        ):
            resources[k].append(
                {
                    "record_sha256": sha,
                    "object_sha256": record["object_sha256"],
                    "kind": record["kind"],
                    "size_bytes": record["size_bytes"],
                }
            )
    receipts, results = [], {}
    groups = [keys[:1]] + [keys[i : i + 12] for i in range(1, len(keys), 12)]
    for group in groups:
        by = {}
        for provider in PROVIDERS:
            by[provider], receipt = page(args.folder, provider, group, args.network)
            receipts.append(receipt)
        for k in group:
            crossref, med = by["crossref"].get(k, []), by["epmc_med"].get(k, [])
            results[k] = {
                "crossref": crossref,
                "epmc_med": med,
                "identity_status": classify(crossref, med),
                "current_reference_ids": [
                    n for n, r in source["references"].items() if r["unique_doi"] == k
                ],
                "current_originals": roles[k],
                "dataset_occurrences_anywhere_in_775": dataset[k],
                "current_m1_catalogue_entries": resources[k],
            }
        if expected and group == [PILOT]:
            require(
                expected["by_doi"] == {PILOT: results[PILOT]}
                and expected["queries"] == receipts
                and results[PILOT]["identity_status"] == "REGISTERED_MED_TITLE_AGREES",
                "Saved canary differs",
            )
    material = [
        {k: rec[k] for k in ("provider", "sha256", "url", "input_dois")} for rec in receipts
    ]
    require(digest(encoded(material)) == SOURCE_PINS[len(keys)], "Dated provider sources differ")
    report = {
        "current_lookup_sha256": CURRENT,
        "joined_sha256": JOINED,
        "typed_roster_sha256": ROSTER,
        "m1_stock_sha256": STOCK,
        "earlier_two_host_measurement": "outside_frozen_roster",
        "queries": receipts,
        "by_doi": results,
        "new_assessments": 0,
        "identity_counts": dict(Counter(row["identity_status"] for row in results.values())),
    }
    if expected:
        report["pilot_sha256"] = SAVED_PILOT
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "folder", "stock", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pilot", action="store_true")
    group.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--network", action="store_true")
    args = parser.parse_args()
    report = audit(args)
    blob = encoded(report)
    publish(args.out, blob)
    print(digest(blob), len(report["by_doi"]), report["identity_counts"])


if __name__ == "__main__":
    main()
