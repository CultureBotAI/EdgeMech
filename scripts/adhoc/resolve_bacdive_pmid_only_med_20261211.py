"""Check reported MED identifiers for BacDive's PMID-only items, 2026-12-11.

Inputs are a pinned citation-object report, frozen typed DOI roster and a
SHA-256 manifest of retained Europe PMC JSON pages. Store selected public
identifier responses privately and produce one canary or full identity index.
"""

import argparse
import gzip
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import ASCII_LOWER
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from prego_native_pmid_metadata_20261210 import checked_file, digest, encoded, lite_page, require

ITEMS = "6bdb20085dac1d41e56597451589bdbd24e27739f8eb94f0545da36157286be6"
ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"


def retained_pages(path, sha, wanted):
    found = defaultdict(dict)
    for line in checked_file(path, sha).decode().splitlines():
        pin, filename = line.split("  ", 1)
        page = json.loads(checked_file(path.parent / filename, pin))
        for row in page["resultList"]["result"]:
            pmid = row.get("pmid")
            if row.get("source") == "MED" and pmid in wanted:
                require(row.get("id") == pmid, "Retained MED id and PMID disagree")
                require(pin not in found[pmid], "Duplicate MED identity in retained page manifest")
                found[pmid][pin] = row.get("doi")
    return found


def summarize(wanted, evidence, roster, known_external):
    rows = {}
    counts = Counter()
    assigned = set()
    for pmid in sorted(wanted, key=int):
        observations = evidence.get(pmid, {})
        keys = set()
        malformed = []
        for pin, value in observations.items():
            if value is None or (isinstance(value, str) and not value.strip()):
                continue
            if isinstance(value, str) and re.fullmatch(r"10\.[0-9]{4,9}/\S+", value.strip()):
                keys.add(value.strip().translate(ASCII_LOWER))
            else:
                malformed.append(pin)
        if not observations:
            status = "no_returned_med_record"
        elif malformed:
            status = "malformed_reported_doi"
        elif not keys:
            status = "med_without_reported_doi"
        elif len(keys) == 1:
            status = "one_reported_doi"
            assigned.update(keys)
        else:
            status = "multiple_reported_doi_keys"
        counts[status] += 1
        rows[pmid] = {
            "med_doi_by_response_sha256": observations,
            "malformed_doi_response_sha256": sorted(malformed),
            "status": status,
            "normalized_reported_dois": sorted(keys),
            "keys_in_literal_bacdive_roster": sorted(keys & roster),
            "previous_external_attributions": sorted(known_external.get(pmid, ())),
        }
    counts["distinct_unambiguous_reported_keys"] = len(assigned)
    counts["distinct_unambiguous_keys_in_literal_roster"] = len(assigned & roster)
    counts["distinct_unambiguous_keys_outside_literal_roster"] = len(assigned - roster)
    return rows, dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("items", "roster", "retained", "out"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--retained-sha256", required=True)
    parser.add_argument("--pilot-pmid", required=True)
    parser.add_argument("--phase", choices=("plan", "canary", "full"), required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    records = json.loads(gzip.decompress(checked_file(args.items, ITEMS)))["rows"]
    wanted = {pmid for row in records for pmid in row["pmids"]}
    require(len(wanted) == 1478 and args.pilot_pmid in wanted, "Wrong native PMID membership")
    known = defaultdict(set)
    for row in records:
        for entry in row["external_attributions"]:
            known[entry["pmid"]].add(entry["external_doi"].lower())
    roster = set(gzip.decompress(checked_file(args.roster, ROSTER)).decode().splitlines())
    require(len(roster) == 84671, "Frozen typed DOI roster differs")
    evidence = retained_pages(args.retained, args.retained_sha256, wanted)
    missing = sorted(wanted - evidence.keys(), key=int)
    require(args.pilot_pmid in missing, "Choose a genuine uncached source control")
    if args.phase == "plan":
        print(f"{len(evidence)} cached, {len(missing)} missing, {len(wanted)} total")
        return
    directory = args.out / "responses"
    directory.mkdir(exist_ok=True, parents=True, mode=0o700)
    pages = []

    def read(group, online):
        parsed, receipt = lite_page(directory, group, online)
        pages.append(receipt)
        for pmid, row in parsed.items():
            evidence[pmid][receipt["sha256"]] = row["doi"]

    def result(selected):
        by_pmid, summary = summarize(selected, evidence, roster, known)
        return encoded(
            {
                "source_items_sha256": ITEMS,
                "literal_roster_sha256": ROSTER,
                "retained_manifest_sha256": args.retained_sha256,
                "pilot_pmid": args.pilot_pmid,
                "pages": pages,
                "by_pmid": by_pmid,
                "summary": summary,
            }
        )

    read([args.pilot_pmid], args.fetch and args.phase == "canary")
    require(args.pilot_pmid in evidence, "Live pilot returned no MED record")
    pilot = result({args.pilot_pmid})
    pilot_path = args.out / "pilot.json"
    if args.phase == "canary":
        publish(pilot_path, pilot, allow_identical=True)
        return
    confirm_saved_pilot(pilot_path, pilot)
    remaining = [pmid for pmid in missing if pmid != args.pilot_pmid]
    for start in range(0, len(remaining), 100):
        if args.fetch:
            time.sleep(1)
        read(remaining[start : start + 100], args.fetch)
    data = result(wanted)
    publish(args.out / "full.json", data, allow_identical=True)
    print(json.loads(data)["summary"], digest(data))


if __name__ == "__main__":
    main()
