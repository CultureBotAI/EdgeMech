"""Plan a PMC front-matter identifier comparison for #321 (2026-12-11).

Join the pinned PMC ID Converter evidence to a versioned BacDive item table.
Emit a private plan of the unresolved PMID/PMCID identities. No network I/O.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
from collections import defaultdict
from pathlib import Path


def verified(path, sha):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"Digest mismatch: {path}")
    return data


def native_positions(raw, doi_column):
    items = defaultdict(dict)
    seen = set()
    reader = csv.DictReader(io.StringIO(gzip.decompress(raw).decode()), delimiter="\t")
    if (not re.fullmatch(r"v[1-9][0-9]*_confirmed_doi", doi_column)
            or not reader.fieldnames or reader.fieldnames.count(doi_column) != 1):
        raise ValueError("Expected one versioned confirmed DOI column")
    for row in reader:
        pointer = row["item_pointer"]
        if pointer in seen:
            raise ValueError(f"Repeated native citation: {pointer}")
        seen.add(pointer)
        parent = row["record_pointer"]
        if (row["native_role"] != "bibliography" or not re.fullmatch(r"/[0-9]+", parent)
                or not re.fullmatch(re.escape(parent) + r"/External links/literature(?:/(?:0|[1-9][0-9]*))?", pointer)):
            raise ValueError(f"Unexpected bibliography role: {pointer}")
        doi = row[doi_column]
        if doi is None or (doi and not re.fullmatch(r"10\.[0-9]{4,9}/\S+", doi)):
            raise ValueError(f"Invalid confirmed DOI for {pointer}")
        items[row["pmid"]][pointer] = doi
    return items


def prepare(args, only):
    selection_bytes = verified(args.selection, args.selection_sha)
    selected = json.loads(selection_bytes)
    report = json.loads(verified(args.converter, args.converter_sha))
    if report["plan_sha256"] != args.selection_sha:
        raise ValueError("Converter and selection refer to different plans")
    items = native_positions(verified(args.items, args.items_sha), args.doi_column)
    selected_pairs = [(r["pmcid"], r["pmid"]) for r in selected["rows"]]
    pmcids = [p for p, _ in selected_pairs]
    pmids = [u for _, u in selected_pairs]
    if (len(set(pmcids)) != len(pmcids) or len(set(pmids)) != len(pmids)
            or set(pmcids) != report["rows"].keys()):
        raise ValueError("Converter cohort differs from the approved source identities")
    response = {}
    for label, receipt in (("pilot", args.pilot_response), ("remaining", args.remaining_response)):
        body = receipt.read_bytes()
        response[label] = (hashlib.sha256(body).hexdigest(), json.loads(body)["records"])
    if response["remaining"][0] != report["remaining_response_sha256"]:
        raise ValueError("Remaining converter body differs from its original result")
    pilot_info = json.loads(verified(args.converter_pilot, report["pilot_receipt_sha256"]))
    rows = {}
    for pmcid, pmid in selected_pairs:
        if only and pmid != only:
            continue
        if not re.fullmatch(r"PMC[1-9][0-9]*", pmcid) or not re.fullmatch(r"[1-9][0-9]*", pmid):
            raise ValueError("Invalid typed publication identifier")
        entry = report["rows"][pmcid]
        group = "pilot" if pmcid == selected["converter_pilot_pmcid"] else "remaining"
        digest, body = response[group]
        if group == "pilot" and digest != pilot_info["response_sha256"]:
            raise ValueError("Pilot body differs from its original result")
        k = entry["result_index"]
        if type(k) is not int or not 0 <= k < len(body):
            raise ValueError(f"Invalid response position: {pmcid}")
        raw = body[k]
        if (entry["pmcid"] != pmcid or entry["returned_pmid"] != pmid or entry["expected_pmid"] != pmid
                or raw.get("pmcid") != pmcid or str(raw.get("pmid")) != pmid
                or entry["doi_field_present"] or entry["returned_doi"] is not None or "doi" in raw):
            raise ValueError(f"Unconfirmed converter pair without DOI: {pmcid}")
        assignments = set(items[pmid].values())
        if len(assignments) != 1:
            raise ValueError(f"Missing or inconsistent item assignments: {pmid}")
        doi = assignments.pop()
        rows[pmid] = {"pmcid": pmcid, "native_items": sorted(items[pmid]),
                      "existing_attributed_doi": doi or None, "needs_front_matter": not doi,
                      "converter_response_sha256": digest, "converter_result_index": k}
    if not rows:
        raise ValueError("No selected target")
    pending = [r for r in rows.values() if r["needs_front_matter"]]
    return {"doi_column": args.doi_column,
            "input_sha256": {"items": args.items_sha, "converter": args.converter_sha, "selection": args.selection_sha},
            "count": len(rows), "unresolved_pmids": len(pending),
            "unresolved_native_items": sum(len(r["native_items"]) for r in pending), "by_pmid": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("selection", "converter", "items"):
        parser.add_argument(f"--{name}", type=Path, required=True)
        parser.add_argument(f"--{name}-sha", required=True)
    for name in ("converter-pilot", "pilot-response", "remaining-response"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--doi-column", required=True)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--only-pmid")
    scope.add_argument("--plan-pilot", type=Path)
    args = parser.parse_args()
    if args.only_pmid:
        result = prepare(args, args.only_pmid)
    else:
        pilot = json.loads(args.plan_pilot.read_bytes())
        if len(pilot["by_pmid"]) != 1:
            raise ValueError("Expected a single-PMID pilot")
        uid = next(iter(pilot["by_pmid"]))
        if json.dumps(prepare(args, uid), sort_keys=True) != json.dumps(pilot, sort_keys=True):
            raise ValueError("Pilot differs from current evidence")
        result = prepare(args, None)
        if json.dumps(result["by_pmid"][uid], sort_keys=True) != json.dumps(pilot["by_pmid"][uid], sort_keys=True):
            raise ValueError("Full result differs from pilot")
    print(json.dumps(result, indent=2, sort_keys=True))
