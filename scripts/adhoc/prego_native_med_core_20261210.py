"""Measure PREGO-native MED abstract availability after #823 and #826, 2026-12-10.

Read the private verified cohorts, reuse previously held text, and archive anonymous
CORE pages. Emit a private report of evidence hashes and exact occurrence unions.
"""

import argparse
import fcntl
import gzip
import time
import unicodedata
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import PAGE_SIZE, read_json, read_page, records
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from measure_bacdive_residual_med_abstracts_20261210 import ArticleText
from prego_native_pmid_metadata_20261210 import PINS
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

NATIVE = PINS["native"]
LITE = ("prego-native-pmid-metadata-20261210/full.json.gz",
        "12b3c602d8e3a975cf8d7093df6830f64d6362fdf9201d2f3b45f7a76474b22d")
HELD = ("prego-native-prior-abstracts-20261210/confirmed.json",
        "5e7a7b54157c87ab5275d88abe04396551f2fb3a2619f18e2c287b38abb134eb")
PILOT = "18830279"
PILOT_ROW = (17603767, "34f0d2bf39d7ea31564e0616709075da748d119a76411c0035f9cd5ebf3c4ee6")


def field_status(item, value):
    if value is None:
        return "FIELD_NULL" if "abstractText" in item else "FIELD_ABSENT"
    require(isinstance(value, str), "Expected an abstract string or null")
    parser = ArticleText()
    parser.feed(value)
    parser.close()
    plain = " ".join(parser.parts).strip()
    if not plain:
        return "EMPTY_TEXT"
    key = "".join(c for c in unicodedata.normalize("NFKC", plain).casefold() if c.isalnum())
    placeholders = {"", "abstract", "summary", "noabstractavailable", "noabstract",
                    "noabstractisavailable", "abstractnotavailable", "notavailable", "na", "none"}
    for heading in ("abstract", "summary"):
        if key.removeprefix(heading) in placeholders:
            return "PLACEHOLDER"
    return "TEXT"


def observation(item, page_sha):
    record = {"format": "europe_pmc_med_core", "source_sha256": page_sha,
              "abstract_sha256": None, "abstract_characters": None}
    if item is None:
        return {**record, "status": "MED_NOT_RETURNED"}
    value = item.get("abstractText")
    state = field_status(item, value)
    if state == "TEXT":
        record.update(abstract_sha256=digest(value.encode()), abstract_characters=len(value.strip()))
    else:
        record["abstract_characters"] = 0
    return {**record, "status": state, "doi": item.get("doi"), "pmcid": item.get("pmcid"),
            "license": item.get("license"), "open_access_flag": item.get("isOpenAccess")}


def one_page(directory, group, fetch):
    _, proof = read_page(directory, group, fetch)
    _, items = records(checked_file(directory / proof["response_file"], proof["sha256"]))
    found = {item["pmid"]: item for item in items}
    return {p: observation(found.get(p), proof["sha256"]) for p in group}, proof


def coverage(rows, prior, acquired):
    by_status = Counter()
    result = []
    for row in rows:
        ids = row["source_pmids"]
        old = [p for p in ids if p in prior]
        added = [p for p in ids if p in acquired]
        status = ("both" if old and added else "prior_only" if old else
                  "additional_only" if added else "no_measured_text")
        by_status[status] += 1
        result.append({**row, "prior_pmids_with_text": old, "additional_pmids_with_text": added})
    return result, dict(by_status)


def blob(data):
    return gzip.compress(encoded(data), mtime=0)


def complete(args, native, lite, enrolled, prior, directory, rows, first):
    held = read_json(args.root, HELD)["articles"]
    require(held.keys() <= enrolled and not held.keys() & rows.keys(),
            "Reused and queried scopes overlap or leave the enrollment")
    for pmid, item in held.items():
        checked_file(args.root / item["path_relative_to_B"], item["source_sha256"])
        require(item["abstract_characters"] > 0 and item["abstract_sha256"],
                "Missing retained abstract evidence")
        rows[pmid] = {**item, "status": "TEXT", "format": item["source_format"]}
    remaining = sorted(enrolled - rows.keys(), key=int)
    pages = [first]
    for i in range(0, len(remaining), PAGE_SIZE):
        if args.fetch:
            time.sleep(1)
        found, proof = one_page(directory, remaining[i:i + PAGE_SIZE], args.fetch)
        rows.update(found)
        pages.append(proof)
    require(rows.keys() == enrolled, "MED coverage differs from #826")
    for pmid, row in rows.items():
        observations = lite["articles"][pmid]["observations"]
        row["earlier_med_observations"] = {
            sha: {"doi": previous["doi"], "pmcid": previous["pmcid"]}
            for sha, previous in observations.items()}
    additional = {p for p, a in rows.items() if a["status"] == "TEXT"}
    occurrences, counts = coverage(native["occurrences"], prior, additional)
    previous_covered = counts.get("both", 0) + counts.get("prior_only", 0)
    require(len(occurrences) == 5360 and previous_covered == 595, "Prior occurrence union changed")
    report = {"input_sha256": dict(native=NATIVE[1], lite=LITE[1], held=HELD[1]),
              "articles": rows, "query_pages": pages, "occurrences": occurrences,
              "new_query_statuses": dict(Counter(row["status"] for p, row in rows.items()
                                                 if p not in held)),
              "pmids": {"prior": len(prior), "retained_additional": len(held),
                        "queried_with_text": len(additional - held.keys()),
                        "union_with_text": len(prior | additional)},
              "occurrences_by_text_scope": counts,
              "occurrences_in_union": previous_covered + counts.get("additional_only", 0),
              "scientific_assessments_added": 0}
    data = blob(report)
    publish(args.out / "full.json.gz", data, allow_identical=True)
    print("Full", digest(data), report["pmids"], counts, report["new_query_statuses"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scope", choices=("plan", "pilot", "full"), required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    native = read_json(args.root, NATIVE)
    lite = read_json(args.root, LITE)
    enrolled = set(lite["articles"])
    prior = {p for p, a in native["by_native_pmid"].items() if a["observed_text"]}
    require(len(enrolled) == 1652 and len(prior) == 347 and not enrolled & prior
            and enrolled | prior == native["by_native_pmid"].keys(), "PREGO cohort changed")
    pilot_row, = [r for r in native["occurrences"] if r["source_pmids"] == [PILOT]]
    require((pilot_row["ordinal"], pilot_row["row_sha256"]) == PILOT_ROW and PILOT in enrolled,
            "Pilot original changed")
    if args.scope == "plan":
        print("Native PMIDs", len(enrolled), "previously measured", len(prior),
              "pilot", PILOT, "ordinal", pilot_row["ordinal"])
        return
    directory = args.out / "responses"
    directory.mkdir(mode=0o700, exist_ok=True)
    with (args.out / "reader.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows, first = one_page(directory, [PILOT], args.fetch and args.scope == "pilot")
        require(rows[PILOT]["status"] == "TEXT" and rows[PILOT]["doi"] == "10.1038/ismej.2008.87",
                "Pilot needs an exact article and nonempty abstract")
        pilot = blob({"source_sha256": [NATIVE[1], LITE[1]], "occurrence": pilot_row,
                      "articles": rows, "query": first})
        if args.scope == "pilot":
            publish(args.out / "pilot.json.gz", pilot, allow_identical=True)
            print("Pilot", digest(pilot), rows[PILOT]["abstract_characters"], "abstract characters")
            return
        confirm_saved_pilot(args.out / "pilot.json.gz", pilot)
        complete(args, native, lite, enrolled, prior, directory, rows, first)


if __name__ == "__main__":
    main()
