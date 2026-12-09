"""Inventory recorded BacDive DOI leads for MicrobeDecoder assembly crosswalks.

EdgeMech 2026-12-09. Read the pinned September release, source CSV, raw BacDive
JSON and reviewed catalog. Emit private compressed JSON with separate occurrence
and source-record tables. This measures citation availability, not paper support.
"""

import argparse
import gzip
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from check_microbedecoder_assembly_bacdive_20261209 import (
    exact_assembly_pointers,
    raw_pointer,
    typed_mentions,
)
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import checked
from plan_microbedecoder_assembly_locators_20261209 import plan
from prepare_bacdive_citation_20261208 import digest, save_once
from summarize_bacdive_locator_join_20261209 import CATALOG, CATALOG_READBACK, MEMBER, RAW, RELEASE
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions


def tokens(value, delimiter):
    """Compare unchanged identifier tokens; do not infer a match from spelling or a missing value."""
    if not isinstance(value, str):
        return set()
    return {token.strip() for token in value.split(delimiter) if token.strip() not in {"", "NA"}}


def record_witness(db, index, raw, exceptions):
    """Keep every typed observation on its original record. Other lexical candidates stay separate."""
    mentions = typed_mentions(db, raw, index)
    for item in exceptions:
        if raw_pointer(raw, index, item["pointer"]) != item["raw_value"]:
            raise ValueError("Malformed DOI field does not match the raw record")
    untyped = []
    for ptr, literal, start, end in db.execute(
        "SELECT pointer,raw_token,start_char,end_char FROM doi_occurrences "
        "WHERE record_index=? AND role='text_candidate' ORDER BY pointer,start_char",
        (index,),
    ):
        if raw_pointer(raw, index, ptr)[start:end] != literal:
            raise ValueError("Untyped text span differs from the source")
        untyped.append({"pointer": ptr, "literal": literal, "span": [start, end]})
    return {
        "raw_index": index,
        "bacdive_id": raw["General"]["BacDive-ID"],
        "typed_mentions": mentions,
        "untyped_text_candidates": untyped,
        "malformed_fields": exceptions,
    }


def strain_context(raw, index, assembly, native_strain):
    """Report literal identifier overlap and its location without promoting it to a strain judgment."""
    source = tokens(native_strain, ";")
    deposit_fields = {
        ptr: sorted(shared)
        for ptr, value, _ in raw_accessions(raw, index)
        if (shared := source & tokens(value, ","))
    }
    designation_fields = {
        ptr + "/strain designation": sorted(shared)
        for ptr, obj in nested_entries(raw, "Name and taxonomic classification", f"/{index}")
        if (shared := source & tokens(obj.get("strain designation"), ","))
    }
    return {
        "shared_deposit_tokens": sorted({t for values in deposit_fields.values() for t in values}),
        "shared_designation_tokens": sorted({t for v in designation_fields.values() for t in v}),
        "deposit_field_matches": deposit_fields,
        "designation_field_matches": designation_fields,
        "raw_sequence_block_assembly_pointers": sorted(
            exact_assembly_pointers(
                raw.get("Sequence information"), f"/{index}/Sequence information", assembly
            )
        ),
    }


