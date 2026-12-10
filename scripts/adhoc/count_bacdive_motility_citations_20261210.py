"""Count field-owned citations for both signed September BacDive motility objects, 2026-12-10.

Read the frozen edge member, eligibility census, signed one-row lookup, raw strain
download and citation catalogue. Write one private pilot or the full private accounting.
"""

import argparse
import gzip
import hashlib
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from count_bacdive_gram_oppositions_20261210 import PREDICATE, SOURCE, STRAIN, private_read, sha
from count_metatraits_accession_endpoints_20261209 import (
    BASE_SHA,
    RELEASE_SHA,
    authenticated_json,
    require,
)
from count_metatraits_aerobic_percentages_20261210 import HEADER_SHA
from join_opposed_gram_references_20261210 import (
    CATALOG_SHA,
    load_catalog,
    morphology_fields,
    record_dois,
    reference_key,
)
from join_signed_gram_citations_20261210 import canonical
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

LOOKUP = "4a79d687660ac7689a14fdc6e23e4a0c8ee9c6662015ac48bf722eef037b8961"
SIGNS = {b"METPO:1000702": "yes", b"METPO:1000703": "no"}
OTHER = {"yes": "no", "no": "yes"}


def motility_value(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    return value.strip().lower() if isinstance(value, str) else None


def release_rows(path, census, lookup, full):
    require(
        census["by_source"][SOURCE.decode()]["excluded"] == 0
        and census["edge_member_sha256"] == lookup["edge_member_sha256"] == RELEASE_SHA
        and census["release_manifest_sha256"] == lookup["release_manifest_sha256"]
        and census["scope_manifest_sha256"] == lookup["scope_manifest_sha256"]
        and lookup["scope_disposition"] == "eligible",
        "Different release or eligibility scope",
    )
    rows = []
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.readline()
        require(sha(header) == HEADER_SHA, "Unexpected release columns")
        hasher.update(header)
        for number, line in enumerate(stream, 1):
            hasher.update(line)
            if not full and number != lookup["ordinal"]:
                continue
            if b"\tbiolink:has_phenotype\tMETPO:100070" not in line:
                continue
            cells = line.split(b"\t")
            if cells[4] != SOURCE or cells[1] != PREDICATE or cells[2] not in SIGNS:
                continue
            match = STRAIN.fullmatch(cells[0])
            require(match is not None, "Unexpected subject outside the BacDive strain ID namespace")
            require(
                cells[21] == b"https://bacdive.dsmz.de/strain/" + match[1],
                "Unexpected publications field for this frozen selection",
            )
            row_hash = sha(line)
            identity = occurrence_id(
                manifest_sha256=census["release_manifest_sha256"],
                member="merged-kg_edges.tsv",
                member_sha256=RELEASE_SHA,
                row_number=number,
                row_sha256=row_hash,
            )
            rows.append(
                dict(
                    ordinal=number,
                    occurrence_id=identity,
                    row_sha256=row_hash,
                    bacdive_id=int(match[1]),
                    sign=SIGNS[cells[2]],
                )
            )
    require(
        hasher.hexdigest() == RELEASE_SHA and number == census["eligible"] + census["excluded"],
        "Incomplete or different release member",
    )
    pilot = [r for r in rows if r["ordinal"] == lookup["ordinal"]]
    require(
        len(pilot) == 1
        and pilot[0]["occurrence_id"] == lookup["occurrence_id"]
        and pilot[0]["row_sha256"] == lookup["row_sha256"],
        "Enrolled occurrence differs",
    )
    return rows


def source_records(raw, catalogue, selected):
    records = defaultdict(list)
    with closing(sqlite3.connect(":memory:")) as db:
        load_catalog(db, catalogue, CATALOG_SHA)
        db.row_factory = sqlite3.Row
        expected = defaultdict(list)
        for index, strain in db.execute(
            "SELECT record_index,bacdive_id FROM records ORDER BY record_index"
        ):
            if strain in selected:
                expected[strain].append(index)
        for index, record in iter_records(raw):
            strain = record["General"]["BacDive-ID"]
            if strain in selected:
                mentions = record_dois(db, index)
                fields, other = morphology_fields(
                    record, index, mentions, "motility", OTHER, motility_value
                )
                records[strain].append(
                    dict(
                        raw_index=index,
                        fields=fields,
                        other_values=other,
                        record_doi_mentions=mentions,
                    )
                )
        for strain in selected:
            require(
                [r["raw_index"] for r in records[strain]] == expected[strain],
                "Catalogue and raw strain identity differ",
            )
    return records


def describe(row, records):
    keys = set()
    refs = Counter()
    roles = set()
    matching = []
    opposite = []
    for record in records:
        roles.update(m["role"] for m in record["record_doi_mentions"])
    if len(records) == 1:
        record = records[0]
        matching = record["fields"][row["sign"]]
        opposite = record["fields"][OTHER[row["sign"]]]
        for field in matching:
            if field["raw_references"] in (None, "", []):
                refs["missing_explicit_reference"] += 1
                continue
            for binding in field["bindings"]:
                if reference_key(binding["raw_id"]) is None:
                    refs["invalid_reference_id"] += 1
                elif binding["resolution"] != "unique":
                    refs[binding["resolution"]] += 1
                else:
                    item = binding["items"][0]
                    dois = {d["normalized_doi"] for d in item["doi_mentions"]}
                    refs["unique_with_doi" if dois else "unique_without_doi"] += 1
                    if item["pubmed"] not in (None, "", []):
                        refs["unique_with_pubmed_value"] += 1
                    keys.update(dois)
        if keys:
            status = "matching_field_with_doi"
        elif matching:
            status = "matching_field_without_doi"
        else:
            status = "no_matching_sign"
    else:
        status = "ambiguous_record" if records else "missing_record"
    return {
        **row,
        "status": status,
        "matching_fields": [f["field_pointer"] for f in matching],
        "opposite_fields": [f["field_pointer"] for f in opposite],
        "direct_doi_keys": sorted(keys),
        "reference_bindings": dict(refs),
        "record_roles_present": sorted(roles),
    }


def summarize(rows):
    direct = {key for row in rows for key in row["direct_doi_keys"]}
    binding_counts = Counter()
    role_only = Counter()
    for row in rows:
        binding_counts.update(row["reference_bindings"])
        if not row["direct_doi_keys"]:
            role_only.update(row["record_roles_present"])
    return dict(
        occurrences=len(rows),
        subjects=len({r["bacdive_id"] for r in rows}),
        source_dispositions=dict(Counter(r["status"] for r in rows)),
        multiple_matching_fields=sum(len(r["matching_fields"]) > 1 for r in rows),
        both_raw_signs=sum(bool(r["matching_fields"] and r["opposite_fields"]) for r in rows),
        opposite_sign_only=sum(
            bool(not r["matching_fields"] and r["opposite_fields"]) for r in rows
        ),
        occurrences_with_missing_explicit_refs=sum(
            "missing_explicit_reference" in r["reference_bindings"] for r in rows
        ),
        reference_bindings=dict(binding_counts),
        distinct_direct_doi_keys=len(direct),
        raw_roles_in_occurrences_without_direct_doi=dict(role_only),
    )


def report(rows, sources):
    entries = [describe(row, sources[row["bacdive_id"]]) for row in rows]
    strains = sorted({row["bacdive_id"] for row in rows})
    released_signs = defaultdict(set)
    for row in rows:
        released_signs[row["bacdive_id"]].add(row["sign"])
    role_keys = defaultdict(set)
    direct = {key for r in entries for key in r["direct_doi_keys"]}
    direct_and_bibliographic = 0
    for strain in strains:
        if len(sources[strain]) != 1:
            continue
        for mention in sources[strain][0]["record_doi_mentions"]:
            role_keys[mention["role"]].add(mention["normalized_doi"])
    for entry in entries:
        if entry["direct_doi_keys"]:
            mentions = sources[entry["bacdive_id"]][0]["record_doi_mentions"]
            bibliography = {
                m["normalized_doi"] for m in mentions if m["role"] == "bibliography_doi"
            }
            direct_and_bibliographic += bool(bibliography.intersection(entry["direct_doi_keys"]))
    return dict(
        inputs=dict(
            release=RELEASE_SHA,
            eligibility=BASE_SHA,
            lookup=LOOKUP,
            raw=RAW_SHA,
            catalogue=CATALOG_SHA,
        ),
        rows=entries,
        records={str(i): sources[i] for i in strains},
        distinct_record_keys_by_role={role: len(keys) for role, keys in role_keys.items()},
        direct_doi_keys_also_in_enrolled_bibliography=len(direct & role_keys["bibliography_doi"]),
        occurrences_with_same_key_in_direct_reference_and_own_bibliography=direct_and_bibliographic,
        released_both_sign_subjects=sum(len(values) == 2 for values in released_signs.values()),
        summary=summarize(entries),
        by_sign={s: summarize([r for r in entries if r["sign"] == s]) for s in OTHER},
        individual_review_credit=0,
    )


def run(args):
    census = authenticated_json(args.baseline, BASE_SHA)
    lookup = authenticated_json(args.lookup, LOOKUP)
    rows = release_rows(args.edges, census, lookup, args.verified_canary is not None)
    sources = source_records(args.raw, args.catalogue, {r["bacdive_id"] for r in rows})
    pilot = report([r for r in rows if r["ordinal"] == lookup["ordinal"]], sources)
    require(
        pilot["summary"]["source_dispositions"] == {"matching_field_with_doi": 1},
        "Pilot must exercise the own-field DOI route",
    )
    result = pilot
    if args.verified_canary is not None:
        retained = private_read(args.verified_canary)
        require(
            gzip.decompress(retained) == canonical(pilot),
            "Pilot differs from physical source readback",
        )
        result = report(rows, sources)
        result["pilot_sha256"] = sha(retained)
    payload = gzip.compress(canonical(result), mtime=0)
    save_once(args.out, payload)
    require(private_read(args.out) == payload, "Published result differs")
    print(sha(payload), result["summary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("edges", "baseline", "lookup", "raw", "catalogue", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-canary", type=Path)
    run(parser.parse_args())
