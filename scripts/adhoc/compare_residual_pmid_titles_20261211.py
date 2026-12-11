"""Compare residual PubMed titles with frozen MED index records for #321 (2026-12-11).

Read the v5 item table and two content-pinned provider inventories. Write a JSON
report to stdout with the native item locators and both records for each title
match. A title match alone does not identify a cited work.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import unicodedata
from collections import defaultdict
from pathlib import Path

ITEMS = "portable-medra-doi-20261211/item-attributions-v5.tsv.gz"
PUBMED = "bacdive-med-1085-pubmed-esummary-20261211"
MED = "bacdive-pubmed-identity-20261210"
PINS = {
    ITEMS: "8fc0e23982831f4f3ade13186aa68c2ce54f33e9cb6093b8440dbe86e41bacfb",
    f"{PUBMED}/full.json": "0588096f066f658e2a9c365bb2492b38e6b8c75179bc2c473262106adc2e1ed3",
    f"{MED}/full-after-671.json.gz": "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da",
}
CONTROL_TITLE = "Roseomonas aerilata sp. nov., isolated from an air sample"
CONTROL_PMID = "18523199"
CONTROL_DOI = "10.1099/ijs.0.65385-0"


def checked(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Input digest differs for {path}")
    return raw


def title_key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).rstrip(".")


def read_targets(root, only):
    raw = gzip.decompress(checked(root / ITEMS, PINS[ITEMS])).decode("utf-8")
    items = defaultdict(list)
    for row in csv.DictReader(io.StringIO(raw), delimiter="\t"):
        if row["v5_confirmed_doi"] or row["openalex_status"] not in {"no_doi", "not_returned"}:
            continue
        uid = row["pmid"]
        if only is None or uid == only:
            items[uid].append((row["item_pointer"], row["pubmed_response_sha256"]))
    if not items:
        raise ValueError("No native citation items selected")

    manifest = f"{PUBMED}/full.json"
    projection = json.loads(checked(root / manifest, PINS[manifest]))
    records = {}
    for page in projection["pages"]:
        selected = items.keys() & page["requested"]
        if not selected:
            continue
        raw = checked(root / PUBMED / "responses" / page["file"], page["sha256"])
        result = json.loads(raw)["result"]
        for uid in sorted(selected):
            record = result[uid]
            native_pins = {sha for _, sha in items[uid]}
            identifiers = [entry["value"] for entry in record["articleids"] if entry["idtype"] == "pubmed"]
            if (uid in records or result["uids"].count(uid) != 1 or record["uid"] != uid
                    or identifiers != [uid] or native_pins != {page["sha256"]}
                    or projection["by_pmid"][uid]["response_sha256"] != page["sha256"]):
                raise ValueError(f"PubMed record identity differs for {uid}")
            records[uid] = {
                "source_sha256": page["sha256"], "native_items": sorted(pointer for pointer, _ in items[uid]),
                "pubmed": {k: record[k] for k in ("title", "vernaculartitle", "fulljournalname",
                                                  "issn", "essn", "pubdate", "volume", "issue", "pages")},
                "title_matches": [],
            }
    if records.keys() != items.keys():
        raise ValueError("Incomplete source coverage of selected items")
    return records


def compare(root, only):
    records = read_targets(root, only)
    titles = defaultdict(set)
    for uid, details in records.items():
        for field in ("title", "vernaculartitle"):
            key = title_key(details["pubmed"][field])
            if key:
                titles[key].add(uid)
    if CONTROL_PMID in records:
        raise ValueError("Positive control occurs in the target set")
    titles[title_key(CONTROL_TITLE)].add(CONTROL_PMID)
    manifest = f"{MED}/full-after-671.json.gz"
    inventory = json.loads(gzip.decompress(checked(root / manifest, PINS[manifest])))
    control = []
    positions = 0
    for page in inventory["pages"]:
        path = root / MED / "pages" / (page["query_sha256"] + ".json")
        raw = checked(path, page["response_sha256"])
        for i, record in enumerate(json.loads(raw)["resultList"]["result"]):
            if record.get("source") != "MED" or not record.get("doi"):
                continue
            positions += 1
            key = title_key(record.get("title") or "")
            for uid in titles.get(key, ()):
                if uid == CONTROL_PMID:
                    if record["pmid"] == CONTROL_PMID and record["doi"] == CONTROL_DOI:
                        control.append({"page_sha256": page["response_sha256"], "result_index": i})
                    continue
                fields = ("pmid", "doi", "title", "journalTitle", "journalIssn", "pubYear",
                          "journalVolume", "issue", "pageInfo", "authorString")
                records[uid]["title_matches"].append({
                    "page_sha256": page["response_sha256"], "result_index": i,
                    "med": {k: record.get(k) for k in fields},
                })
    if len(control) != 1:
        raise ValueError("MED title, PMID and DOI control did not resolve uniquely")
    return {
        "input_sha256": PINS, "positive_control": control, "indexed_doi_positions": positions,
        "med_pages": len(inventory["pages"]), "selected_pmids": len(records),
        "selected_items": sum(len(r["native_items"]) for r in records.values()),
        "pmids_with_title_matches": sum(bool(r["title_matches"]) for r in records.values()),
        "by_pmid": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("--only-pmid")
    args = parser.parse_args()
    print(json.dumps(compare(args.source_root, args.only_pmid), sort_keys=True))