def inventory(args):
    grouped = defaultdict(list)
    native_strains = {}

    def collect(ordinal, source_bytes, native_row, lpsn, assembly, bacdive_id, strain):
        row_sha = digest(source_bytes)
        grouped[bacdive_id].append(
            {
                "ordinal": ordinal,
                "row_sha256": row_sha,
                "native_row": native_row,
                "lpsn": lpsn,
                "assembly": assembly,
                "occurrence_id": occurrence_id(
                    manifest_sha256=RELEASE,
                    member="merged-kg_edges.tsv",
                    member_sha256=MEMBER,
                    row_number=ordinal,
                    row_sha256=row_sha,
                ),
            }
        )
        native_strains[native_row] = strain

    cohort = plan(args, on_candidate=collect)
    if cohort["counts"].get("single_id_with_prior_graph_or_locator_signal", 0):
        raise ValueError(
            "Existing graph/strain routes overlap; reconcile them before counting additions"
        )
    verifier = json.loads(checked(args.verifier_receipt, CATALOG_READBACK))
    if (
        verifier["phase"],
        verifier["verification"],
        verifier["raw_sha256"],
        verifier["catalog_sha256"],
    ) != ("full", "passed", RAW, CATALOG):
        raise ValueError("Unexpected DOI catalog verifier receipt")
    exceptions = defaultdict(list)
    for record in verifier["malformed_doi_fields"]:
        exceptions[(record["record_index"], record["bacdive_id"])].append(record)
    source_records, seen = {}, defaultdict(list)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        db.execute("PRAGMA query_only=ON")
        indexed = defaultdict(list)
        for index, bacdive_id in db.execute(
            "SELECT record_index,bacdive_id FROM records ORDER BY record_index"
        ):
            if bacdive_id in grouped:
                indexed[bacdive_id].append(index)
        for index, raw in iter_records(args.raw_bacdive):
            bacdive_id = raw["General"]["BacDive-ID"]
            if bacdive_id not in grouped:
                continue
            seen[bacdive_id].append(index)
            source_records[index] = record_witness(db, index, raw, exceptions[index, bacdive_id])
            if indexed[bacdive_id] == [index]:
                for row in grouped[bacdive_id]:
                    row["strain_context"] = strain_context(
                        raw, index, row["assembly"], native_strains[row["native_row"]]
                    )
        if dict(seen) != {key: value for key, value in indexed.items() if value}:
            raise ValueError(
                "Raw IDs or record multiplicities disagree with the pinned DOI catalog"
            )

    rows, counts = [], Counter()
    distinct_keys = set()
    for bacdive_id, matches in grouped.items():
        indices = seen.get(bacdive_id, [])
        resolution = {0: "absent", 1: "unique"}.get(len(indices), "ambiguous")
        paper_keys = set()
        if resolution == "unique":
            paper_keys = {
                m["normalized_doi"]
                for m in source_records[indices[0]]["typed_mentions"]
                if m["role"] in {"reference_doi", "bibliography_doi"}
            }
            distinct_keys.update(paper_keys)
        for row in matches:
            row.update(
                bacdive_id=bacdive_id, raw_record_indices=indices, raw_record_resolution=resolution
            )
            rows.append(row)
            counts[resolution + "_raw_record_occurrences"] += 1
            if paper_keys:
                counts["occurrences_with_typed_record_paper_doi"] += 1
                context = row["strain_context"]
                if context["shared_deposit_tokens"]:
                    counts["with_paper_and_literal_shared_deposit"] += 1
                if context["raw_sequence_block_assembly_pointers"]:
                    counts["with_paper_and_literal_raw_assembly"] += 1
                if (
                    context["shared_deposit_tokens"]
                    and context["raw_sequence_block_assembly_pointers"]
                ):
                    counts["with_paper_and_both_literal_checks"] += 1
    if len(rows) != cohort["eligible_dispositions"]["single_decimal_bacdive_id"]:
        raise ValueError("Candidate occurrences were lost")
    roles = Counter(m["role"] for rec in source_records.values() for m in rec["typed_mentions"])
    return {
        "format": "edgemech-microbedecoder-assembly-record-dois/v1",
        "cohort": cohort,
        "raw_sha256": RAW,
        "catalog_sha256": CATALOG,
        "catalog_verifier_sha256": CATALOG_READBACK,
        "counts": dict(counts),
        "record_totals": {
            "referenced_raw_records": len(source_records),
            "typed_mentions_by_role": dict(roles),
            "untyped_text_candidates": sum(
                len(r["untyped_text_candidates"]) for r in source_records.values()
            ),
            "malformed_fields": sum(len(r["malformed_fields"]) for r in source_records.values()),
            "native_ids_used_by_multiple_occurrences": sum(len(v) > 1 for v in grouped.values()),
        },
        "distinct_typed_paper_keys_among_unique_records": len(distinct_keys),
        "release_occurrences": sorted(rows, key=lambda row: row["ordinal"]),
        "bacdive_source_records": [source_records[index] for index in sorted(source_records)],
        "citation_scope": "Bibliography of a raw BacDive record named by an exact native source row. "
        "Literal deposit or assembly signals are separately recorded; paper support is unassessed.",
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in (
        "scope",
        "edges",
        "microbedecoder",
        "join-policy",
        "raw-bacdive",
        "catalog",
        "verifier-receipt",
        "out",
    ):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    result = inventory(args)
    payload = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    compressed = gzip.compress(payload, mtime=0)
    save_once(args.out, compressed)
    if (
        args.out.is_symlink()
        or args.out.stat().st_mode & 0o077
        or gzip.decompress(args.out.read_bytes()) != payload
    ):
        raise ValueError("Private persisted inventory differs")
    print(digest(compressed), result["counts"])
