"""Trace the 260 BacDive non-token bibliography fields to September release originals.

EdgeMech review-coverage follow-up, 2026-12-12. Read the pinned M1 evidence
directory and write a TSV to stdout. --item selects one native item as a pilot.
An item/original pair describes shared source-record context. Direct literal
DOI evidence, when present, is independently supplied by the 782-case ledgers.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

PINS = {
    "items": ("bacdive-bibliography-doi-field-values-20261212/field-evidence.tsv",
              "55b5984f8f20a50277e898a212401453886fbefb308ca76eb69efbc515740d3e"),
    "locators": ("bridge-full/locators.parquet",
                 "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b"),
    "scope": ("eligible-bacdive-full.json",
              "dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24"),
    "census": ("task194-census-291-20261212/handoff/exact-782.tsv",
               "bb2bd79b222b4eac80d434d2556f00c264eb1b7f4ad95f37a61dce36e3293433"),
    "authored": ("task194-citation-attachment-291-20261212/case-to-work.tsv",
                 "dc5593d6d351576b39e33784eeafcec22fd6e8ffc2c5a23260b281b248b617d4"),
    "historical": ("historical-direct-citation-intake-772-20261212/historical-pairs.tsv",
                   "20f6fee4124e132e7efbfd2450d121bb768823c699434a4acff43dcfa4ecc9e1"),
}
ITEM_COLUMNS = ("bid", "item_pointer", "pmid", "raw_value", "exact_esummary_type",
                "v10_attributed_doi", "known_spelling_relation")
OUTPUT_COLUMNS = (*ITEM_COLUMNS, "ordinal", "occurrence_id", "locator_roles",
                  "census_role", "matching_documented_direct_literal")


def pinned(root, name):
    path, expected = PINS[name]
    data = (root / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected input digest: {path}")
    return data


def tsv(data):
    return csv.reader(io.StringIO(data.decode("utf-8")), delimiter="\t")


def context_rows(items, locators, census, direct):
    by_record = defaultdict(lambda: defaultdict(set))
    for batch in locators.to_batches():
        for row in batch.to_pylist():
            original = row["row_number"], row["occurrence_id"]
            by_record[row["bacdive_id"]][original].add(row["locator_role"])

    for item in items:
        fields = tuple(item[name] for name in ITEM_COLUMNS)
        links = by_record[int(item["bid"])]
        if not links:
            yield (*fields, "", "", "", "", "")
        for (ordinal, occurrence), roles in sorted(links.items()):
            case = census.get(ordinal)
            if case and case[0] != occurrence:
                raise ValueError(f"Occurrence identity differs at {ordinal}")
            doi = item["v10_attributed_doi"]
            direct_match = str(int((ordinal, doi) in direct)) if case and doi else ""
            yield (*fields, ordinal, occurrence, "|".join(sorted(roles)),
                   case[1] if case else "", direct_match)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_root", type=Path)
    parser.add_argument("--item", help="Exact native bibliography item pointer")
    args = parser.parse_args()
    root = args.evidence_root
    scope = json.loads(pinned(root, "scope"))
    if (scope["bridge_sha256"] != PINS["locators"][1]
            or scope["graph_occurrences"]["excluded"]["any_explicit_locator"] != 0):
        raise ValueError("Explicit release locators do not have the expected eligible scope")
    source = io.StringIO(pinned(root, "items").decode("utf-8"))
    items = [r for r in csv.DictReader(source, delimiter="\t")
             if args.item is None or r["item_pointer"] == args.item]
    if args.item is not None and len(items) != 1:
        raise ValueError(f"Expected one native item at {args.item!r}, found {len(items)}")

    ids = sorted({int(r["bid"]) for r in items})
    locators = pq.read_table(pa.BufferReader(pinned(root, "locators")),
                            filters=[("bacdive_id", "in", ids)])
    census = {int(n): (occ, role) for n, occ, _, role in tsv(pinned(root, "census"))}
    direct = {(int(n), doi) for n, doi, _ in tsv(pinned(root, "authored"))}
    direct.update((int(n), doi) for n, doi in tsv(pinned(root, "historical")))
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(OUTPUT_COLUMNS)
    writer.writerows(context_rows(items, locators, census, direct))


if __name__ == "__main__":
    main()
