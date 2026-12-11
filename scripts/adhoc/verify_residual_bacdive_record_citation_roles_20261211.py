"""Read back the September residual citation-role table from the release TSV and raw JSON.

2026-12-11. Recompute physical rows and bibliographic flags without the content
Parquet partitions or the SQLite DOI catalogue. Save aggregate, private checks.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
from collections import Counter
from pathlib import Path

from inventory_assembly_bacdive_citations_20261209 import STRAININFO_DATASET
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import checked
from measure_bacdive_citation_depth_20261209 import eligible, save_private, scope_bits
from prepare_bacdive_citation_20261208 import digest, encoded
from residual_bacdive_record_citation_roles_20261211 import (
    CENSUS,
    HEADER,
    IDENTITY,
    PILOT,
    PINS,
    PUBLICATION_ID,
    SOURCE,
    STATUS,
    prior_identities,
    residual_scope,
)
from summarize_bacdive_locator_join_20261209 import MEMBER, RELEASE
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_doi_catalog_20261209 import reference_id, require, source_rows


def raw_refs(record):
    """Count records containing an @ref key or at least one normalizable @ref ID."""
    present = valid = False
    pending = [record]
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            if "@ref" in node:
                present = True
                value = node["@ref"]
                tokens = value if isinstance(value, list) else [value]
                valid = any(reference_id(v) is not None for v in tokens)
                if valid:
                    break
            pending.extend(node.values())
    return present, valid


def raw_record_result(index, record):
    issues = []
    ext = source_rows(index, record, issues)
    roles = {row[1] for row in ext["doi_occurrences"]}
    typed = {
        row[5] for row in ext["doi_occurrences"] if row[1] in ("bibliography_doi", "reference_doi")
    }
    db_key = "10.1099/ijsem.0.004332"
    ds = {doi for doi in typed if STRAININFO_DATASET.fullmatch(doi)}
    if typed - ds - {db_key}:
        resource = "at_least_one_other_key"
    elif db_key in typed:
        resource = "lpsn_and_straininfo_only" if ds else "lpsn_only"
    else:
        resource = "straininfo_only" if ds else "no_typed_key"
    sources = {
        (True, True): "both",
        (True, False): "numbered_only",
        (False, True): "bibliography_only",
        (False, False): "neither",
    }
    errors = {m["role"] for m in issues}
    field_link = bool(ext["field_reference_links"])
    values = (
        field_link,
        "record_doi" in roles,
        "text_candidate" in roles,
        "reference_doi" in errors,
        "bibliography_doi" in errors,
    )
    flags = (
        "unique",
        sources["reference_doi" in roles, "bibliography_doi" in roles],
        resource,
        *(str(int(v)) for v in values),
    )
    return flags, raw_refs(record)


def physical_check(args, reported, *, pilot_ordinal=PILOT, observe_predicate=None):
    """Verify all retained identities, optionally observing their predicate during the same read."""
    predicates = residual_scope(args.root)
    exclusions = prior_identities(args.root)
    scope, ends, bitmaps = scope_bits(args.root / "selected-review-scope-v1")
    require(
        sum(p["last"] - p["first"] + 1 for p in scope["partitions"]) == 17637435,
        "Unexpected physical scope",
    )
    hasher = hashlib.sha256()
    links = {}
    counts = Counter()
    member = "merged-kg_edges.tsv"
    with (args.release / member).open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        h = header.decode().rstrip("\r\n").split("\t")
        pred, source, publication = (
            h.index(k) for k in ("predicate", "primary_knowledge_source", "publications")
        )
        predicate_bytes = {p.encode() for p in predicates}
        for n, row in enumerate(stream, 1):
            hasher.update(row)
            if args.pilot and n != pilot_ordinal:
                continue
            cells = row.split(b"\t", max(pred, source) + 1)
            if (
                cells[source] != SOURCE.encode()
                or cells[pred] not in predicate_bytes
                or not eligible(n, ends, bitmaps)
            ):
                continue
            if n in exclusions:
                continue
            sha = digest(row)
            urn = occurrence_id(
                manifest_sha256=RELEASE,
                member=member,
                member_sha256=MEMBER,
                row_number=n,
                row_sha256=sha,
            )
            require(n in reported and reported[n][:2] == (urn, sha), "Physical TSV triple differs")
            pubs = row.split(b"\t", publication + 1)[publication].decode().strip(" ").split("|")
            ids = {int(m[1]) for s in pubs if (m := PUBLICATION_ID.fullmatch(s.strip(" ")))}
            require(len(ids) <= 1, "Multiple record IDs in the publications field")
            links[n] = next(iter(ids), None)
            counts[cells[pred].decode()] += 1
            if observe_predicate is not None:
                observe_predicate(n, cells[pred])
    require(
        hasher.hexdigest() == MEMBER and links.keys() == reported.keys(),
        "Release bytes or scope differ",
    )
    if not args.pilot:
        require(counts == predicates, "Recomputed physical counts differ")
    return links


def check(args):
    source = args.output / ("pilot.tsv" if args.pilot else "physical-record-roles.tsv.gz")
    data = source.read_bytes()
    tsv = data if args.pilot else gzip.decompress(data)
    reader = csv.DictReader(io.StringIO(tsv.decode()), delimiter="\t")
    require(reader.fieldnames == list(HEADER), "Unexpected table columns")
    reported = {int(r[IDENTITY[0]]): tuple(r[k] for k in (*IDENTITY[1:], *STATUS)) for r in reader}
    require(
        len(tsv.splitlines()) == len(reported) + 1
        and len(reported) == (1 if args.pilot else 272818),
        "Row count differs",
    )
    links = physical_check(args, reported)
    selected = set(links.values()) - {None}
    native = {}
    for index, record in iter_records(args.raw):
        key = record["General"]["BacDive-ID"]
        if key in selected:
            require(key not in native, "Nonunique native record")
            native[key] = raw_record_result(index, record)
    status_counts = {name: Counter() for name in STATUS}
    no_key = no_valid = no_links = 0
    for n, key in links.items():
        if key in native:
            flags, (present, valid) = native[key]
            no_key += not present
            no_valid += not valid
            no_links += flags[3] == "0"
        else:
            flags = (
                "no_exact_publication_uri" if key is None else "missing_raw_record",
                *("unknown",) * 7,
            )
        require(reported[n][2:] == flags, "Exported bibliographic status differs from raw record")
        for name, value in zip(STATUS, flags, strict=True):
            status_counts[name][value] += 1
    result = dict(
        physical_originals=len(links),
        distinct_explicit_identifiers=len(selected),
        distinct_resolved_records=len(native),
        physical_tsv_sha256=digest(tsv),
        published_file_sha256=digest(data),
        native_records_sha256=RAW_SHA,
        release_member_sha256=MEMBER,
        statuses=status_counts,
        physical_unique_record_without_any_native_ref_key=no_key,
        physical_unique_record_without_normalizable_ref_id=no_valid,
        physical_unique_record_without_doi_related_field_link=no_links,
        scientific_assessments_added=0,
    )
    if args.pilot:
        save_private(args.output / "independent-pilot.json", encoded(result))
        return
    pilot_result = json.loads(args.verified_pilot.read_bytes())
    expected_pilot = (
        "\t".join(HEADER) + "\n" + "\t".join((str(PILOT), *reported[PILOT])) + "\n"
    ).encode()
    require(
        pilot_result["physical_originals"] == 1
        and pilot_result["physical_tsv_sha256"] == digest(expected_pilot)
        and (args.output / "pilot.tsv").read_bytes() == expected_pilot
        and pilot_result["physical_unique_record_without_any_native_ref_key"]
        == int(not native[links[PILOT]][1][0])
        and pilot_result["physical_unique_record_without_normalizable_ref_id"]
        == int(not native[links[PILOT]][1][1]),
        "Independent pilot seal differs",
    )
    summary = json.loads((args.output / "summary.json").read_bytes())
    joint = Counter(f"{fields[3]}/{fields[5]}" for fields in reported.values())
    negative = sum(
        status_counts["typed_doi_roles"][role] for role in ("neither", "bibliography_only")
    )
    strict = sum(fields[5] == fields[8] == "0" for fields in reported.values())
    census = {
        tuple(s.split("\t")[:3])
        for s in checked(args.root / CENSUS, PINS[CENSUS]).decode().splitlines()
    }
    subset = ["\t".join(("ordinal", *HEADER[1:]))]
    for n, fields in sorted(reported.items()):
        if (str(n), *fields[:2]) in census:
            subset.append("\t".join((str(n), *fields)))
    require(
        (args.output / "census-overlap.tsv").read_bytes() == ("\n".join(subset) + "\n").encode()
        and len(subset) - 1 == summary["census_overlap"] == 9,
        "Census overlap differs",
    )
    require(
        summary["physical_tsv_sha256"] == digest(tsv)
        and summary["status_counts"] == status_counts
        and summary["typed_doi_role_by_numbered_doi_link"] == joint
        and summary["unique_record_without_typed_numbered_doi"] == negative
        and summary["same_negative_without_malformed_numbered_exception"] == strict
        and summary["unique_record_without_doi_bearing_numbered_reference_field_link"] == no_links,
        "Published counts differ",
    )
    save_private(args.output / "independent-full.json", encoded(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "raw", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    os.umask(0o077)
    check(parser.parse_args())
