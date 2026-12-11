"""Recheck frozen PMID-only citation items for EdgeMech #321, 2026-12-11.

Compare native PMID fields with the independently verified DOI-span catalogue
and the candidate report. Save identifier counts without source-record content.
"""

import argparse
import gzip
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_same_item_pmids_20261209 import publish
from export_typed_bacdive_doi_roster_20261209 import require
from lookup_release_bacdive_citations_20261209 import CATALOG, checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

OWNER = re.compile(r"^/\d+/(?:Reference(?:/\d+)?|External links(?:/\d+)?/literature(?:/\d+)?)(?=/)")
EXCEPTIONS = "d03e15ebc444c342fb1cad9d8eed42599fbb51d492d347a4a9d8b9afd358531d"
PAIRED = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"
RECORDS = 99392
ITEM_PRESENCE = {
    (True, True): "both",
    (True, False): "doi_only",
    (False, True): "pmid_only",
    (False, False): "neither",
}


def same_json(first, second):
    return json.dumps(first, sort_keys=True, allow_nan=False) == json.dumps(
        second, sort_keys=True, allow_nan=False
    )


def containers(value, pointer):
    if isinstance(value, dict):
        yield pointer, value
    elif isinstance(value, list):
        for position, obj in enumerate(value):
            if isinstance(obj, dict):
                yield f"{pointer}/{position}", obj


def citation_items(record, index):
    for path, obj in containers(record.get("Reference"), f"/{index}/Reference"):
        yield path, "reference", obj
    for parent, section in containers(record.get("External links"), f"/{index}/External links"):
        for path, obj in containers(section.get("literature"), parent + "/literature"):
            yield path, "bibliography", obj


def doi_index(catalog):
    typed, incidental = defaultdict(set), defaultdict(set)
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.deserialize(checked(catalog, CATALOG))
        for role, pointer, key in connection.execute(
            "SELECT role, pointer, normalized_doi FROM doi_occurrences WHERE role != 'record_doi'"
        ):
            owner = OWNER.match(pointer)
            if role == "text_candidate":
                if owner:
                    incidental[owner[0]].add(key)
            else:
                require(
                    role in {"bibliography_doi", "reference_doi"} and owner, "Unknown DOI owner"
                )
                typed[owner[0]].add(key)
    return typed, incidental


