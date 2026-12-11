"""Compare two journal labels in frozen BacDive citation metadata (#321, 2026-12-11).

Stream the pinned raw download, compare numbered references with this record's
external bibliography on DOI AND PMID, then check retained MED metadata for the
two directional discrepancies. Write a private, reproducible bibliographic report.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals, pointer, references
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries, require

SAM = "Systematic and Applied Microbiology"
IJSEM = "International Journal of Systematic and Evolutionary Microbiology"
LABELS = {
    SAM: ("syst appl microbiol", SAM.lower()),
    IJSEM: ("int j syst evol microbiol", IJSEM.lower()),
}
KOCH = ("10.1099/ijs.0.65303-0", "18450699")
MED_TABLE_SHA = "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da"
# Decompressed canonical JSON from the reopened real pilot, including its MED page.
PILOT_JSON_SHA = "107fd9b30d22eb537c4b02e76fa9d6ade34e3b2557eca90139df95ec515ec2ad"
DIRECTIONS = {(SAM, IJSEM), (IJSEM, SAM)}


def venue(label):
    if not isinstance(label, str) or not label.strip():
        return "missing"
    # A numbered citation may append volume, pages and year to its journal label.
    words = " ".join(re.findall(r"[a-z]+|[0-9]+", label.lower()))
    for name, spellings in LABELS.items():
        for spelling in spellings:
            if words == spelling or re.match(re.escape(spelling) + r" [0-9]", words):
                return name
    return "other"


def item(entry, path, role):
    doi_field, pmid_field = ("doi/url", "pubmed") if role == "reference" else ("DOI", "Pubmed-ID")
    doi, pmid = entry.get(doi_field), entry.get(pmid_field)
    dois = sorted({match[3] for match in doi_literals(doi)}) if isinstance(doi, str) else []
    pmid_text = str(pmid).strip()
    valid_pmid = type(pmid) in (int, str) and re.fullmatch(r"[1-9][0-9]*", pmid_text)
    key = (dois[0], pmid_text) if len(dois) == 1 and valid_pmid else None
    data = {"pointer": path, "doi_raw": doi, "pmid_raw": pmid, "journal_raw": entry.get("journal"),
            "year_raw": entry.get("year"), "venue": venue(entry.get("journal"))}
    if role == "reference":
        data["reference_id"] = entry.get("@id")
    return key, data


def collect(index, record):
    refs = [item(entry, pointer(index, path), "reference")
            for path, entry in references(record).items() if "@id" in entry]
    bib = [item(entry, path, "bibliography")
           for group, link in nested_entries(record, "External links", f"/{index}")
           for path, entry in nested_entries(link, "literature", group)]
    return refs, bib


def joint_rows(refs, bib):
    """Count path pairs once; keep separate missing and nonmatching identifier cases."""
    events = []
    for own, peers, own_ref in ((refs, bib, True), (bib, refs, False)):
        by_key = defaultdict(list)
        for key, field in peers:
            if key:
                by_key[key].append(field)
        for key, field in own:
            if field["venue"] != SAM:
                continue
            matches = by_key.get(key) or [None]
            for peer in matches:
                if not own_ref and peer and peer["venue"] == SAM:
                    continue  # The reference-side iteration emitted this same pair.
                ref, external = (field, peer) if own_ref else (peer, field)
                if peer is None:
                    status = "no_joint_counterpart" if key else "incomplete_or_ambiguous_key"
                elif (ref["venue"], external["venue"]) in DIRECTIONS:
                    status = "specified_venue_disagreement"
                elif peer["venue"] == SAM:
                    status = "same_venue"
                else:
                    status = "other_or_missing_counterpart_venue"
                events.append({"key": key, "status": status, "reference": ref, "bibliography": external})
    return events


def med_fields(directory, table, keys):
    result = defaultdict(list)
    table_bytes = table.read_bytes()
    require(hashlib.sha256(table_bytes).hexdigest() == MED_TABLE_SHA, "Unrecognized MED table")
    inventory = json.loads(gzip.decompress(table_bytes))["pages"]
    for page in inventory:
        path = directory / (page["query_sha256"] + ".json")
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        require(page["response_sha256"] == sha, f"MED page hash mismatch: {path.name}")
        for i, row in enumerate(json.loads(data)["resultList"]["result"]):
            if row.get("source") != "MED" or row.get("id") != row.get("pmid"):
                continue
            identifiers = list(doi_literals(row.get("doi") or ""))
            if len(identifiers) != 1:
                continue
            key = (identifiers[0][3], row.get("pmid"))
            if key in keys:
                result[key].append({"query_sha256": path.stem, "page_sha256": sha, "pointer": f"/resultList/result/{i}",
                                    **{k: row.get(k) for k in ("source", "id", "pmid", "doi", "journalTitle",
                                                               "pubYear", "firstPublicationDate")}})
    return result, {"pages": len(inventory), "table_sha256": MED_TABLE_SHA}


def audit(raw, directory, table, pilot):
    records = []
    work_counts = defaultdict(Counter)
    work_records = defaultdict(set)
    statuses = Counter()
    record_count = 0
    for index, record in iter_records(raw):
        record_count += 1
        general = record["General"]
        bacdive_id = general["BacDive-ID"]
        if pilot and bacdive_id != 133:
            continue
        events = joint_rows(*collect(index, record))
        if not events:
            continue
        records.append({"record_index": index, "bacdive_id": bacdive_id,
                        "record_doi": general.get("doi"), "events": events})
        for event in events:
            statuses[event["status"]] += 1
            if event["status"] == "specified_venue_disagreement":
                key = event["key"]
                direction = "reference_SAM" if event["reference"]["venue"] == SAM else "bibliography_SAM"
                work_counts[key][direction] += 1
                work_records[key].add(index)
    require(KOCH in work_counts, "Missing Koch within-record control")
    med, page_inventory = med_fields(directory, table, work_counts)
    works = [{"doi": key[0], "pmid": key[1], "directional_pairs": work_counts[key],
              "distinct_records": len(work_records[key]), "med": med[key]}
             for key in sorted(work_counts)]
    return {"phase": "pilot" if pilot else "full", "raw_sha256": RAW_SHA,
            "records_in_raw": record_count, "med_inventory": page_inventory,
            "anchor_records": len(records), "event_counts": statuses,
            "discrepant_records": len(set().union(*work_records.values())),
            "discrepant_works": works, "records": records}


def load_verified_pilot(path):
    data = gzip.decompress(path.read_bytes())
    require(hashlib.sha256(data).hexdigest() == PILOT_JSON_SHA, "Unrecognized or incomplete pilot")
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--med-pages", type=Path, required=True)
    parser.add_argument("--med-table", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    phases = parser.add_mutually_exclusive_group(required=True)
    phases.add_argument("--pilot", action="store_true")
    phases.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    pilot = load_verified_pilot(args.verified_pilot) if args.verified_pilot else None
    report = audit(args.raw, args.med_pages, args.med_table, args.pilot)
    data = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"
    if pilot:
        current = json.loads(data)
        require(pilot["records"] == [row for row in current["records"] if row["bacdive_id"] == 133],
                "Saved pilot and full raw roles differ")
        current_med = {(r["doi"], r["pmid"]): r["med"] for r in current["discrepant_works"]}
        require(pilot["med_inventory"] == current["med_inventory"] and all(
            r["med"] == current_med[(r["doi"], r["pmid"])] for r in pilot["discrepant_works"]
        ), "Saved pilot MED source changed")
    publish(args.output, gzip.compress(data, mtime=0))


if __name__ == "__main__":
    main()
