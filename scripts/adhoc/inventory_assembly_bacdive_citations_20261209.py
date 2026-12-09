"""Inventory recorded BacDive DOI leads for MicrobeDecoder assembly crosswalks.

EdgeMech 2026-12-09. Read the pinned September release, source CSV, raw BacDive
JSON and reviewed catalog. Emit private compressed JSON with separate occurrence
and source-record tables. This measures citation availability, not paper support.
"""

import argparse
import gzip
import json
import re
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
from plan_microbedecoder_assembly_locators_20261209 import (
    FR12_ORDINAL,
    K24_ORDINAL,
    NRRL_ORDINAL,
    add_plan_selection,
    plan,
)
from prepare_bacdive_citation_20261208 import digest, save_once
from summarize_bacdive_locator_join_20261209 import CATALOG, CATALOG_READBACK, MEMBER, RAW, RELEASE
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

TYPED_SOURCE_ROLES = {"reference_doi", "bibliography_doi"}
STRAININFO_DATASET = re.compile(r"10\.60712/si-id[0-9]+\.[0-9]+")
NRRL_ROW_SHA = "9a0838d06c78f0ea383211c8fae35bd46eb506a7b366020bebfd3a3d25c43a8d"
NRRL_DEPOSITS = {
    13191: {"DSM 40103", "JCM 4014", "NBRC 13344", "NRRL B-2194"},
    13192: {"DSM 43889", "JCM 6095", "NBRC 14455", "NRRL B-16252"},
}
K24_DEPOSITS = {"LMG 32785", "NCCB 100924"}
K24_ROW_SHA = "e116d2bb2cd769b5cc9ec886d3e98a0dfb35783264175274bffb8d78501101cc"


def tokens(value, delimiter):
    """Compare unchanged identifier tokens; do not infer a match from spelling or a missing value."""
    if not isinstance(value, str):
        return set()
    return {token.strip() for token in value.split(delimiter) if token.strip() not in {"", "NA"}}


def record_witness(db, index, raw, exceptions):
    """Keep every typed observation on its original record. Other lexical candidates stay separate."""
    mentions = typed_mentions(db, raw, index)
    for mention in mentions:
        if mention["role"] == "record_doi":
            mention["resource_type"] = "bacdive_record_version"
        elif STRAININFO_DATASET.fullmatch(mention["normalized_doi"]):
            mention["resource_type"] = "straininfo_strain_dataset"
        else:
            mention["resource_type"] = "unclassified_by_inventory"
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


def verify_frozen_strain_identity(raw, index, assembly):
    """Reopen the two distinct deposits and designations in the original download."""
    expected = {408: ("DSM 11985", "FR-12"), 411: ("DSM 12489", "FR-11")}
    deposit, designation = expected[raw["General"]["BacDive-ID"]]
    identity = strain_context(raw, index, assembly, f"{deposit};{designation}")
    if identity["shared_deposit_tokens"] != [deposit] or identity["shared_designation_tokens"] != [
        designation
    ]:
        raise ValueError("Frozen strain identifiers differ for the FR-12 review")
    return identity


def fr12_correction(seen, native_strain, witnesses):
    """Bind the one corrected source row and keep the independent paper separate from its DOI fields."""
    if (seen.get(408), seen.get(411)) != ([488], [497]) or set(witnesses) != {408, 411}:
        raise ValueError("Expected two separately identified frozen strain records")
    if not {"FR-12", "DSM 11985"} <= tokens(native_strain, ";"):
        raise ValueError("FR-12 native source identifiers changed")
    return {
        "reported_join": "contradicted",
        "corrected_bacdive_id": 408,
        "reported_record_identity": witnesses[411],
        "corrected_record_identity": witnesses[408],
        "independent_article_doi": "10.1099/ijsem.0.006067",
        "independent_article_pmid": "37787393",
        "independent_article_extent": "indexed abstract",
    }


