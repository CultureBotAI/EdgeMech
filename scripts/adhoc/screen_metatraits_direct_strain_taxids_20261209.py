"""Screen direct NCBITaxon endpoints against raw strain-rank identifiers, 2026-12-09.

Inputs are the two admitted September MetaTraits producer edge tables, #473's
build receipt, and #390's raw-taxonomy projection. Output is a bounded
identifier inventory for follow-up. It grants no original-release or DOI credit.
"""

import argparse
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from check_metatraits_embedded_atcc_20261209 import checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

BUILD = "4e94d6225b688833acd908df301bbd97dbc999f4abe6a6ade307d0534308c789"
RAW_TAXONOMY = "48fcdbbd3b60aeec1a63a6589772ccaddbbd709c79c72d8426b9db695a461a56"
TAXONOMY = {
    b"biolink:subclass_of",
    b"biolink:superclass_of",
    b"biolink:in_taxon",
    b"biolink:taxon_of",
}
MAPPING = {
    b"biolink:exact_match",
    b"biolink:close_match",
    b"biolink:broad_match",
    b"biolink:narrow_match",
    b"biolink:related_match",
    b"biolink:same_as",
}
TYPED = {"reference_doi", "bibliography_doi"}
IDENTITY_PREDICATES = TAXONOMY | MAPPING
RAW_COUNT = 99392


def direct_id(endpoint):
    prefix = b"NCBITaxon:"
    number = endpoint.removeprefix(prefix)
    if endpoint.startswith(prefix) and number.isdigit() and not number.startswith(b"0"):
        return int(number)
    return None


def count_targets(path, expected, taxid):
    """Read only headers, three structural columns and native row counts."""
    digest = hashlib.sha256()
    all_ids, taxonomy_ids = Counter(), Counter()
    tax_rows, wanted_rows = 0, 0
    predicates = set()
    with path.open("rb") as stream:
        header = next(stream)
        if header.split(b"\t")[:3] != [b"subject", b"predicate", b"object"]:
            raise ValueError("Unexpected producer columns")
        digest.update(header)
        for line in stream:
            digest.update(line)
            subject, predicate, obj, _ = line.split(b"\t", 3)
            predicates.add(predicate)
            taxonomic = predicate in IDENTITY_PREDICATES
            tax_rows += taxonomic
            ids = {i for end in (subject, obj) if (i := direct_id(end)) is not None}
            if taxid is not None:
                ids.intersection_update((taxid,))
            all_ids.update(ids)
            if taxonomic and ids:
                wanted_rows += 1
                taxonomy_ids.update(ids)
    if digest.hexdigest() != expected:
        raise ValueError("Producer edge-member digest differs")
    return (
        all_ids,
        taxonomy_ids,
        {
            "taxonomic_or_mapping_source_rows_all": tax_rows,
            "taxonomic_or_mapping_rows_with_selected_direct_endpoint": wanted_rows,
            "taxonomy_or_mapping_predicates_observed": sorted(
                p.decode() for p in predicates & IDENTITY_PREDICATES
            ),
            "other_biolink_predicates_observed": sorted(
                p.decode()
                for p in predicates
                if p.startswith(b"biolink:") and p not in IDENTITY_PREDICATES
            ),
        },
    )


def owners(rows, endpoints):
    """Retain every distinct overlapping raw record before testing its source level."""
    results = defaultdict(list)
    indices = set()
    for line in rows:
        row = json.loads(line)
        index = row["record_index"]
        if type(index) is not int or index in indices or not 0 <= index < RAW_COUNT:
            raise ValueError("Unexpected raw projection index")
        indices.add(index)
        grouped = defaultdict(list)
        for numeric in row["numeric"]:
            value = numeric["id"]
            if (
                type(value) not in (str, int)
                or not str(value).isascii()
                or not str(value).isdigit()
                or str(value).startswith("0")
            ):
                continue
            taxid = int(value)
            if taxid in endpoints:
                grouped[taxid].append(
                    {k: numeric[k] for k in ("owner", "id_pointer", "id", "level")}
                )
        for taxid, entries in grouped.items():
            keys = {x["doi"] for x in row["record_doi_inventory"] if x["role"] in TYPED}
            results[taxid].append(
                {
                    "bacdive_id": row["bacdive_id"],
                    "record_index": row["record_index"],
                    "numeric_fields": entries,
                    "typed_key_count": len(keys),
                }
            )
    return indices, results


