"""Index same-item DOI and PMID metadata offline for EdgeMech #321, 2026-12-09.

Read frozen BacDive JSON, lexical catalogue and #432 roster receipt. Publish a
private gzip JSON acquisition roster with source pointers and bounded field links.
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import stat
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from catalog_bacdive_dois_20261209 import doi_literals, pointer, ref_key, references
from export_typed_bacdive_doi_roster_20261209 import TYPED, gzip_bytes, line_bytes, require
from lookup_release_bacdive_citations_20261209 import CATALOG, checked
from qualify_bacdive_doi_resource_types_20261209 import SCHEME
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

RESOURCE_RECEIPT = "73a8d18fbd0389223742a212b38abac1d20c8263d0984b7f4e5eb0ba689c248e"
PILOT = (42, 63)
PILOT_KEY = "10.1099/ijs.0.02911-0"
PMID_FIELDS = {"pubmed", "Pubmed-ID"}


def objects(value, path):
    if isinstance(value, dict):
        yield path, value
    elif isinstance(value, list):
        yield from ((path + (i,), obj) for i, obj in enumerate(value) if isinstance(obj, dict))


def items(record, index):
    """Only the same raw citation object may join identifiers."""
    for path, obj in references(record).items():
        yield "reference_doi", pointer(index, path), obj, ("doi/url",)
    for path, external in objects(record.get("External links"), ("External links",)):
        for loc, obj in objects(external.get("literature"), path + ("literature",)):
            yield "bibliography_doi", pointer(index, loc), obj, ("DOI", "doi")


def pmid_fields(obj, item):
    output = {}
    invalid = 0
    for field, value in obj.items():
        if "pubmed" not in field.casefold() and "pmid" not in field.casefold():
            continue
        require(field in PMID_FIELDS, f"Unexpected identifier field at {item}")
        text = str(value).strip()
        if (
            type(value) not in (int, str)
            or not text.isascii()
            or not text.isdigit()
            or not int(text)
        ):
            invalid += 1
            continue
        output.setdefault(str(int(text)), item + "/" + field)
    return output, invalid


def present(value):
    return isinstance(value, str) and value.strip().casefold() not in {
        "",
        "-",
        "na",
        "n/a",
        "null",
        "unknown",
    }


def entry():
    return {"mentions": Counter(), "examples": {}, "same_item_pmids": {}}


def item_sources(record, index, shapes):
    sources = {}
    for role, item, obj, fields in items(record, index):
        shapes[role + "_items"] += 1
        doi_values = [obj[field] for field in fields if field in obj]
        pmid_values = [obj[field] for field in PMID_FIELDS if field in obj]
        doi_array = any(isinstance(value, list) for value in doi_values)
        pmid_array = any(isinstance(value, list) for value in pmid_values)
        item_keys = {
            token[3]
            for value in doi_values
            if isinstance(value, str)
            for token in doi_literals(value)
        }
        pmids, invalid = pmid_fields(obj, item)
        shapes["items_with_doi_array"] += int(doi_array)
        shapes["items_with_pmid_array"] += int(pmid_array)
        shapes["items_with_multiple_distinct_scalar_dois"] += int(len(item_keys) > 1)
        shapes["items_with_multiple_distinct_scalar_pmids"] += int(len(pmids) > 1)
        shapes["items_with_invalid_pmid_field"] += int(bool(invalid))
        shapes["items_with_plural_pmid_text"] += int(
            any(isinstance(v, str) and len(re.findall(r"[0-9]+", v)) > 1 for v in pmid_values)
        )
        for field in fields:
            if isinstance(obj.get(field), str):
                sources[role, item + "/" + field.replace("/", "~1")] = (
                    obj,
                    field,
                    pmids,
                    invalid,
                    doi_array or len(item_keys) != 1,
                )
    return sources


def add_record(roster, db, index, record, shapes):
    strain = record["General"]["BacDive-ID"]
    require(
        db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (index,)).fetchone()
        == (strain,),
        "Catalogue and raw record identities differ",
    )
    sources = item_sources(record, index, shapes)
    ref_ids = Counter(ref_key(obj.get("@id")) for obj in references(record).values())
    links = dict(
        db.execute(
            "SELECT reference_id, min(ref_pointer) FROM field_reference_links "
            "WHERE record_index=? GROUP BY reference_id",
            (index,),
        )
    )
    query = (
        "SELECT role,pointer,normalized_doi,raw_token,start_char,end_char,reference_id "
        "FROM doi_occurrences WHERE record_index=? AND role IN (?,?) ORDER BY pointer,start_char"
    )
    for role, doi_ptr, key, token, start, end, ref in db.execute(query, (index, *TYPED)):
        require(
            (role, doi_ptr) in sources, "Typed DOI outside a recognized immediate citation item"
        )
        obj, field, pmids, invalid, unresolved_doi = sources[role, doi_ptr]
        literals = list(doi_literals(obj[field]))
        require(
            (token, start, end, key) in literals, "Raw DOI span disagrees with frozen catalogue"
        )
        row = roster.setdefault(key, entry())
        counts = row["mentions"]
        counts[role] += 1
        example = {"bacdive_id": strain, "doi_pointer": doi_ptr}
        row["examples"].setdefault(role, example)
        if role == "reference_doi":
            require(ref == ref_key(obj.get("@id")), "Reference ID disagrees")
            if ref is not None and ref in links:
                if ref_ids[ref] == 1:
                    counts["unique_reference_with_raw_owner_link"] += 1
                    row["examples"].setdefault(
                        "raw_owner_link",
                        {
                            **example,
                            "reference_id": ref,
                            "ref_pointer_sha256": hashlib.sha256(links[ref].encode()).hexdigest(),
                        },
                    )
                else:
                    counts["ambiguous_reference_owner_link"] += 1
        if present(obj.get("journal")):
            counts["same_item_journal"] += 1
        if present(obj.get("title")):
            counts["same_item_title"] += 1
        if invalid:
            counts["with_invalid_pmid_field"] += 1
        if not pmids:
            counts["without_valid_same_item_pmid"] += 1
            continue
        if unresolved_doi:
            counts["withheld_multiple_dois_in_field"] += 1
            continue
        counts["with_same_item_pmid"] += 1
        for pmid, pmid_ptr in pmids.items():
            examples = row["same_item_pmids"].setdefault(pmid, {})
            examples.setdefault(role, {**example, "pmid_pointer": pmid_ptr})


def summarize(roster):
    reverse = defaultdict(set)
    for doi, row in roster.items():
        for pmid in row["same_item_pmids"]:
            reverse[pmid].add(doi)
    groups, mentions = Counter(), Counter()
    shared = {pmid: sorted(keys) for pmid, keys in sorted(reverse.items()) if len(keys) > 1}
    conflicting = []
    for doi, row in sorted(roster.items()):
        pmids = row["same_item_pmids"]
        counts = row["mentions"]
        dataset = bool(SCHEME.fullmatch(doi))
        if len(pmids) > 1:
            conflicting.append(doi)
        row["shared_pmids"] = sorted(p for p in pmids if p in shared)
        row["resource_type_from_scheme"] = "StrainInfo dataset" if dataset else "unclassified"
        if pmids:
            bucket = "same_item_pmid"
        elif counts["same_item_journal"]:
            bucket = "journal_field_without_pmid"
        elif counts["same_item_title"]:
            bucket = "title_field_only_without_pmid_or_journal"
        else:
            bucket = "no_pmid_title_or_journal"
        row["metadata_triage"] = bucket
        groups[("dataset_" if dataset else "unclassified_") + bucket] += 1
        mentions.update(counts)
    return {
        "keys": len(roster),
        "mentions": dict(mentions),
        "metadata_triage": dict(groups),
        "distinct_same_item_pmids": len(reverse),
        "doi_pmid_pairs": sum(len(x) for x in reverse.values()),
        "dois_with_multiple_reported_pmids": conflicting,
        "pmids_reported_for_multiple_dois": shared,
        "formal_scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


def build(args):
    population = json.loads(checked(args.resource_receipt, RESOURCE_RECEIPT))["global"]
    roster = {}
    shapes = Counter()
    source_records = selected = 0
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        db.execute("PRAGMA query_only=ON")
        for index, record in iter_records(args.raw):
            source_records += 1
            if args.phase == "full" or (index, record["General"]["BacDive-ID"]) == PILOT:
                selected += 1
                add_record(roster, db, index, record, shapes)
    require(
        source_records == 99392 and selected == (1 if args.phase == "canary" else source_records),
        "Unexpected frozen raw population",
    )
    summary = summarize(roster)
    summary["raw_item_shapes"] = dict(shapes)
    if args.phase == "full":
        require(
            hashlib.sha256(line_bytes(roster)).hexdigest() == population["all_keys_plain_sha256"]
            and hashlib.sha256(line_bytes(k for k in roster if not SCHEME.fullmatch(k))).hexdigest()
            == population["unclassified_keys_plain_sha256"],
            "Frozen DOI populations differ",
        )
        require(
            summary["mentions"]["reference_doi"] == 173899
            and summary["mentions"]["bibliography_doi"] == 57456,
            "Unexpected typed incidence total",
        )
    else:
        require(
            set(roster[PILOT_KEY]["same_item_pmids"]["15545468"]) == set(TYPED),
            "Canary lost the authenticated paired reference and bibliography items",
        )
    return {
        "phase": args.phase,
        "raw_sha256": RAW_SHA,
        "catalog_sha256": CATALOG,
        "resource_receipt_sha256": RESOURCE_RECEIPT,
        "selected_records": selected,
        "summary": summary,
        "doi_keys": roster,
    }


def publish(path, data):
    """Atomically create a fresh 0600 path and verify the published file descriptor."""
    with tempfile.NamedTemporaryFile(dir=path.parent) as stage:
        stage.write(data)
        stage.flush()
        os.fsync(stage.fileno())
        os.link(stage.name, path)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
            held = os.fstat(stream.fileno())
            require(
                os.path.samestat(held, os.fstat(stage.fileno()))
                and stat.S_ISREG(held.st_mode)
                and stat.S_IMODE(held.st_mode) == 0o600
                and stream.read() == data,
                "Persisted private roster differs",
            )
            final = path.lstat()
            require(os.path.samestat(held, final) and final.st_mode == held.st_mode,
                    "Final private output identity or mode differs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "catalog", "resource-receipt", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    result = build(args)
    data = gzip_bytes((json.dumps(result, separators=(",", ":"), sort_keys=True) + "\n").encode())
    publish(args.out, data)
    print(hashlib.sha256(data).hexdigest(), args.phase, result["summary"]["keys"], "DOI keys")
