"""Compare Table 1 genome accessions to MetaTraits predictions for EdgeMech #683.

Inputs: Cibrario et al. PDF, two dated MetaTraits tables, NCBI assembly reports.
Output: matched paper accessions with trait signs and explicitly unlinked records.
The optional anonymous request retrieves assembly metadata only. 2026-12-10.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from prepare_bacdive_citation_20261208 import save_once

PAPER = "e0e05956491455ff213ae84184dafbab0b3b1933aa0e225bdaa419cfdd74936a"
LACTOSE = "667110087eb4b5adfe7062cce7298111889f44e652e514dc1ddf8f265377b693"
RHAMNOSE = "59f5b7095ce4e8c913ed6f3b91f261890da2a45704b5ebd822a587339dc7ae68"
SPECIES = "Oenococcus oeni"
PSU1_REPORT = "08a9190003c4e93dcebaf7c4bdca0dfbd34744dd099841848a780bd6746975bc"
NCBI_REPORTS = {
    1: "6aa1cc7f8a40c26782efd0078c36e23717f93f16f76772b08c25a3fb2f9ef8f1",
    119: "ca8578af778947b7631004a65455c5ad38d11539d6994e5602354fff143d0c39",
}


def pinned_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected source digest: {path}")
    return data


def read_table(path, digest, trait):
    rows = json.loads(pinned_bytes(path, digest))["data"]
    result = {}
    for row in rows:
        if row["name"] != SPECIES or row["trait"] != trait or row["value"] not in {"true", "false"}:
            raise ValueError("Unexpected observation identity or sign")
        key = (row["database_record"], row["record_name"], row["record_url"], row["tax_id"])
        if key in result:
            raise ValueError(f"Duplicate observation: {key}")
        result[key] = row["value"] == "true"
    if len(result) != 133:
        raise ValueError("Incomplete prediction table")
    return result


def paper_accessions(pdf):
    data = pinned_bytes(pdf, PAPER)
    page = subprocess.run(
        ["pdftotext", "-f", "4", "-l", "4", "-layout", "-", "-"],
        input=data,
        capture_output=True,
        check=True,
    ).stdout.decode()
    identifiers = []
    for line in page.splitlines():
        if re.match(r"^[ABC]\s", line):
            match = re.search(r"\b([A-Z]{4}\d{8}|CP\d{6})(?:\s+\(\d+\))?\s*$", line)
            if not match:
                raise ValueError(f"Unrecognized Table 1 accession row: {line[:12]}")
            identifiers.append(match[1])
    if len(identifiers) != 41 or len(set(identifiers)) != 41:
        raise ValueError("Expected one unique accession for each of 41 panel members")
    return identifiers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("paper", "lactose", "rhamnose", "response", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument(
        "--psu1-sequence-report", type=Path, help="Reopen the chromosome-level accession for PSU-1"
    )
    parser.add_argument("--first", type=int, default=119, choices=range(1, 120), metavar="1..119")
    parser.add_argument(
        "--response-sha256", help="Independent NCBI digest for an additional request size"
    )
    parser.add_argument(
        "--fetch", action="store_true", help="Acquire and preserve a new NCBI metadata response"
    )
    parser.add_argument(
        "--plan",
        action="store_true",
        help="Verify local inputs and print the request without fetching",
    )
    args = parser.parse_args()
    if args.output.resolve() == args.response.resolve():
        parser.error("Use separate paths for the source and the result")
    panel = paper_accessions(args.paper)
    lactose = read_table(args.lactose, LACTOSE, "growth: lactose")
    rhamnose = read_table(args.rhamnose, RHAMNOSE, "growth: L-rhamnose")
    if lactose.keys() != rhamnose.keys():
        raise ValueError("The two live prediction cohorts differ")
    entries = {key[1]: key for key in lactose if key[0] == "Traitar:proGenomes3"}
    if len(entries) != 119 or any(not re.fullmatch(r"GCA_\d{9}\.\d+", acc) for acc in entries):
        raise ValueError("Unexpected GenBank assembly set")
    selected = list(entries)[: args.first]
    url = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/"
    url += ",".join(selected) + "/dataset_report?page_size=200"
    if args.plan:
        print(
            f"Verified {len(panel)} paper accessions and {len(lactose)} records per trait. Requested: {len(selected)}."
        )
        return
    expected = NCBI_REPORTS.get(args.first, args.response_sha256)
    if args.response_sha256 and (
        not re.fullmatch(r"[a-f0-9]{64}", args.response_sha256) or args.response_sha256 != expected
    ):
        parser.error("The supplied NCBI digest is invalid or conflicts with the archived request")
    if not args.fetch or args.response.exists():
        if expected is None:
            parser.error("Provide an independent response digest for replay at this request size")
        raw = pinned_bytes(args.response, expected)
    else:
        with urlopen(url, timeout=90) as response:
            raw = response.read()
        if expected and hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("Live NCBI metadata differ from the expected source version")
    payload = json.loads(raw)
    reports = payload["reports"]
    received = {row["accession"] for row in reports}
    if (
        payload.get("next_page_token")
        or payload["total_count"] != len(reports)
        or len(received) != len(reports)
        or not received
        or received - set(selected)
    ):
        raise ValueError(
            f"Requested {len(selected)}, received {len(reports)}, "
            f"next page {bool(payload.get('next_page_token'))}, "
            f"missing {sorted(set(selected) - received)}, extra {sorted(received - set(selected))}"
        )
    matched = []
    without_wgs = []
    chromosome = {}
    if args.psu1_sequence_report:
        seq = json.loads(pinned_bytes(args.psu1_sequence_report, PSU1_REPORT))["reports"]
        if (
            len(seq) != 1
            or seq[0]["role"] != "assembled-molecule"
            or seq[0]["chr_name"] != "chromosome"
        ):
            raise ValueError("Expected one assembled chromosome for PSU-1")
        chromosome[seq[0]["assembly_accession"]] = seq[0]["genbank_accession"].split(".")[0]
    for row in reports:
        acc = row["accession"]
        key = entries[acc]
        samples = parse_qs(urlparse(key[2]).query).get("sample", [])
        sample = row["assembly_info"]["biosample"]["accession"]
        if samples != [sample] or row["organism"]["organism_name"].split()[:2] != SPECIES.split():
            raise ValueError(f"NCBI organism or BioSample differs for {acc}")
        master_url = row.get("wgs_info", {}).get("master_wgs_url", "")
        master = urlparse(master_url).path.rsplit("/", 1)[-1].split(".")[0]
        if not master:
            without_wgs.append(acc)
        paper_id = chromosome.get(acc, master)
        if paper_id in panel:
            matched.append(
                {
                    "paper_accession": paper_id,
                    "match_via": "chromosome" if acc in chromosome else "WGS master",
                    "assembly": acc,
                    "biosample": sample,
                    "lactose_prediction_positive": lactose[key],
                    "rhamnose_prediction_positive": rhamnose[key],
                }
            )
    matched_ids = {row["paper_accession"] for row in matched}
    result = {
        "paper_doi": "10.1186/s12864-016-3338-2",
        "paper_sha256": PAPER,
        "panel_members": len(panel),
        "lactose_sha256": LACTOSE,
        "rhamnose_sha256": RHAMNOSE,
        "metadata_url": url,
        "metadata_sha256": hashlib.sha256(raw).hexdigest(),
        "psu1_report_sha256": PSU1_REPORT if args.psu1_sequence_report else None,
        "ncbi_assemblies_checked": len(reports),
        "requested_assemblies_without_report": sorted(set(selected) - received),
        "spire_records_outside_genbank_lookup": 14,
        "matches": sorted(matched, key=lambda item: (item["paper_accession"], item["assembly"])),
        "distinct_panel_accessions_matched": len(matched_ids),
        "paper_accessions_without_verified_match": [
            item for item in panel if item not in matched_ids
        ],
        "assemblies_without_wgs_master_url": sorted(without_wgs),
        "match_scope": "Exact paper WGS master or chromosome accession, with matching MetaTraits and NCBI BioSample.",
    }
    if args.fetch:
        save_once(args.response, raw)
    save_once(args.output, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    main()
