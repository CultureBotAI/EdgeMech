"""Compare unresolved BacDive citations with archived MED coordinates for #321 (2026-12-11).

Read a pinned item table, NCBI ESummary pages and Europe PMC MED pages. Emit
candidate positions and input identities as JSON. The output assigns no DOIs.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
from collections import defaultdict
from copy import copy
from pathlib import Path


def checked(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Digest mismatch: {path}")
    return raw


def coordinates(serials, date, volume, pages):
    """Keep exact ISSN, leading year, first page/e-locator and the reported volume."""
    year = re.match(r"^(\d{4})(?:\b|$)", date or "")
    volume = (volume or "").strip().casefold()
    first = re.split(r"[-–—,]", (pages or "").strip(), maxsplit=1)[0].strip().casefold()
    if not year or not re.fullmatch(r"[a-z]*\d+[a-z]*", first):
        return set()
    return {
        (issn.upper(), year[1], first, volume)
        for raw in serials for issn in [raw.strip()]
        if re.fullmatch(r"\d{4}-\d{3}[\dXx]", issn)
    }


def check_bibliography_pointer(row):
    record = row["record_pointer"]
    base = f"{record}/External links/literature"
    location = re.fullmatch(re.escape(base) + r"(?:/(?:0|[1-9][0-9]*))?", row["item_pointer"])
    if (row["native_role"] != "bibliography" or not re.fullmatch(r"/[0-9]+", record)
            or not location):
        raise ValueError(f"Unexpected native bibliography locator: {row['item_pointer']}")


def med_id_error(row):
    doi = row["doi"]
    if not isinstance(doi, str) or not re.fullmatch(r"10\.[0-9]{4,9}/\S+", doi):
        return "invalid_doi"
    pmid = row.get("pmid")
    if not isinstance(pmid, str) or not re.fullmatch(r"[1-9][0-9]*", pmid) or row.get("id") != pmid:
        return "unverified_pmid"
    return None


def targets(args, items_path, summaries_path):
    rows = csv.DictReader(io.StringIO(gzip.decompress(
        checked(items_path, args.items_sha)).decode()), delimiter="\t")
    pointers = set()
    records = {}
    for row in rows:
        pointer = row["item_pointer"]
        if pointer in pointers:
            raise ValueError(f"Repeated native citation pointer: {pointer}")
        pointers.add(pointer)
        uid = row["pmid"]
        if row[args.doi_column] or (args.only_pmid and uid != args.only_pmid):
            continue
        check_bibliography_pointer(row)
        entry = records.setdefault(uid, {"items": [], "source_sha256": row["pubmed_response_sha256"],
                                         "coordinates": [], "candidates": []})
        if entry["source_sha256"] != row["pubmed_response_sha256"]:
            raise ValueError(f"Conflicting native PubMed pins for {uid}")
        entry["items"].append(pointer)
    if not records:
        raise ValueError("No selected native items")

    keys = defaultdict(set)
    manifest = json.loads(checked(summaries_path, args.summaries_sha))
    seen = set()
    for page in manifest["pages"]:
        selected = records.keys() & page["requested"]
        if not selected:
            continue
        raw = checked(summaries_path.parent / "responses" / page["file"], page["sha256"])
        result = json.loads(raw)["result"]
        for uid in sorted(selected):
            entry = records[uid]
            source = result[uid]
            pubmed_ids = [x["value"] for x in source["articleids"] if x["idtype"] == "pubmed"]
            if (uid in seen or source["uid"] != uid or pubmed_ids != [uid]
                    or result["uids"].count(uid) != 1 or entry["source_sha256"] != page["sha256"]
                    or manifest["by_pmid"][uid]["response_sha256"] != page["sha256"]):
                raise ValueError(f"Inconsistent ESummary identity for {uid}")
            seen.add(uid)
            fields = ("title", "vernaculartitle", "fulljournalname", "issn", "essn",
                      "pubdate", "volume", "issue", "pages")
            entry["pubmed"] = {f: source[f] for f in fields}
            coords = coordinates((source["issn"], source["essn"]), source["pubdate"],
                                 source["volume"], source["pages"])
            entry["coordinates"] = sorted(coords)
            for key in coords:
                keys[key[:3]].add(uid)
    if records.keys() != seen:
        raise ValueError(f"Missing ESummary records: {sorted(records.keys() - seen)}")
    return records, keys


def compare(args):
    records, keys = targets(args, args.items, args.summaries)
    med = json.loads(gzip.decompress(checked(args.med, args.med_sha)))
    expected_pmid, expected_doi, serial, year, volume, page = args.control
    control_keys = coordinates([serial], year, volume, page)
    if not control_keys:
        raise ValueError("Invalid positive control coordinates")
    control = []
    rejected = {"invalid_doi": 0, "unverified_pmid": 0}
    positions = usable = with_volume = 0
    fields = ("pmid", "doi", "title", "journalIssn", "pubYear", "journalVolume", "issue",
              "pageInfo", "journalTitle", "authorString")
    for evidence in med["pages"]:
        sha = evidence["response_sha256"]
        path = args.med.parent / "pages" / (evidence["query_sha256"] + ".json")
        response = json.loads(checked(path, sha))
        for index, row in enumerate(response["resultList"]["result"]):
            if row.get("source") != "MED" or not row.get("doi"):
                continue
            reason = med_id_error(row)
            if reason:
                rejected[reason] += 1
                continue
            positions += 1
            coords = coordinates((row.get("journalIssn") or "").split(";"), row.get("pubYear"),
                                 row.get("journalVolume"), row.get("pageInfo"))
            usable += bool(coords)
            with_volume += any(key[3] for key in coords)
            loc = {"source_sha256": sha, "result_index": index}
            if (row.get("pmid") == expected_pmid and row["doi"] == expected_doi
                    and control_keys & coords):
                control.append(loc)
            for uid in sorted({uid for k in coords for uid in keys.get(k[:3], ())}):
                volume_agrees = any(key[3] and key in coords for key in records[uid]["coordinates"])
                records[uid]["candidates"].append({
                    **loc, "volume_also_matches": volume_agrees, "med": {f: row.get(f) for f in fields},
                })
    if len(control) != 1:
        raise ValueError(f"Expected one positive control position, found {len(control)}")
    return {
        "input_sha256": {"items": args.items_sha, "esummary": args.summaries_sha, "med": args.med_sha},
        "control": {"selectors": args.control, "positions": control},
        "rejected_med_positions_with_reported_doi": rejected,
        "med_pages": len(med["pages"]), "med_doi_positions": positions, "med_usable_positions": usable,
        "med_positions_with_volume": with_volume,
        "selected_pmids": len(records), "selected_items": sum(len(r["items"]) for r in records.values()),
        "usable_pmids": sum(bool(r["coordinates"]) for r in records.values()),
        "pmids_with_volume": sum(any(k[3] for k in r["coordinates"]) for r in records.values()),
        "candidate_pmids_with_matching_volume": sum(
            any(c["volume_also_matches"] for c in r["candidates"]) for r in records.values()),
        "candidate_pmids": sum(bool(r["candidates"]) for r in records.values()), "by_pmid": records,
    }


def compare_with_pilot(args):
    if args.only_pmid:
        return compare(args)
    pilot = json.loads(args.pilot.read_bytes())
    if pilot.get("selected_pmids") != 1 or len(pilot["by_pmid"]) != 1:
        raise ValueError("Expected a saved single-PMID pilot")
    verify = copy(args)
    verify.only_pmid = next(iter(pilot["by_pmid"]))
    if json.dumps(compare(verify), sort_keys=True) != json.dumps(pilot, sort_keys=True):
        raise ValueError("Saved pilot is inconsistent with current inputs")
    result = compare(args)
    uid = verify.only_pmid
    full_row = [result["by_pmid"][uid], result["control"]]
    pilot_row = [pilot["by_pmid"][uid], pilot["control"]]
    if json.dumps(full_row, sort_keys=True) != json.dumps(pilot_row, sort_keys=True):
        raise ValueError("Single-PMID pilot differs in full comparison")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("items", "summaries", "med"):
        parser.add_argument(f"--{name}", required=True, type=Path)
        parser.add_argument(f"--{name}-sha", required=True)
    parser.add_argument("--doi-column", required=True)
    batch = parser.add_mutually_exclusive_group(required=True)
    batch.add_argument("--only-pmid")
    batch.add_argument("--pilot", type=Path)
    parser.add_argument("--control", required=True, nargs=6,
                        metavar=("PMID", "DOI", "ISSN", "YEAR", "VOLUME", "PAGE"))
    print(json.dumps(compare_with_pilot(parser.parse_args()), sort_keys=True))
