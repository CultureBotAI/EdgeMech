"""Check newly identified bibliography items against a frozen case census (2026-12-11).

Reuse the archived raw-record, released-token and field-pointer comparator. Return only
bibliographic identifiers, physical-case counts, and an aggregate of native item overlap.
The one exact saved control item must replay through the same comparison as the cohort.
"""

import argparse
import csv
import gzip
import io
import json
import re
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_residual_agency_census_20261211 import PINS as EARLIER
from check_residual_agency_census_20261211 import compare
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ITEMS = "portable-medra-doi-20261211/item-attributions-v5.tsv.gz"
V5_PILOT = "portable-medra-doi-20261211/pilot-item.tsv.gz"
DIRECT = "task126-eight-retrospective-citations-261-20261211/case-to-work.tsv"
NATIVE = "pmid-only-item-source-crosswalk-20261211/full.json.gz"
INDEX = "task126-eight-retrospective-citations-261-20261211/index-752.json"
EXACT = "task126-historical-census-261-20261211/handoff/exact-752.tsv"
FIELD = "bacdive-direct-field-population-20261211/verified/ordinal-field-citations.jsonl.gz"
PINS = {
    ITEMS: "8fc0e23982831f4f3ade13186aa68c2ce54f33e9cb6093b8440dbe86e41bacfb",
    V5_PILOT: "be3972b129b36c1696301903d2435ebfe0df66a1b9dc72836b5b74d1920b69b8",
    DIRECT: "e6470e27f27798f40933f85006f657d99d8e8100e06e5076a8a1ea74e9fc6ac2",
    **{key: EARLIER[key] for key in (NATIVE, INDEX, EXACT, FIELD)},
}


def rows(data):
    return list(csv.DictReader(io.StringIO(gzip.decompress(data).decode()), delimiter="\t"))


def added_item(row, native):
    doi, pmid, ptr = row["v5_confirmed_doi"], row["pmid"], row["item_pointer"]
    item = native[ptr]
    record = item["raw_record_pointer"]
    require(
        doi
        and not row["v4_confirmed_doi"]
        and doi == row["openalex_candidate_doi"]
        and row["medra_disposition"] == "primary_article_verified"
        and row["native_role"] == item["source_role"] == "bibliography"
        and row["record_pointer"] == record
        and re.fullmatch(r"/[0-9]+", record)
        and re.fullmatch(re.escape(record) + r"/External links/literature(?:/[0-9]+)?", ptr)
        and row["pmid"] == item["pmid"]
        and item["bacdive_id"],
        "Bibliographic work or native item differs",
    )
    return (
        doi,
        pmid,
        {
            "item_pointer": ptr,
            "record_pointer": record,
            "bacdive_id": item["bacdive_id"],
            "role": "bibliography",
        },
    )


def project(root, data, selected):
    native_rows = json.loads(gzip.decompress(data[NATIVE]))["rows"]
    native = {r["item_pointer"]: r for r in native_rows}
    require(len(native) == len(native_rows), "Repeated native item")
    works = {}
    item_paths = set()
    for row in selected:
        doi, pmid, item = added_item(row, native)
        work = works.setdefault(
            doi,
            {
                "pmid": pmid,
                "native_items": [],
                "census_same_raw_records": [],
                "census_literal_identifiers": [],
                "census_record_doi_occurrences": [],
                "mapped_field_hits": [],
            },
        )
        require(
            work["pmid"] == pmid and item["item_pointer"] not in item_paths,
            "Repeated or conflicting identity",
        )
        item_paths.add(item["item_pointer"])
        work["native_items"].append(item)
    cases = json.loads(data[INDEX])["originals"]
    exact = {
        int(n): (urn, sha, role)
        for n, urn, sha, role in csv.reader(io.StringIO(data[EXACT].decode()), delimiter="\t")
    }
    require(
        len(exact) == len(cases) == len({c["ordinal"] for c in cases}) == 752, "Case census differs"
    )
    compare(root, works, cases, exact, data[FIELD])
    direct = list(csv.reader(io.StringIO(data[DIRECT].decode()), delimiter="\t"))
    require(
        len(direct) == len(set(map(tuple, direct))) == 146
        and all(int(n) in exact for n, _, _ in direct),
        "Case–work binding roster differs",
    )
    result = {}
    for doi, work in works.items():
        for item in work["native_items"]:
            ptr = item["item_pointer"]
            result[ptr] = {
                "doi": doi,
                "pmid": work["pmid"],
                "raw_record_pointer": item["record_pointer"],
                "case_ordinals_on_same_raw_record": sorted(
                    {
                        r["ordinal"]
                        for r in work["census_same_raw_records"]
                        if r["record_pointer"] == item["record_pointer"]
                    }
                ),
                "case_ordinals_with_bound_item": sorted(
                    {
                        r["ordinal"]
                        for r in work["mapped_field_hits"]
                        if r["in_census"] and r["item_pointer"] == ptr
                    }
                ),
                "case_ordinals_with_work_in_direct_table": sorted(
                    {int(n) for n, literal, acq in direct if doi in (literal, acq)}
                ),
                "case_ordinals_with_released_doi_or_pmid": sorted(
                    {r["ordinal"] for r in work["census_literal_identifiers"]}
                ),
            }
    return result


def totals(items, key):
    hits = [row for row in items.values() if row[key]]
    return {
        "native_items": len(hits),
        "works": len({r["doi"] for r in hits}),
        "cases": len({n for r in hits for n in r[key]}),
        "raw_records": len({r["raw_record_pointer"] for r in hits}),
        "item_case_pairs": sum(len(r[key]) for r in hits),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    data = {key: checked_file(args.root / key, pin) for key, pin in PINS.items()}
    (control,) = rows(data[V5_PILOT])
    first = project(args.root, data, [control])
    pilot = encoded({"inputs": PINS, "one_item": first})
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = args.out / "pilot.json"
    if args.phase == "pilot":
        publish(path, pilot, allow_identical=True)
        return
    checked_file(path, digest(pilot))
    new = [r for r in rows(data[ITEMS]) if r["v5_confirmed_doi"] and not r["v4_confirmed_doi"]]
    require(
        len(new) == 34 and len({r["v5_confirmed_doi"] for r in new}) == 26 and control in new,
        "Selected version increment differs",
    )
    items = project(args.root, data, new)
    ptr = control["item_pointer"]
    require(items[ptr] == first[ptr], "Whole census comparison changed control")
    result = {
        "pilot_sha256": digest(pilot),
        "inputs": PINS,
        "exact_census_size": 752,
        "native_bibliography_items": len(items),
        "works": len({r["doi"] for r in items.values()}),
        "raw_records": len({r["raw_record_pointer"] for r in items.values()}),
        "same_raw_record": totals(items, "case_ordinals_on_same_raw_record"),
        "same_record_witnesses": [
            {
                "item_pointer": item_pointer,
                "raw_record_pointer": row["raw_record_pointer"],
                "pmid": row["pmid"],
                "doi": row["doi"],
                "ordinals": row["case_ordinals_on_same_raw_record"],
            }
            for item_pointer, row in items.items()
            if row["case_ordinals_on_same_raw_record"]
        ],
        "direct_field_item": totals(items, "case_ordinals_with_bound_item"),
        "literal_or_acquisition_work_in_direct_case_table": totals(
            items, "case_ordinals_with_work_in_direct_table"
        ),
        "released_doi_or_pmid": totals(items, "case_ordinals_with_released_doi_or_pmid"),
    }
    publish(args.out / "full.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
