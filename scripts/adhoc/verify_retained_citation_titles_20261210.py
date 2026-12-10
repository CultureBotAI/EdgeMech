"""Reopen reviewed bibliographic candidates against retained registry records, 2026-12-10.

The historical resolution, local registry ledger and manual title-review manifest
are inputs. Output is a private citation map for the MicrobeDecoder literature
audit. A surviving candidate is a bibliographic identification only.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

from nonblind_six_axis_coverage_20261209 import private_readback
from prepare_bacdive_citation_20261208 import encoded, save_once

EXPECTED = {
    "history": "6cd06e897902c6dd0b260612d10397bfc367c1586d8ce3c879132e09db7b2791",
    "ledger": "4c53fa90d0e02968f605c51ea9d21cdf940cb6c0d6301a69a80beb67214517c9",
    "review": "98722e1a711ebdb0320aba281857aa0c3222ad3d8127c0a5f6e003aa77979cba",
}


def checked(path, pin):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError("Source checksum mismatch")
    return data


def record(cache, ledger, number):
    name = f"{number}.json"
    pin = ledger[str(number)]
    raw = json.loads(checked(cache / name, pin))
    if raw["id"] != number:
        raise ValueError("Registry identity mismatch")
    return {
        "relative_path": name,
        "sha256": pin,
        "doi": raw["publication_doi"].lower(),
        "pmid": raw.get("publication_pmid"),
        "reference": raw["publication_text"],
    }


def project(candidate, matching, correction, cache, ledger):
    key = candidate["resolved_doi"].removeprefix("doi:").lower()
    outcome = "outside_independent_title_sources"
    primary = None
    article_number = None
    sources = []
    if key in matching:
        sources = [record(cache, ledger, number) for number in matching[key]]
        if not sources or any(
            s["doi"] != key or "corrigendum" in s["reference"].lower() for s in sources
        ):
            raise ValueError("Reviewed original and retained registry disagree")
        primary = key
        outcome = "independently_matched_primary_citation_title"
    elif key in correction:
        entry = correction[key]
        source = record(cache, ledger, entry["record_id"])
        sources = [source]
        if "corrigendum" not in candidate["matched_title"].lower():
            raise ValueError("Missing historical correction-title evidence")
        if entry["role"] == "registered_correction":
            article_number = entry["original_article_number"]
            if source["doi"] != key or "corrigendum" not in source["reference"].lower():
                raise ValueError("Wrong correction authority")
            if (
                article_number not in source["reference"]
                or article_number not in candidate["source_citation"]
            ):
                raise ValueError("Original article number missing in correction or original")
        elif entry["role"] == "registered_primary":
            if source["doi"] == key or "corrigendum" in source["reference"].lower():
                raise ValueError("Replacement primary is the correction")
            primary = source["doi"]
        else:
            raise ValueError("Unknown correction authority")
        outcome = "historical_candidate_is_correction"
    return {
        "historical_candidate_doi": key,
        "historical_matched_title": candidate["matched_title"],
        "native_reference": candidate["source_citation"],
        "historical_assigned_occurrences": candidate["edge_count"],
        "historical_match_method": candidate["match_method"],
        "disposition": outcome,
        "independently_identified_original_doi": primary,
        "original_article_number_in_correction": article_number,
        "sources": sources,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*EXPECTED, "cache", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one-doi")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    history = json.loads(checked(args.history, EXPECTED["history"]))["resolutions"]
    review = json.loads(checked(args.review, EXPECTED["review"]))
    ledger_rows = csv.DictReader(
        io.StringIO(checked(args.ledger, EXPECTED["ledger"]).decode()), delimiter="\t"
    )
    ledger = {
        r["record_no"]: r["sha256"]
        for r in ledger_rows
        if r["kind"] == "api" and r["state"] == "present"
    }
    matching, correction = review["matching_title_records"], review["correction_records"]
    candidates = {r["resolved_doi"].removeprefix("doi:").lower(): r for r in history}
    if (
        len(candidates) != len(history)
        or set(matching) & set(correction)
        or not (matching.keys() | correction.keys()) <= candidates.keys()
    ):
        raise ValueError("Candidate or reviewed key inventory differs")

    def make(keys):
        rows = [project(candidates[k], matching, correction, args.cache, ledger) for k in keys]
        return {
            "source_sha256": EXPECTED,
            "counts": dict(Counter(r["disposition"] for r in rows)),
            "rows": rows,
        }

    if args.one_doi is not None:
        if args.one_doi not in matching:
            raise ValueError("The source canary needs a reviewed registry title")
        result = make([args.one_doi])
    else:
        saved = json.loads(args.verified_pilot.read_bytes())["rows"]
        if len(saved) != 1 or saved[0]["historical_candidate_doi"] not in matching:
            raise ValueError("Wrong pilot scope")
        private_readback(args.verified_pilot, encoded(make([saved[0]["historical_candidate_doi"]])))
        result = make(sorted(candidates))
    data = encoded(result)
    save_once(args.out, data)
    private_readback(args.out, data)


if __name__ == "__main__":
    main()