def excluded_records(raw_source, represented):
    """Check the five omitted records against the source; never assume their IDs absent."""
    missing = set(range(RAW_COUNT)) - represented
    if len(missing) != 5:
        raise ValueError("Unexpected number of source records outside the projection")
    excluded = []
    read = 0
    for index, raw in iter_records(raw_source):
        read += 1
        if index in missing:
            source = raw["General"]
            values = source.get("NCBI tax id")
            entries = values if isinstance(values, list) else [values] if values else []
            if any(
                not isinstance(entry, dict) or entry.get("NCBI tax id") is not None
                for entry in entries
            ):
                raise ValueError(f"Unprojected record {index} contains a taxonomic identifier")
            excluded.append({"record_index": index, "bacdive_id": source["BacDive-ID"]})
    if len(excluded) != 5 or read != RAW_COUNT:
        raise ValueError("Incomplete original raw stream")
    return excluded


def qualifies(records):
    return (
        len(records) == 1
        and {e["level"] for e in records[0]["numeric_fields"]} == {"strain"}
        and records[0]["typed_key_count"] > 0
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg-data", required=True, type=Path)
    parser.add_argument("--taxonomy-projection", required=True, type=Path)
    parser.add_argument("--build-receipt", required=True, type=Path)
    parser.add_argument(
        "--taxid", type=int, help="Select one direct identifier; omit for the two source members"
    )
    args = parser.parse_args()
    if args.taxid is not None and args.taxid < 1:
        parser.error("Expected a positive taxonomic ID")
    build = json.loads(checked(args.build_receipt.read_bytes(), BUILD))
    counts = {}
    endpoints = set() if args.taxid is None else {args.taxid}
    for name in ("metatraits", "metatraits_gtdb"):
        expected = build["producers"][name]["members"]["edges.tsv"]["sha256"]
        table = args.kg_data / "transformed" / name / "edges.tsv"
        counts[name] = count_targets(table, expected, args.taxid)
        endpoints.update(counts[name][0])
    data = checked(args.taxonomy_projection.read_bytes(), RAW_TAXONOMY)
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as rows:
        indices, records = owners(rows, endpoints)
    excluded = excluded_records(args.kg_data / "raw" / "bacdive_strains.json", indices)
    source = {}
    for name, (all_ids, taxonomy_ids, stats) in counts.items():
        candidates = [i for i in sorted(taxonomy_ids) if qualifies(records[i])]
        source[name] = {
            **stats,
            "direct_ids": len(all_ids),
            "direct_ids_on_taxonomic_or_mapping_rows": len(taxonomy_ids),
            "direct_ids_with_one_strain_owner_and_typed_key_any_predicate": sum(
                qualifies(records[i]) for i in all_ids
            ),
            "taxonomy_or_mapping_ids_with_any_raw_strain_rank": sum(
                any(n["level"] == "strain" for r in records[i] for n in r["numeric_fields"])
                for i in taxonomy_ids
            ),
            "taxonomic_or_mapping_ids_with_one_strain_owner_and_typed_key": len(candidates),
        }
        if args.taxid is not None:
            source[name]["selected_incident_source_rows"] = all_ids[args.taxid]
    result = {
        "phase": "one_taxid" if args.taxid is not None else "both_producers",
        "selected_taxid": args.taxid,
        "raw_records": RAW_COUNT,
        "raw_sha256": RAW_SHA,
        "projected_records": len(indices),
        "other_raw_records_verified_without_numeric_fields": excluded,
        "raw_projection_sha256": RAW_TAXONOMY,
        "build_receipt_sha256": BUILD,
        "sources": source,
        "new_occurrence_assignments": 0,
        "scientific_credit": 0,
    }
    if args.taxid is not None:
        result["selected_raw_records"] = records[args.taxid]
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
