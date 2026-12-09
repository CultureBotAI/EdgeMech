"""Reopen the new DLS-10 pilot against an independently traced original chain, 2026-12-09.

Inputs: one private result directory and the independently signed DLS-10 chain.
Output: pass only after the two names, deposits, raw and computed citations and
their scope agree. Supports finding the same single pilot in the full result.
"""
import argparse
import hashlib
import json
from pathlib import Path

PILOT_SHA = "fa2b4dc95cdca7a9f015cfb658333d61511c0dd78aca55669e3bdc6f7f42d67d"


def check(result, prior):
    signed = prior.read_bytes()
    if hashlib.sha256(signed).hexdigest() != PILOT_SHA:
        raise ValueError("Wrong independent DLS-10 source trace")
    old = json.loads(signed)
    body = (result / "occurrences.jsonl").read_bytes()
    summary = json.loads((result / "summary.json").read_bytes())
    if hashlib.sha256(body).hexdigest() != summary["output_occurrences_sha256"]:
        raise ValueError("Saved rows differ from their receipt")
    row, = [r for line in body.splitlines() if (r := json.loads(line))["row_number"] == old["ordinal"]]
    candidate, = row["compilation_row_candidates"]
    raw, = row["raw_identity"]
    literal, = row["literal_compiler_source_paths"]
    bibliography, = row["separate_same_record_bibliography_for_computed_doi"]
    target, = row["raw_cross_references_by_compiler_owner"][literal["reference_pointer"]]
    prior_source = old["compilation_source_row"]
    checks = (
        row["row_sha256"] == old["row_sha256"], row["occurrence_id"] == old["occurrence_id"],
        row["bacdive_id"] == old["bacdive_id"], row["producer_rows"] == old["producer_rows"],
        row["object"] == old["object"], candidate["data_row"] == prior_source["data_row"],
        candidate["fields"] == prior_source["fields"], summary["dataset_sha256"] == prior_source["file_sha256"],
        summary["dataset_file_id"] == prior_source["file_id"], summary["dataset_doi"] == prior_source["dataset_doi"],
        candidate["matching_deposits"] == old["shared_collection_accessions"],
        candidate["same_designation"] is True, candidate["same_taxon_name"] is False,
        raw["species"] == old["bacdive_species"], raw["strain_designation"] == old["bacdive_designation"],
        row["retained_shape_by_pointer"] == {old["field_pointer"]: old["field_value"]},
        literal["field_pointer"] == old["field_pointer"], literal["ref_pointer"] == old["field_ref_pointer"],
        literal["field_raw_reference_id"] == literal["entry_raw_reference_id"] == old["reference_id"],
        all(literal[k] == v for k, v in old["literal_compilation_doi"].items()),
        literal["owner_pointer"] == old["field_ref_pointer"].rsplit("/", 1)[0],
        target["pointer"] == old["cross_reference_pointer"], target["literal"] == old["cross_reference_id"],
        target["state"] == "unresolved_target", target["targets"] == old["matching_target_entries_within_raw_record"],
        row["computed_original_article_doi"] == old["original_description_doi_from_dataset"],
        bibliography["pointer"] == old["separate_raw_strain_bibliography"]["pointer"],
        bibliography["raw_token"] == bibliography["normalized_doi"] == old["separate_raw_strain_bibliography"]["doi"],
        bibliography["role"] == "bibliography_doi",
        all(row[k] == summary[k] == old[k] == 0 for k in ("scientific_review_credit", "calibration_credit", "production_credit")),
    )
    if not all(checks):
        raise ValueError("DLS-10 source pointers, row identity, citation role or credit differs")
    return {"ordinal": old["ordinal"], "prior_source_sha256": PILOT_SHA, "verified": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pilot-source", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.output, args.pilot_source)))