def verify_nrrl_source(ordinal, row_sha, native_row, lpsn, assembly, reported_id, strain):
    """Keep the correction confined to the reviewed source and original occurrence."""
    if (ordinal, row_sha, native_row, lpsn, assembly, reported_id) != (
        NRRL_ORDINAL,
        NRRL_ROW_SHA,
        339,
        "17238",
        "GCF_000718005.1",
        13192,
    ):
        raise ValueError("The reviewed NRRL source occurrence differs")
    deposits = tokens(strain, ";")
    if not NRRL_DEPOSITS[13191] <= deposits or deposits & NRRL_DEPOSITS[13192]:
        raise ValueError("The named NRRL source deposits differ")


def nrrl_identity(raw, index):
    """Reopen the distinct deposits on the two frozen raw records of the synonymized species."""
    identifier = raw["General"]["BacDive-ID"]
    # Search for both identifier groups to catch a record claiming the conflicting deposits.
    both = NRRL_DEPOSITS[13191] | NRRL_DEPOSITS[13192]
    witness = strain_context(raw, index, "GCF_000718005.1", ";".join(sorted(both)))
    if set(witness["shared_deposit_tokens"]) != NRRL_DEPOSITS[identifier]:
        raise ValueError("The raw NRRL, DSM, JCM or NBRC deposit identity differs")
    return witness


def nrrl_correction(seen, witnesses):
    if (seen.get(13191), seen.get(13192)) != ([12948], [12956]) or set(witnesses) != {13191, 13192}:
        raise ValueError("Expected separate, unique raw records for the two reviewed NRRL strains")
    return {
        "reported_join": "contradicted",
        "corrected_bacdive_id": 13191,
        "reported_record_identity": witnesses[13192],
        "corrected_record_identity": witnesses[13191],
        "independent_article_doi": "10.1099/ijsem.0.005075",
        "independent_article_extent": "p. 10, distinct type-strain deposits of heterotypic synonyms",
        "assembly_report_url": "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCF_000718005.1/dataset_report",
        "reviewed_assembly_report_sha256": "1ed6e13f0b99750bc302950f182922c20b3c0375071b94e4182d415ed680a4b0",
        "assembly_strain": "NRRL B-2194",
        "biosample": "SAMN02645219",
    }


