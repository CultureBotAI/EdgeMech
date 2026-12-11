"""Inventory BacDive citation items carrying a PMID without a typed DOI, 2026-12-11.

Read the frozen BacDive JSON and the #522 paired-ID archive. Emit a private
gzip JSON projection of citation identifiers and source pointers for #321.
The two independently attributed malformed fields have their own evidence pin.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_same_item_pmids_20261209 import PMID_FIELDS, items, pmid_fields, publish
from catalog_bacdive_dois_20261209 import doi_literals, walk
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes, require
from lookup_release_bacdive_citations_20261209 import checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

PAIRED = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"
EXCEPTIONS = "d03e15ebc444c342fb1cad9d8eed42599fbb51d492d347a4a9d8b9afd358531d"
CONTROL = "/609/External links/literature/0"


def inspect_record(index, record, pairs, exceptions, counts, seen_pairs):
    rows = []
    for role, item, obj, doi_fields in items(record, index):
        counts[role + "_items"] += 1
        pmids, invalid = pmid_fields(obj, item)
        counts["invalid_pmid_fields"] += invalid
        typed = set()
        for field in doi_fields:
            value = obj.get(field)
            require(value is None or isinstance(value, str), "Unexpected typed DOI field shape")
            if value:
                typed.update(token[3] for token in doi_literals(value))
        if not pmids:
            counts["items_without_valid_pmid"] += 1
            continue
        if typed:
            counts["items_with_pmid_and_typed_doi"] += 1
            seen_pairs.update((pmid, doi) for pmid in pmids for doi in typed)
            continue
        other = []
        for path, value in walk(obj):
            if isinstance(value, str):
                for raw, start, end, key in doi_literals(value):
                    other.append(
                        {"item_relative_path": path, "raw": raw, "span": [start, end], "key": key}
                    )
        attributed = []
        for field in doi_fields:
            pointer = item + "/" + field.replace("~", "~0").replace("/", "~1")
            if pointer in exceptions:
                evidence = exceptions[pointer]
                require(
                    evidence["raw_value"] == obj.get(field)
                    and str(evidence["source_pmid"]) in pmids
                    and evidence["bacdive_id"] == record["General"]["BacDive-ID"],
                    "Malformed DOI source and attributed evidence differ",
                )
                attributed.append(
                    {
                        "pointer": pointer,
                        "pmid": str(evidence["source_pmid"]),
                        "raw_field_value": evidence["raw_value"],
                        "external_doi": evidence["attributed_doi"],
                    }
                )
        rows.append(
            {
                "item": item,
                "source_role": role.removesuffix("_doi"),
                "bacdive_id": record["General"]["BacDive-ID"],
                "pmid_fields": {key: obj[key] for key in sorted(PMID_FIELDS & obj.keys())},
                "pmids": sorted(pmids),
                "doi_keys_paired_with_pmid_on_other_items": {
                    pmid: sorted(pairs.get(pmid, ())) for pmid in sorted(pmids)
                },
                "doi_tokens_elsewhere_on_this_item": other,
                "external_attributions": attributed,
            }
        )
    return rows


def build(raw, paired, exception_file, phase):
    archive = json.loads(gzip.decompress(checked(paired, PAIRED)))
    reverse = defaultdict(set)
    for doi, source in archive["doi_keys"].items():
        for pmid in source["same_item_pmids"]:
            reverse[pmid].add(doi)
    expected_pairs = {(pmid, doi) for pmid, keys in reverse.items() for doi in keys}
    exceptions = {row["pointer"]: row for row in json.loads(checked(exception_file, EXCEPTIONS))}
    rows, counts, seen = [], Counter(), set()
    population = 0
    for index, record in iter_records(raw):
        population += 1
        if phase == "full" or index == 609:
            rows.extend(inspect_record(index, record, reverse, exceptions, counts, seen))
    require(population == 99392, "Incomplete frozen BacDive array")
    control = [row for row in rows if row["item"] == CONTROL]
    require(
        len(control) == 1
        and control[0]["pmids"] == ["12630905"]
        and len(control[0]["external_attributions"]) == 1,
        "Known DOI-negative bibliography item missing",
    )
    if phase == "full":
        require(seen == expected_pairs, "Native pairs differ from #522")
        require(
            counts["reference_doi_items"] == 383408 and counts["bibliography_doi_items"] == 59282,
            "Source item population differs from #522",
        )
        require(
            {entry["pointer"] for row in rows for entry in row["external_attributions"]}
            == exceptions.keys(),
            "Malformed field correspondence incomplete",
        )
    pmids = {p for row in rows for p in row["pmids"]}
    counts.update(
        {
            "items_with_pmid_without_typed_doi": len(rows),
            "distinct_pmids_without_typed_doi_on_at_least_one_item": len(pmids),
            "such_pmids_paired_somewhere_else_in_raw": len(pmids & reverse.keys()),
            "such_pmids_absent_from_raw_paired_index": len(pmids - reverse.keys()),
            "such_items_with_another_literal_doi_on_same_item": sum(
                bool(row["doi_tokens_elsewhere_on_this_item"]) for row in rows
            ),
            "such_items_with_external_attribution": sum(
                bool(row["external_attributions"]) for row in rows
            ),
        }
    )
    return {
        "phase": phase,
        "raw_sha256": RAW_SHA,
        "paired_archive_sha256": PAIRED,
        "exception_sha256": EXCEPTIONS,
        "frozen_records_verified": population,
        "summary": dict(counts),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "paired", "exceptions", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    report = build(args.raw, args.paired, args.exceptions, args.phase)
    payload = json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
    publish(args.out, gzip_bytes(payload.encode()))
    print(json.dumps(report["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
