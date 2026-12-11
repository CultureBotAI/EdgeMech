"""Reopen all 25 IJSEM case receipts and partition the December 11 residual roster.

For the private follow-up to PR #899. Inputs are the 29 literal keys, the
pinned OpenAlex inventory, and direct public-page observations. Save counts,
literal keys and checksums only. Preserve strict comparison verdicts.
"""

import argparse
import difflib
import json
import re
from collections import Counter
from pathlib import Path

from bacdive_exception_article_inventory_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_ijsem_rendered_abstract_20261211 import CLI, ROSTER, run
from check_openalex_residual_abstracts_20261211 import words
from compare_publisher_openalex_abstract_20261211 import INVENTORY, normalized
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def differences(doi, primary, verified, row):
    receipt = verified / "responses" / (digest(doi.encode()) + ".json")
    body = json.loads(checked_file(receipt, row["source_receipt_sha256"]))["body_utf8"].encode()
    require(digest(body) == row["source_body_sha256"], "Raw OpenAlex body differs")
    index = words(json.loads(body)["abstract_inverted_index"])
    require(digest(index.encode()) == row["indexed_text_sha256"], "Reconstructed index differs")
    rendered, indexed = normalized(primary), normalized(index)
    require(rendered != indexed, "Recorded strict mismatch did not reproduce")
    codes = difflib.SequenceMatcher(None, rendered, indexed, autojunk=False).get_opcodes()
    spans = [(rendered[i:j], indexed[k:end]) for op, i, j, k, end in codes if op != "equal"]
    markup = re.compile(r"[_^]\{([^{}]+)\}")
    if markup.sub(r"\1", rendered) == markup.sub(r"\1", indexed):
        kind = "renderer_script_markup_only"
    elif all(not c.isalnum() for left, right in spans for c in left + right):
        kind = "punctuation_or_symbol_only"
    else:
        kind = "text_difference"
    return {"difference_class": kind, "unequal_spans": len(spans),
            "differing_publisher_characters": sum(len(left) for left, _ in spans),
            "differing_indexed_characters": sum(len(right) for _, right in spans)}


def summarize(roster, verified, directory, with_body_receipts=False):
    keys = checked_file(roster, ROSTER).decode().splitlines()
    inventory = json.loads(checked_file(verified / "full.json", INVENTORY))["rows"]
    rows = []
    for doi in keys:
        if not doi.startswith("10.1099/"):
            continue
        stem = doi.split("/")[1]
        report = directory / (stem + "-report.json")
        unavailable = directory / (stem + "-access.json")
        require(report.is_file() != unavailable.is_file(), "Expected one disposition per IJSEM DOI")
        receipt = report if report.is_file() else unavailable
        if report.is_file():
            run(doi, roster, verified, directory)
        raw = receipt.read_bytes()
        item = json.loads(raw)
        require(item["doi"] == doi, "Wrong DOI in persisted disposition")
        row = {"doi": doi, "status": item["status"], "receipt": receipt.name, "receipt_sha256": digest(raw)}
        if item["status"] == "mismatch":
            capture = directory / "private" / (stem + ".txt")
            primary = checked_file(capture, item["publisher"]["transcription"]["sha256"]).decode()
            row.update(differences(doi, primary, verified, inventory[doi]))
        if unavailable.is_file():
            require(item["status"] == "rendered_page_unavailable" and item["concordant"] is None
                    and item["publisher_url"] == "https://www.microbiologyresearch.org/content/journal/ijsem/" + doi,
                    "Bad access-disposition receipt")
        rows.append(row)
    require(len(keys) == len(set(keys)) == 29 and len(rows) == 25, "Literal population differs")
    prior = roster.parent
    prior_six = (prior / "six-matched-works.txt").read_text().splitlines()
    require(len(prior_six) == len(set(prior_six)) == 6 and not set(prior_six).intersection(keys),
            "Original six overlap the successor")
    matches = {r["doi"] for r in rows if r["status"] == "match"}
    result = {"roster_sha256": ROSTER, "inventory_sha256": INVENTORY, "cli_sha256": CLI,
              "original_six_file_sha256": digest((prior / "six-matched-works.txt").read_bytes()),
              "rows": rows, "counts": dict(Counter(r["status"] for r in rows)),
              "remaining_without_strict_match_of_29": [key for key in keys if key not in matches],
              "outside_this_ijsem_check": [key for key in keys if not key.startswith("10.1099/")]}
    data = encoded(result)
    publish(directory / "ijsem-25-index.json", data, allow_identical=True)
    print("Index", digest(data), result["counts"])
    if with_body_receipts:
        successors = []
        for original in rows:
            if original["status"] != "mismatch":
                continue
            doi = original["doi"]
            run(doi, roster, verified, directory, omit_repeated_heading=True)
            path = directory / (doi.split("/")[1] + "-body-report.json")
            body = path.read_bytes()
            outcome = json.loads(body)
            successors.append({"doi": doi, "status": outcome["status"], "initial_sha256": original["receipt_sha256"],
                               "body_receipt": path.name, "body_receipt_sha256": digest(body)})
            if outcome["concordant"] is True:
                matches.add(doi)
        final = {"initial_index_sha256": digest(data), "rendered_heading_successors": successors,
                 "matched_additions": sorted(matches), "matched_addition_count": len(matches),
                 "pending_from_29": [key for key in keys if key not in matches],
                 "unavailable_ijsem_routes": [r["doi"] for r in rows if r["status"] == "rendered_page_unavailable"],
                 "outside_this_ijsem_check": result["outside_this_ijsem_check"]}
        final_bytes = encoded(final)
        publish(directory / "ijsem-25-body-readback.json", final_bytes, allow_identical=True)
        print("Body readback", digest(final_bytes), "matched", len(matches))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("roster", "verified", "directory"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--with-body-receipts", action="store_true")
    args = parser.parse_args()
    summarize(args.roster, args.verified, args.directory, args.with_body_receipts)
