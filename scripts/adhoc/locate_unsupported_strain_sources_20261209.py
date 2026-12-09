"""Locate raw collection-field candidates for unsupported release strain spellings, #321.

2026-12-09. Inputs: frozen census, selected scope, authenticated endpoint prefilter
and BacDive accession index. Write private release-to-source locators; a shared
producer spelling alone does not certify a strain identity or scientific claim.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import lookup_release_bacdive_citations_20261209 as lookup
import measure_release_accession_coverage_20261209 as accession
from lookup_release_collection_accession_20261209 import matches
from prefilter_release_accession_partitions_20261209 import RULES
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import raw_accessions

PREFILTER = "92506a7bfcd08032a23d6d663f14aaf847bc8f5354a627dc5b08e449344c6c2d"
INDEX = "eed7c10103e5c81929520d6d0e06d75294d6505e32376bc94eca7f8fd1c8c4bc"
INDEX_RECEIPT = "98ad1d47a0dea8fc40109adb8e5e36c18319200ca49528fd0a4c6c056d031c4b"
PREFIX = "kgmicrobe.strain:"


def source_candidates(db, term):
    # Keep the release spelling intact. The permissive producer may map several
    # distinct raw tokens or biological records onto exactly the same endpoint.
    slug = term.removeprefix(PREFIX)
    fields = []
    positions = set()
    literals = set()
    for index, projection in db.execute(
        "SELECT record_index, projection FROM tokens JOIN records USING(record_index) "
        "WHERE encoded = ? ORDER BY record_index", (slug,),
    ):
        record = json.loads(projection)
        record_fields = []
        for ptr, value, _ in raw_accessions(record, index):
            for literal, span in matches(value, slug):
                record_fields.append({"pointer": ptr, "literal": literal, **span})
                literals.add(literal)
        if not record_fields:
            raise ValueError("Indexed source record does not reproduce the endpoint spelling")
        positions.add(index)
        fields.append({"index": index, "bacdive_id": record["General"]["BacDive-ID"],
                       "tokens": record_fields})
    if not fields:
        disposition = "no_raw_collection_match"
    elif len(positions) > 1:
        disposition = "multiple_raw_records"
    elif len(literals) > 1:
        disposition = "multiple_literal_spellings_in_one_record"
    else:
        disposition = "one_raw_record_one_literal"
    return {"disposition": disposition, "raw_records": fields}


def read_partition(reader, index_db, descriptor, spellings):
    part = descriptor["partition"]
    table, bits = reader.shard(part)
    header = reader.census["source"]["header"]
    roles = {role: header.index(role) for role in ("subject", "object")}
    first = descriptor["first"]
    rows = []
    for offset, (number, raw) in enumerate(zip(
        table["row_number"].to_pylist(), table["source_row"].to_pylist(), strict=True,
    )):
        if number != first + offset:
            raise ValueError("Unexpected release ordinal")
        if not bits[offset // 8] & (1 << (offset % 8)):
            continue
        supported, other_roles = accession.endpoints(raw, header)
        if supported or not other_roles:
            continue
        values = raw.decode().rstrip("\r\n").split("\t")
        endpoints = {role: values[roles[role]] for role in other_roles}
        for term in endpoints.values():
            if term not in spellings:
                spellings[term] = source_candidates(index_db, term)
        rows.append({"ordinal": number, "row_sha256": lookup.digest(raw),
                     "endpoints": endpoints, "explicit_locator": bool(lookup.locate(raw, header)[0])})
    if len(rows) != descriptor["counts"]["unsupported_only"]:
        raise ValueError("Selected unsupported-only population differs from the verified prefilter")
    return rows


def prepare(census_dir, scope_dir, prefilter_path, index_dir, phase):
    for module, expected in RULES.items():
        lookup.checked(Path(module.__file__), expected)
    prefilter = json.loads(lookup.checked(prefilter_path, PREFILTER))
    census = json.loads(lookup.checked(census_dir / "census-manifest.json", lookup.CENSUS))
    scope = json.loads(lookup.checked(scope_dir / "selected-scope-manifest.json", lookup.SCOPE))
    receipt = index_dir / "index-readback.json"
    lookup.checked(receipt, INDEX_RECEIPT)
    accession.applicable_readback(receipt, INDEX_RECEIPT, INDEX)
    reader = lookup.ReleaseLookup(census_dir, scope_dir, census, scope, None, None)
    partitions = [p for p in prefilter["partitions"] if p["counts"]["unsupported_only"]
                  and (phase == "full" or p["partition"] == 150)]
    spellings, rows = {}, []
    with accession.open_index(index_dir / "accessions.sqlite", INDEX) as db:
        for part in partitions:
            rows.extend(read_partition(reader, db, part, spellings))
    counts = Counter()
    for row in rows:
        states = sorted({spellings[t]["disposition"] for t in row["endpoints"].values()})
        counts["+".join(states)] += 1
    if phase == "full" and len(rows) != prefilter["counts"]["unsupported_only"]:
        raise ValueError("Unsupported-only total differs from all release partitions")
    return {
        "phase": phase, "census_sha256": lookup.CENSUS, "scope_sha256": lookup.SCOPE,
        "release_member_sha256": lookup.MEMBER, "prefilter_sha256": PREFILTER,
        "raw_bacdive_sha256": lookup.RAW, "index_sha256": INDEX,
        "index_receipt_sha256": INDEX_RECEIPT, "partitions": [p["partition"] for p in partitions],
        "occurrences": len(rows), "by_endpoint_disposition": dict(counts),
        "explicit_locators": sum(r["explicit_locator"] for r in rows),
        "distinct_endpoint_spellings": len(spellings), "spellings": spellings, "rows": rows,
        "scientific_review_credit": 0, "additional_bibliographic_coverage_awarded": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "prefilter", "index-dir", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    data = encoded(prepare(args.census, args.scope, args.prefilter, args.index_dir, args.phase))
    save_once(args.output, data)
    if args.output.read_bytes() != data:
        raise ValueError("Saved release-to-source projection differs")
    print(lookup.digest(data), len(data))
