"""Resolve record-level bibliography owners for the 53 designation-only candidates on 2026-12-09.

Inputs are the reviewed GTDB corroboration, residual v2 inventory, and identity fields in the
original GTDB/BacDive files. Output is one private adjudication roster. No edge or DOI union changes.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from corroborate_residual_gtdb_strain_identifiers_20261209 import (
    COLUMNS,
    GTDB,
    INPUTS,
    accession,
    tokens,
)
from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import GSS, save_verified_private
from verify_assembly_citation_correction_20261209 import require
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

GTDB_RECEIPT = "e0e0c930e4eae537fda388f8b928801829b04870da6f3c4efa0411f312a2f9cc"
FIRST = 7719085
PLACEHOLDERS = {"t", "type", "type strain", "strain", "unknown", "unidentified", "uncultured"}


def designation_owners(raw_path, labels):
    """Count competing BacDive records by exact local name and collection deposit."""
    records = defaultdict(list)
    for idx, record in iter_records(raw_path):
        names = set()
        for _, obj in nested_entries(record, "Name and taxonomic classification", f"/{idx}"):
            names.update(tokens(obj.get("strain designation"), ","))
        selected = names & labels
        if selected:
            deposits = set()
            for _, value, _ in raw_accessions(record, idx):
                deposits.update(tokens(value, ","))
            for label in selected:
                records[label].append((idx, deposits))
    return records


def assembly_labels(gtdb, labels, wanted):
    """Count label multiplicity across frozen metadata. Retain taxonomic evidence only for wanted rows."""
    counts, selected = Counter(), {}
    for name, sha in GTDB.items():
        with gzip.open(
            io.BytesIO(checked(gtdb / name, sha)), "rt", encoding="utf-8", newline=""
        ) as stream:
            reader = csv.reader(stream, delimiter="\t")
            header = next(reader)
            positions = [header.index(k) for k in (*COLUMNS, "ncbi_organism_name", "ncbi_taxonomy")]
            for idx, row in enumerate(reader, 1):
                key = (name, idx)
                label_cell = row[positions[2]]
                if key in wanted:
                    require(
                        [row[p] for p in positions[:4]] == [wanted[key][k] for k in COLUMNS],
                        "Original GTDB record and reviewed projection disagree",
                    )
                    organism, lineage = (row[i] for i in positions[4:])
                    selected[key] = {
                        "organism": organism,
                        "terminal_species": [
                            t.removeprefix("s__") for t in lineage.split(";") if t.startswith("s__")
                        ],
                    }
                counts.update(tokens(label_cell, ";") & labels)
    require(selected.keys() == wanted.keys(), "Missing GTDB sample")
    return selected, counts


def scientific_name(gss):
    name = gss["genus_name"] + " " + gss["sp_epithet"]
    if gss["subsp_epithet"]:
        name += " subsp. " + gss["subsp_epithet"]
    return name


def third_synonyms(gss, sample_names):
    found = defaultdict(list)
    data = checked(gss, GSS)
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")):
        name = scientific_name(row)
        statuses = tokens(row["status"], ";")
        if (
            name in sample_names
            and "synonym" in statuses
            and "validly published under the ICNP" in statuses
        ):
            found[name].append(
                {k: row[k] for k in ("record_no", "record_lnk", "status", "nomenclatural_type")}
            )
    return found


def traced_occurrence(row, original, raw_record, tax, gtdb_counts, raw_owners, aliases=None):
    require(
        row["strain_status"] == "designation_only_in_all_three"
        and row["occurrence_id"] == original["occurrence_id"]
        and row["row_sha256"] == original["row_sha256"]
        and not original["held_in_join_policy"],
        "Occurrence identity or original gate changed",
    )
    (candidate,) = original["raw_record_candidates"]
    (match,) = row["token_comparisons"]
    (gtdb,) = row["release_metadata_hits"]
    require(
        gtdb == row["native_metadata_hits"][0]
        and row["assembly_status"]
        in {"same_literal_versioned_accession", "paired_versions_on_same_metadata_row"},
        "Missing unique GTDB assembly binding",
    )
    (label,) = match["three_source_designations"]
    idx = match["raw_index"]
    require(
        idx == raw_record["raw_index"] == candidate["raw_index"]
        and match["bacdive_id"] == raw_record["bacdive_id"] == int(row["reported_bacdive_id"])
        and label in candidate["shared_designation_tokens"]
        and label in tokens(gtdb["ncbi_strain_identifiers"], ";"),
        "Wrong raw owner or designation",
    )
    deposits = set(candidate["shared_deposit_tokens"])
    require(
        accession(gtdb["accession"]) == row["release_assembly"]
        or gtdb["ncbi_genbank_assembly_accession"] == row["release_assembly"],
        "Wrong assembly row",
    )
    native = original["gss_rows"][original["native_lpsn"]]
    released = original["gss_rows"][original["released_lpsn"]]
    require(
        original["gss_route"] == "direct_synonym_to_correct_name"
        and native["record_lnk"] == original["released_lpsn"],
        "Missing direct GSS source route",
    )
    native_types = tokens(native["nomenclatural_type"], ";")
    accepted_types = tokens(released["nomenclatural_type"], ";")
    sample_names = {tax["organism"], *tax["terminal_species"]}
    tax_matches = [
        k
        for k, v in (("native", native), ("released", released))
        if scientific_name(v) in sample_names
    ]
    other_synonyms = []
    if not tax_matches:
        for name in sorted(sample_names):
            for alias in (aliases or {}).get(name, []):
                alias_types = tokens(alias["nomenclatural_type"], ";")
                if (
                    alias["record_lnk"] == original["released_lpsn"]
                    and label in alias_types & accepted_types
                    and deposits & native_types & alias_types & accepted_types
                ):
                    other_synonyms.append({"name": name, **alias})
    name_owners = raw_owners[label]
    require(any(i == idx for i, _ in name_owners), "Raw owner does not carry designation")
    joint_owners = sorted(i for i, ds in name_owners if ds & deposits)
    owner_types = sorted(deposits & native_types)
    requires = []
    if label.casefold() in PLACEHOLDERS:
        requires.append("generic_designation")
    if not deposits:
        requires.append("no_independent_collection_deposit_in_native_and_raw_record")
    elif joint_owners != [idx]:
        requires.append("competing_bacdive_record_with_same_designation_and_deposit")
    if not tax_matches and len(other_synonyms) != 1:
        requires.append("assembly_taxon_name_requires_additional_authority")
    if label not in native_types or not owner_types:
        requires.append("native_gss_type_does_not_bind_both_designation_and_shared_deposit")
    mentions = raw_record["typed_mentions"]
    roles = Counter(m["role"] for m in mentions)
    require(
        sum(roles[k] for k in ("reference_doi", "bibliography_doi")) > 0,
        "Original reference or bibliography needed",
    )
    return {
        "ordinal": row["ordinal"],
        "occurrence_id": row["occurrence_id"],
        "row_sha256": row["row_sha256"],
        "native_row": row["native_row"],
        "native_lpsn": row["native_lpsn"],
        "released_lpsn": row["released_lpsn"],
        "raw_index": idx,
        "bacdive_id": raw_record["bacdive_id"],
        "raw_designation_field_matches": candidate["designation_field_matches"],
        "raw_deposit_field_matches": candidate["deposit_field_matches"],
        "shared_collection_deposits": sorted(deposits),
        "literal_designation": label,
        "matching_raw_designation_records": len(name_owners),
        "matching_raw_designation_and_deposit_indices": joint_owners,
        "matching_gtdb_designation_rows": gtdb_counts[label],
        "assembly": row["release_assembly"],
        "gtdb_metadata_source": [gtdb["source"], gtdb["data_ordinal"]],
        "gtdb_identity_fields": gtdb,
        "gtdb_taxon_fields": tax,
        "gss_taxon_name_matches": tax_matches,
        "other_gss_synonyms_with_same_target_and_type": other_synonyms,
        "native_type_has_designation": label in native_types,
        "native_type_matching_deposits": owner_types,
        "released_type_has_designation": label in accepted_types,
        "released_type_matching_deposits": sorted(deposits & accepted_types),
        "source_mention_counts": dict(roles),
        "source_mentions": [
            {
                key: m[key]
                for key in (
                    "literal",
                    "normalized_doi",
                    "role",
                    "resource_type",
                    "pointer",
                    "span",
                    "reference_id",
                    "reference_pointer",
                )
            }
            for m in mentions
        ],
        "decision": "hold" if requires else "accept_record_bibliography_owner",
        "hold_reasons": requires,
    }


def run(args):
    gtdb = json.loads(checked(args.gtdb_receipt, GTDB_RECEIPT))
    sources = json.loads(checked(args.inventory, INPUTS["full"]))
    rows = [r for r in gtdb["occurrences"] if r["strain_status"] == "designation_only_in_all_three"]
    require(
        len(rows) == 53 and len({r["ordinal"] for r in rows}) == 53 and rows[0]["ordinal"] == FIRST,
        "Unexpected designation cohort",
    )
    if args.phase == "canary":
        rows = rows[:1]
    if args.phase == "synonym-canary":
        rows = [r for r in rows if r["ordinal"] == 8127022]
        require(len(rows) == 1, "Missing third-name canary")
    labels = {s for r in rows for s in r["token_comparisons"][0]["three_source_designations"]}
    selected = {
        (h["source"], h["data_ordinal"]): h for r in rows for h in r["release_metadata_hits"]
    }
    raw = designation_owners(args.raw, labels)
    names, counts = assembly_labels(args.gtdb, labels, selected)
    aliases = third_synonyms(
        args.gss, {s for n in names.values() for s in (n["organism"], *n["terminal_species"])}
    )
    source_rows = {r["ordinal"]: r for r in sources["occurrences"]}
    raw_records = {r["raw_index"]: r for r in sources["raw_records"]}
    results = []
    for r in rows:
        (h,) = r["release_metadata_hits"]
        (idx,) = r["raw_indices_checked"]
        results.append(
            traced_occurrence(
                r,
                source_rows[r["ordinal"]],
                raw_records[idx],
                names[h["source"], h["data_ordinal"]],
                counts,
                raw,
                aliases,
            )
        )
    return {
        "format": "edgemech-residual-designation-citation-owners/v2",
        "phase": args.phase,
        "gtdb_receipt_sha256": GTDB_RECEIPT,
        "inventory_sha256": INPUTS["full"],
        "raw_bacdive_sha256": gtdb["raw_bacdive_sha256"],
        "raw_gtdb_sha256": GTDB,
        "gss_sha256": GSS,
        "records": results,
        "decision_counts": dict(Counter(r["decision"] for r in results)),
        "cumulative_union_updated": False,
        "calibration_credit": 0,
        "scientific_credit": 0,
        "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("gtdb-receipt", "inventory", "raw", "gtdb", "gss", "out"):
        parser.add_argument("--" + opt, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "synonym-canary", "full"), required=True)
    options = parser.parse_args()
    payload = encoded(run(options))
    save_verified_private(options.out, payload)
    print(digest(payload))