def inventory(args):
    grouped = defaultdict(list)
    native_strains = {}

    def collect(ordinal, source_bytes, native_row, lpsn, assembly, bacdive_id, strain):
        row_sha = digest(source_bytes)
        if ordinal == NRRL_ORDINAL:
            verify_nrrl_source(ordinal, row_sha, native_row, lpsn, assembly, bacdive_id, strain)
        if ordinal == K24_ORDINAL and (
            (row_sha, native_row, lpsn, assembly, bacdive_id)
            != (K24_ROW_SHA, 16674, "37844", "GCF_022602435.1", 167350)
            or tokens(strain, ";") != K24_DEPOSITS | {"K24"}
        ):
            raise ValueError("The reviewed K24 original row, assembly or deposits differ")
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
    fr12 = next((r for r in grouped.get(411, []) if r["ordinal"] == FR12_ORDINAL), None)
    checked_ids = set(grouped)
    nrrl = next((r for r in grouped.get(13192, []) if r["ordinal"] == NRRL_ORDINAL), None)
    if getattr(args, "phase", None) == "full" and nrrl is None:
        raise ValueError("Full cohort lacks the reviewed NRRL source occurrence")
    k24 = next((r for r in grouped.get(167350, []) if r["ordinal"] == K24_ORDINAL), None)
    if getattr(args, "phase", None) == "full" and k24 is None:
        raise ValueError("Full cohort lacks the reviewed K24 source occurrence")
    if nrrl is not None:
        checked_ids.add(13191)
    if fr12 is not None:
        if (fr12["lpsn"], fr12["native_row"], fr12["assembly"]) != (
            "8392",
            1084,
            "GCF_027923525.1",
        ):
            raise ValueError("FR-12 occurrence no longer matches its documented source")
        checked_ids.add(408)
    identity_witnesses = {}
    nrrl_witnesses = {}
    k24_reported_identity = None
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        db.execute("PRAGMA query_only=ON")
        indexed = defaultdict(list)
        for index, bacdive_id in db.execute(
            "SELECT record_index,bacdive_id FROM records ORDER BY record_index"
        ):
            if bacdive_id in checked_ids:
                indexed[bacdive_id].append(index)
        for index, raw in iter_records(args.raw_bacdive):
            bacdive_id = raw["General"]["BacDive-ID"]
            if k24 is not None and any(
                tokens(value, ",") & K24_DEPOSITS for _, value, _ in raw_accessions(raw, index)
            ):
                raise ValueError(
                    "A frozen collection field matches a K24 deposit; review its identity"
                )
            if bacdive_id not in checked_ids:
                continue
            seen[bacdive_id].append(index)
            source_records[index] = record_witness(db, index, raw, exceptions[index, bacdive_id])
            if nrrl is not None and bacdive_id in NRRL_DEPOSITS:
                nrrl_witnesses[bacdive_id] = nrrl_identity(raw, index)
            if k24 is not None and bacdive_id == 167350:
                k24_reported_identity = strain_context(
                    raw, index, k24["assembly"], "CECT 8502; LMG 27956; 2.1A; S256; K24"
                )
            if fr12 is not None and bacdive_id in {408, 411}:
                identity_witnesses[bacdive_id] = verify_frozen_strain_identity(
                    raw, index, fr12["assembly"]
                )
            if indexed[bacdive_id] == [index]:
                for row in grouped.get(bacdive_id, []):
                    row["strain_context"] = strain_context(
                        raw, index, row["assembly"], native_strains[row["native_row"]]
                    )
        if dict(seen) != {key: value for key, value in indexed.items() if value}:
            raise ValueError(
                "Raw IDs or record multiplicities disagree with the pinned DOI catalog"
            )

    rows, counts = [], Counter(occurrences_with_typed_doi_on_citation_record=0)
    distinct_keys = set()
    used_citation_records = set()
    for bacdive_id, matches in grouped.items():
        indices = seen.get(bacdive_id, [])
        resolution = {0: "absent", 1: "unique"}.get(len(indices), "ambiguous")
        typed_keys = set()
        if resolution == "unique":
            typed_keys = {
                m["normalized_doi"]
                for m in source_records[indices[0]]["typed_mentions"]
                if m["role"] in TYPED_SOURCE_ROLES
            }
            distinct_keys.update(typed_keys)
        for row in matches:
            row.update(
                bacdive_id=bacdive_id, raw_record_indices=indices, raw_record_resolution=resolution
            )
            citation_indices = indices if resolution == "unique" else []
            row["citation_record_basis"] = (
                "unassessed_native_id" if citation_indices else "unresolved_native_id"
            )
            if row is fr12:
                row["citation_record_basis"] = "reviewed_strain_correction"
                citation_indices = seen[408]
                row["strain_link_review"] = fr12_correction(
                    seen, native_strains[1084], identity_witnesses
                )
                counts["reviewed_strain_corrections"] += 1
            elif row is nrrl:
                row["strain_link_review"] = nrrl_correction(seen, nrrl_witnesses)
                citation_indices = seen[13191]
                row["citation_record_basis"] = "reviewed_strain_correction"
                counts["reviewed_strain_corrections"] += 1
            elif row is k24:
                if (
                    indices != [90351]
                    or k24_reported_identity is None
                    or k24_reported_identity["shared_deposit_tokens"] != ["CECT 8502", "LMG 27956"]
                    or "2.1A" not in k24_reported_identity["shared_designation_tokens"]
                    or "K24" in k24_reported_identity["shared_designation_tokens"]
                ):
                    raise ValueError(
                        "Reported K24 bibliography does not resolve to the reviewed other strain"
                    )
                row["citation_record_basis"] = (
                    "withheld_contradicted_strain_no_verified_replacement"
                )
                citation_indices = []
                row["strain_link_review"] = {
                    "reported_join": "contradicted",
                    "corrected_bacdive_id": None,
                    "reported_record_identity": k24_reported_identity,
                    "replacement_check": "no exact LMG 32785 or NCCB 100924 culture-collection token in frozen raw",
                    "independent_article_doi": "10.1099/ijsem.0.005777",
                    "independent_article_extent": "pp. 15–16, type strains and versioned GenBank assemblies",
                    "independent_article_source": "external taxonomic literature, separately located via LPSN",
                    "independent_article_pdf_sha256": "39f63f04a6e410cda740c81e6f99240f1211c0fa05712e3007d200aa0f3da68d",
                    "reviewed_assembly_report_sha256": "87dcd85607bb13e27dc7cc520fc6c888bef618b34689a1510a443803ca468615",
                }
                counts["reviewed_strain_holds_without_replacement"] += 1
            row["citation_record_indices"] = citation_indices
            if any(
                m["role"] in TYPED_SOURCE_ROLES
                for i in citation_indices
                for m in source_records[i]["typed_mentions"]
            ):
                counts["occurrences_with_typed_doi_on_citation_record"] += 1
            used_citation_records.update(citation_indices)
            rows.append(row)
            counts[resolution + "_raw_record_occurrences"] += 1
            if typed_keys:
                counts["occurrences_with_typed_doi_on_reported_record"] += 1
                context = row["strain_context"]
                if context["shared_deposit_tokens"]:
                    counts["with_typed_doi_and_literal_shared_deposit"] += 1
                if context["raw_sequence_block_assembly_pointers"]:
                    counts["with_typed_doi_and_literal_raw_assembly"] += 1
                if (
                    context["shared_deposit_tokens"]
                    and context["raw_sequence_block_assembly_pointers"]
                ):
                    counts["with_typed_doi_and_both_literal_checks"] += 1
    if len(rows) != cohort["eligible_dispositions"]["single_decimal_bacdive_id"]:
        raise ValueError("Candidate occurrences were lost")
    reported_records = [rec for rec in source_records.values() if rec["bacdive_id"] in grouped]
    roles = Counter(m["role"] for rec in reported_records for m in rec["typed_mentions"])
    citation_keys = {
        m["normalized_doi"]
        for i in used_citation_records
        for m in source_records[i]["typed_mentions"]
        if m["role"] in TYPED_SOURCE_ROLES
    }
    return {
        "format": "edgemech-microbedecoder-assembly-record-dois/v4",
        "cohort": cohort,
        "raw_sha256": RAW,
        "catalog_sha256": CATALOG,
        "catalog_verifier_sha256": CATALOG_READBACK,
        "counts": dict(counts),
        "record_totals": {
            "referenced_raw_records": len(reported_records),
            "typed_mentions_by_role": dict(roles),
            "untyped_text_candidates": sum(
                len(r["untyped_text_candidates"]) for r in reported_records
            ),
            "malformed_fields": sum(len(r["malformed_fields"]) for r in reported_records),
            "native_ids_used_by_multiple_occurrences": sum(len(v) > 1 for v in grouped.values()),
        },
        "reported_record_reference_keys": len(distinct_keys),
        "reported_record_straininfo_dataset_keys": sum(
            bool(STRAININFO_DATASET.fullmatch(k)) for k in distinct_keys
        ),
        "citation_record_reference_keys": len(citation_keys),
        "citation_record_straininfo_dataset_keys": sum(
            bool(STRAININFO_DATASET.fullmatch(k)) for k in citation_keys
        ),
        "citation_records_used": len(used_citation_records),
        "release_occurrences": sorted(rows, key=lambda row: row["ordinal"]),
        "bacdive_source_records": [source_records[index] for index in sorted(source_records)],
        "citation_scope": "Use citation_record_indices for record-context references. raw_record_indices "
        "preserves the native ID even when contradicted. Resource type and support require separate checks.",
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


def argument_parser():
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
    add_plan_selection(parser)
    return parser


if __name__ == "__main__":
    args = argument_parser().parse_args()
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
