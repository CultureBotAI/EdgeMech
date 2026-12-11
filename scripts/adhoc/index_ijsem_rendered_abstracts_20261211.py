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
from datetime import datetime, timedelta
from pathlib import Path

from bacdive_exception_article_inventory_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_ijsem_rendered_abstract_20261211 import CLI, ROSTER, run
from check_openalex_residual_abstracts_20261211 import words
from compare_publisher_openalex_abstract_20261211 import INVENTORY, normalized
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PRIOR_SIX = "6ceddafb774ec330ab543ab9f3c82d121bfca1a391902aaf44ca9763542bff6f"
SCRIPT_MARKUP = re.compile(r"([_^])\{([^{}]+)\}")


def script_positions(text):
    """Locate each explicit subscript/superscript in the text without its markup."""
    positions = set()
    removed = 0
    for match in SCRIPT_MARKUP.finditer(text):
        start = match.start() - removed
        positions.update((pos, match[1]) for pos in range(start, start + len(match[2])))
        removed += len(match[0]) - len(match[2])
    return positions


def difference_class(rendered, indexed, spans):
    if SCRIPT_MARKUP.sub(r"\2", rendered) == SCRIPT_MARKUP.sub(r"\2", indexed):
        primary_tags = script_positions(rendered)
        indexed_tags = script_positions(indexed)
        if primary_tags - indexed_tags and indexed_tags - primary_tags:
            return "different_script_notation"
        return "renderer_script_markup_only"
    if all(not c.isalnum() for left, right in spans for c in left + right):
        return "punctuation_or_symbol_only"
    return "text_difference"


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
    return {"difference_class": difference_class(rendered, indexed, spans), "unequal_spans": len(spans),
            "differing_publisher_characters": sum(len(left) for left, _ in spans),
            "differing_indexed_characters": sum(len(right) for _, right in spans)}


def check_unavailable(doi, item):
    url = "https://www.microbiologyresearch.org/content/journal/ijsem/" + doi
    require(item.get("doi") == doi and item.get("status") == "rendered_page_unavailable" and
            "concordant" in item and item["concordant"] is None and item.get("publisher_url") == url and
            item.get("abstract_availability") == "unknown" and
            item.get("route") == "direct public journal article landing via web.run" and
            item.get("diagnostic") == f"URL {url} is not accessible via this tool.",
            "Missing or inconsistent original unavailability observation")
    timestamp = item.get("observed_no_later_than_utc")
    require(isinstance(timestamp, str), "Missing UTC unavailability observation time")
    observed = datetime.fromisoformat(timestamp.replace(" UTC", "+00:00"))
    require(observed.utcoffset() == timedelta(0), "Expected UTC unavailability observation")


def summarize(roster, verified, directory, with_body_receipts=False, *, comparator=None):
    keys = checked_file(roster, ROSTER).decode().splitlines()
    inventory = json.loads(checked_file(verified / "full.json", INVENTORY))["rows"]
    rows = []
    repeated_heading_cases = set()
    for doi in keys:
        if not doi.startswith("10.1099/"):
            continue
        stem = doi.split("/")[1]
        report = directory / (stem + "-report.json")
        unavailable = directory / (stem + "-access.json")
        require(report.is_file() != unavailable.is_file(), "Expected one disposition per IJSEM DOI")
        receipt = report if report.is_file() else unavailable
        if report.is_file() and run(doi, roster, verified, directory, comparator=comparator):
            repeated_heading_cases.add(doi)
        raw = receipt.read_bytes()
        item = json.loads(raw)
        require(item["doi"] == doi, "Wrong DOI in persisted disposition")
        row = {"doi": doi, "status": item["status"], "receipt": receipt.name, "receipt_sha256": digest(raw)}
        if item["status"] == "mismatch":
            capture = directory / "private" / (stem + ".txt")
            primary = checked_file(capture, item["publisher"]["transcription"]["sha256"]).decode()
            row.update(differences(doi, primary, verified, inventory[doi]))
        if unavailable.is_file():
            check_unavailable(doi, item)
        rows.append(row)
    require(len(keys) == len(set(keys)) == 29 and len(rows) == 25, "Literal population differs")
    prior_bytes = checked_file(roster.parent / "six-matched-works.txt", PRIOR_SIX)
    prior_six = prior_bytes.decode().splitlines()
    require(len(prior_six) == len(set(prior_six)) == 6 and set(prior_six) <= inventory.keys()
            and not set(prior_six).intersection(keys), "Original six identities differ")
    matches = {r["doi"] for r in rows if r["status"] == "match"}
    result = {"roster_sha256": ROSTER, "inventory_sha256": INVENTORY, "cli_sha256": CLI,
              "original_six_file_sha256": digest(prior_bytes),
              "rows": rows, "counts": dict(Counter(r["status"] for r in rows)),
              "remaining_without_strict_match_of_29": [key for key in keys if key not in matches],
              "outside_this_ijsem_check": [key for key in keys if not key.startswith("10.1099/")]}
    data = encoded(result)
    publish(directory / "ijsem-25-index.json", data, allow_identical=True)
    print("Index", digest(data), result["counts"])
    if with_body_receipts:
        successors = []
        for original in rows:
            doi = original["doi"]
            if doi not in repeated_heading_cases:
                continue
            run(doi, roster, verified, directory, omit_repeated_heading=True, comparator=comparator)
            path = directory / (doi.split("/")[1] + "-body-report.json")
            body = path.read_bytes()
            outcome = json.loads(body)
            successors.append({"doi": doi, "status": outcome["status"], "initial_sha256": original["receipt_sha256"],
                               "body_receipt": path.name, "body_receipt_sha256": digest(body)})
            if outcome["concordant"] is True:
                matches.add(doi)
            else:
                matches.discard(doi)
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
    parser.add_argument("--comparator", type=Path, help="Exact pinned script in the original #899 checkout")
    args = parser.parse_args()
    summarize(args.roster, args.verified, args.directory, args.with_body_receipts, comparator=args.comparator)