def check(args):
    report = json.loads(gzip.decompress(checked(args.report, args.report_sha256)))
    pilot = args.pilot_item
    require(report["phase"] == ("canary" if pilot else "full"), "Wrong report phase")
    require(
        (report["raw_sha256"], report["paired_archive_sha256"], report["exception_sha256"])
        == (RAW_SHA, PAIRED, EXCEPTIONS),
        "Reported input digests differ",
    )
    enrollment = {row["item"]: row for row in report["rows"]}
    require(len(enrollment) == len(report["rows"]), "Duplicate reported citation item")
    pilot_record = int(pilot.split("/")[1]) if pilot else None
    exceptions = json.loads(checked(args.exceptions, EXCEPTIONS))
    by_parent = {x["pointer"].rsplit("/", 1)[0]: x for x in exceptions}
    typed, incidental = doi_index(args.catalog)
    paired, unpaired, item_pmids = defaultdict(set), set(), {}
    counts = Counter()
    presence = {
        role: dict.fromkeys(ITEM_PRESENCE.values(), 0) for role in ("reference", "bibliography")
    }
    raw_count = 0
    for index, record in iter_records(args.raw):
        raw_count += 1
        if pilot_record is not None and index != pilot_record:
            continue
        for item, role, obj in citation_items(record, index):
            pmid_values = {k: obj[k] for k in ("pubmed", "Pubmed-ID") if k in obj}
            ids = set()
            for value in pmid_values.values():
                text = str(value).strip()
                require(
                    type(value) in {str, int} and re.fullmatch("[0-9]+", text) and int(text),
                    "Unexpected PMID value in the frozen snapshot",
                )
                ids.add(str(int(text)))
            counts[role + "_items"] += 1
            if args.include_item_presence:
                key = ITEM_PRESENCE[bool(typed.get(item)), bool(ids)]
                presence[role][key] += 1
            if typed.get(item):
                for pmid in ids:
                    paired[pmid].update(typed[item])
                if ids:
                    counts["paired_items"] += 1
                continue
            if not ids:
                continue
            row = enrollment[item]
            require(
                row["source_role"] == role
                and type(row["bacdive_id"]) is int
                and row["bacdive_id"] == record["General"]["BacDive-ID"]
                and row["pmids"] == sorted(ids)
                and same_json(row["pmid_fields"], pmid_values),
                "Reported PMID owner differs",
            )
            require(
                {v["key"] for v in row["doi_tokens_elsewhere_on_this_item"]}
                == incidental.get(item, set()),
                "Incidental DOI mismatch",
            )
            attribution = by_parent.get(item)
            expected = (
                []
                if not attribution
                else [
                    (
                        attribution["pointer"],
                        attribution["source_pmid"],
                        attribution["attributed_doi"],
                        attribution["raw_value"],
                    )
                ]
            )
            actual = [
                (v["pointer"], v["pmid"], v["external_doi"], v["raw_field_value"])
                for v in row["external_attributions"]
            ]
            require(actual == expected, "External attribution differs")
            counts[role + "_without_typed_doi"] += 1
            counts["items_with_untyped_doi"] += bool(incidental.get(item))
            counts["items_with_external_attribution"] += bool(attribution)
            unpaired.update(ids)
            item_pmids[item] = ids
    require(
        raw_count == RECORDS and item_pmids.keys() == enrollment.keys(), "Item membership differs"
    )
    require(
        same_json(report["frozen_records_verified"], raw_count), "Reported record count differs"
    )
    require(not pilot or pilot in item_pmids, "Pilot citation item absent")
    known_pairs = defaultdict(set)
    for doi, evidence in json.loads(gzip.decompress(checked(args.paired, PAIRED)))[
        "doi_keys"
    ].items():
        for pmid in evidence["same_item_pmids"]:
            known_pairs[pmid].add(doi)
    if pilot:
        paired = known_pairs
    else:
        require(paired == known_pairs, "Complete independent paired-ID index differs")
    for item, ids in item_pmids.items():
        require(
            {p: sorted(paired.get(p, set())) for p in ids}
            == enrollment[item]["doi_keys_paired_with_pmid_on_other_items"],
            "Elsewhere-paired DOI differs",
        )
    counts["distinct_unpaired_pmids"] = len(unpaired)
    counts["also_paired_elsewhere"] = len(unpaired & paired.keys())
    counts["absent_from_all_pairs"] = len(unpaired - paired.keys())
    counts["distinct_paired_pmids"] = len(paired)
    reported_counts = {
        "reference_doi_items": counts["reference_items"],
        "bibliography_doi_items": counts["bibliography_items"],
        "invalid_pmid_fields": 0,
        "items_with_pmid_and_typed_doi": counts["paired_items"],
        "items_without_valid_pmid": (
            counts["reference_items"]
            + counts["bibliography_items"]
            - counts["paired_items"]
            - len(item_pmids)
        ),
        "items_with_pmid_without_typed_doi": len(item_pmids),
        "distinct_pmids_without_typed_doi_on_at_least_one_item": len(unpaired),
        "such_pmids_paired_somewhere_else_in_raw": counts["also_paired_elsewhere"],
        "such_pmids_absent_from_raw_paired_index": counts["absent_from_all_pairs"],
        "such_items_with_another_literal_doi_on_same_item": counts["items_with_untyped_doi"],
        "such_items_with_external_attribution": counts["items_with_external_attribution"],
    }
    require(same_json(report["summary"], reported_counts), "Reported summary differs")
    result = {
        "phase": report["phase"],
        "raw_sha256": RAW_SHA,
        "catalog_sha256": CATALOG,
        "report_sha256": args.report_sha256,
        "exception_sha256": EXCEPTIONS,
        "paired_sha256": PAIRED,
        "counts": counts,
        "verified_items": len(item_pmids),
    }
    if args.include_item_presence:
        result["identifier_presence_by_item_role"] = presence
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "catalog", "paired", "exceptions", "report", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--report-sha256", required=True)
    parser.add_argument("--pilot-item")
    parser.add_argument("--include-item-presence", action="store_true")
    args = parser.parse_args()
    publish(args.output, (json.dumps(check(args), sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    main()
