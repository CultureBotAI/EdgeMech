"""Measure secondary-index abstract availability for the 47 unfilled #814 DOI keys.

Join a frozen report and registry titles, then verify dated, per-DOI index receipts.
Write a private bibliographic result. No abstract prose or paper bodies are kept.
December 10, 2026.
"""

import argparse
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError

from bacdive_exception_article_inventory_20261210 import PINS, encoded, title_key
from bacdive_private_report_20261210 import publish
from check_bacdive_deleted_doi_index_20261210 import FIRST as EARLIER_DOI
from check_bacdive_deleted_doi_index_20261210 import LiveIndexResponseError, lookup
from field_med_abstract_access_20261210 import read_json
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

BASELINE = "d52c96350b1e41d6a00da1c218ddd7951725ff3db52fb6e25e9dbd000e297221"
FRONTMATTER = "7d7d0322b1c1675ec3d022dc3ec9a1ea0da66212d8296638b8b438759a067fff"
FIRST = "10.1099/00207713-30-1-53"
SECOND = "10.1007/bf00305357"
SECOND_FRONTMATTER = "85658b42ac79d6639062e3603fd9ec3e31ab74b36c9e428a9bfbeeedc971eb1b"
EARLIER_POSITIVE = "b4f0b3dba2027b0034fa5e555c75ab0e854fd20fa82fc4518206fe8b3e0b14c1"


def select(root):
    previous = json.loads(checked_file(root / "bacdive-exception-article-access-20261210/final.json", BASELINE))
    registry = read_json(root, PINS["registry"])["records"]
    chosen = {}
    for literal, row in previous["rows"].items():
        if row["access_status"] != "no_text_located_in_checked_sources":
            continue
        identity = registry[literal]["metadata"]
        require(literal == row["work"] == identity["doi"] and row["group"] == "no_same_item_pmid"
                and row["historical_pmid"] is None and row["record_local_field_mentions"] > 0,
                "Unexpected residual DOI or citation role")
        require(identity["titles"] and any(title_key(t) for t in identity["titles"]), "Missing registry title")
        chosen[literal] = {"literal": literal, "work": row["work"], "registry_titles": identity["titles"],
                           "historical_pmid": row["historical_pmid"], "typed_mentions": row["typed_mentions"],
                           "record_local_field_mentions": row["record_local_field_mentions"]}
    require(len(chosen) == 47 and FIRST in chosen, "Unexpected 47-key enrollment")
    return chosen


def classify(observation, titles):
    status = observation["status"]
    if status == 404:
        return "index_record_not_found"
    if status != 200:
        return "provider_request_failed"
    if not observation["exact_doi"] or not observation["paper_id"]:
        return "returned_work_identity_unresolved"
    title = title_key(observation["title"])
    if not title or not any(title == title_key(value) for value in titles):
        return "returned_title_identity_unresolved"
    if observation["abstract_sha256"]:
        return "exact_work_abstract_returned"
    return "exact_work_no_substantive_abstract_returned"


def receipt_time(cache, observation, capture):
    source_file = cache / (digest(observation["request"].encode()) + ".json")
    stamp_file = source_file.with_suffix(".observed.json")
    if not stamp_file.exists():
        require(capture, "Missing original local receipt timestamp")
        stamp = {"receipt_sha256": observation["receipt_sha256"],
                 "saved_utc": datetime.fromtimestamp(source_file.stat().st_mtime, timezone.utc).isoformat()}
        publish(stamp_file, encoded(stamp))
    stamp = json.loads(stamp_file.read_bytes())
    require(stamp["receipt_sha256"] == observation["receipt_sha256"], "Timestamp refers to another response")
    return stamp["saved_utc"]


def measure(case, cache, online, capture_times=False):
    doi = case["work"]
    failure = cache / (digest(doi.encode()) + ".failure.json")
    if failure.exists():
        error = json.loads(failure.read_bytes())
    else:
        try:
            observation = lookup(doi, cache, online)
        except (URLError, TimeoutError, LiveIndexResponseError) as exc:
            require(online, "Offline replay cannot create a network failure receipt")
            details = exc.details if isinstance(exc, LiveIndexResponseError) else {"error_type": type(exc).__name__}
            error = {"work": doi, **details}
            publish(failure, encoded(error))
        else:
            return {**case, "state": classify(observation, case["registry_titles"]),
                    "source": observation, "local_receipt_saved_utc": receipt_time(cache, observation, online or capture_times)}
    require(error["work"] == doi, "Transport failure belongs to another DOI")
    return {**case, "state": "provider_request_failed", "source": error, "failure_receipt_sha256": digest(failure.read_bytes())}


def report(rows, scope):
    result = {"rows": rows, "counts": dict(Counter(r["state"] for r in rows.values())), "scope": scope,
            "provider": "Semantic Scholar Academic Graph API v1", "prior_report_sha256": BASELINE,
            "registry_sha256": PINS["registry"][1], "publisher_frontmatter_sha256": FRONTMATTER,
            "scientific_assessments_added": 0}
    if SECOND in rows:
        result["second_control_frontmatter_sha256"] = SECOND_FRONTMATTER
    return result


def verify_positive_control(root):
    directory = root / "bacdive-exception-article-access-20261210"
    saved = json.loads(checked_file(directory / "s2-one-bound.json", EARLIER_POSITIVE))[EARLIER_DOI]
    observation = lookup(EARLIER_DOI, directory / "semantic-scholar", False)
    require(all(saved[k] == v for k, v in observation.items()), "Earlier positive response receipt differs")
    titles = [w["title"] for w in saved["bibliography"]]
    require(classify(observation, titles) == "exact_work_abstract_returned", "Missing positive API control")


def run(cases, cache, online, verified_pilot, pilot_doi, capture_times=False):
    pilot = measure(cases[pilot_doi], cache, online and not verified_pilot, capture_times)
    rows = {pilot_doi: pilot}
    if not verified_pilot:
        return report(rows, "single")
    require(json.loads(verified_pilot.read_bytes()) == report(rows, "single"), "Saved pilot differs from replay")
    require(pilot["state"] in {"exact_work_abstract_returned", "exact_work_no_substantive_abstract_returned"},
            "In-cohort pilot must identify the registered work")
    paused = False
    for doi in sorted(set(cases) - {pilot_doi}):
        if paused:
            rows[doi] = {**cases[doi], "state": "unqueried_after_provider_stop", "source": None}
            continue
        if online:
            time.sleep(2)
        item = measure(cases[doi], cache, online, capture_times)
        rows[doi] = item
        paused = item["state"] == "provider_request_failed"
    result = report(rows, "full")
    result["separate_positive_control_sha256"] = EARLIER_POSITIVE
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "directory", "out"):
        ap.add_argument("--" + name, required=True, type=Path)
    ap.add_argument("--online", action="store_true")
    ap.add_argument("--verified-pilot", type=Path)
    ap.add_argument("--pilot", choices=(FIRST, SECOND), default=FIRST)
    ap.add_argument("--capture-original-mtimes", action="store_true",
                    help="Record timestamps of the original, still-local receipts for portable offline replay")
    args = ap.parse_args()
    checked_file(args.directory / "PILOT-FRONTMATTER.md", FRONTMATTER)
    if args.pilot == SECOND or args.verified_pilot:
        checked_file(args.directory / "SECOND-CONTROL-FRONTMATTER.md", SECOND_FRONTMATTER)
    if args.verified_pilot:
        verify_positive_control(args.root)
    result = run(select(args.root), args.directory / "responses", args.online, args.verified_pilot, args.pilot,
                 args.capture_original_mtimes)
    publish(args.out, encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
