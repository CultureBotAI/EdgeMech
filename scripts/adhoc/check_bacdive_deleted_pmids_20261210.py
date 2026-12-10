"""Compare the 26 frozen #694 citation exceptions to NCBI's deleted PMID list.

2026-12-10. Read two local, hash-identified inputs and save one private JSON
report. A deletion describes the PubMed record, not the underlying paper.
"""

import argparse
import gzip
import io
import json
from pathlib import Path

from bacdive_same_item_pmids_20261209 import publish
from lookup_release_bacdive_citations_20261209 import checked

EXCEPTIONS_SHA256 = "22dda315e30d31ab2aa4b3a3316d158b46614f22939b5e4e5fecdd03b0c75903"
DELETED_URL = "https://ftp.ncbi.nlm.nih.gov/pubmed/deleted.pmids.gz"
DELETED_SHA256 = "9cb70f4379104446b209e0d17ea0a0426bf86c8ab49cc9752c4ab4ca44a20b3f"


def listed_pmids(snapshot, selected):
    matches = set()
    count = 0
    with gzip.GzipFile(fileobj=io.BytesIO(snapshot)) as stream:
        for line in stream:
            pmid = line.rstrip(b"\r\n")
            if not pmid.isdigit() or pmid.startswith(b"0"):
                raise ValueError("Expected one positive decimal PMID per line in the NCBI snapshot")
            count += 1
            if pmid in selected:
                matches.add(pmid.decode("ascii"))
    if not count:
        raise ValueError("Empty PMID deletion list")
    return matches


def compare(rows, deleted_ids):
    findings = []
    for row in rows:
        doi = row["original"]["raw_doi"]
        pmid = row["original"]["raw_pmid"]
        findings.append({
            "raw_doi": doi,
            "raw_pmid": pmid,
            "europe_pmc_med_status": row["original"]["status"],
            "pubmed_summary_error": row["pubmed_by_raw_pmid"]["result"].get("reported_error"),
            "in_deleted_pmid_list": pmid in deleted_ids,
            "acquisition_identifiers": row["acquisition_identifiers"],
        })
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exceptions", type=Path, required=True)
    parser.add_argument("--deleted-list", type=Path, required=True)
    parser.add_argument("--only-pmid", help="Select one exact PMID for a one-case check")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    rows = json.loads(checked(args.exceptions, EXCEPTIONS_SHA256))["rows"]
    if args.only_pmid is not None:
        rows = [row for row in rows if row["original"]["raw_pmid"] == args.only_pmid]
        if len(rows) != 1:
            parser.error("The selected PMID must identify exactly one frozen exception")
    snapshot = checked(args.deleted_list, DELETED_SHA256)
    selected = {row["original"]["raw_pmid"].encode("ascii") for row in rows}
    deleted_ids = listed_pmids(snapshot, selected)
    findings = compare(rows, deleted_ids)
    report = {
        "source": DELETED_URL,
        "deleted_list_sha256": DELETED_SHA256,
        "exceptions_sha256": EXCEPTIONS_SHA256,
        "selected_pairs": len(findings),
        "listed_deleted": sum(finding["in_deleted_pmid_list"] for finding in findings),
        "findings": findings,
        "scientific_reviews_added": 0,
    }
    publish(args.output, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode())


if __name__ == "__main__":
    main()
