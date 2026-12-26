"""Project only exact cocci / coccus-shaped held rows to article leads, 2026-12-09.

Inputs are the immutable private #367 and #359 source projections, the #369
roster receipt and the separately inspected MOB10 source. Write a private
one-ordinal or full lead receipt. The retained literal ledger stays intact.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from check_bacdive_shape_keywords_20261209 import require
from link_bacdive_cell_shape_citations_20261209 import checked, digest, encoded, save_once
from match_ijsem_shape_source_rows_20261209 import COLLECTIONS, COMPILATION, deposits, original_doi
from verify_mob10_3221149_paper_morphology_20261209 import BASELINE, PDF
from verify_shape_raw_cross_reference_roster_20261209 import (
    DIRECT,
    ORDINAL,
    PROJECTION,
    typed_targets,
)

PAPER = "bba75ff2a1f4388b12b3e1d26ddcf062a5d412853c9395677d9ca3a8bf84a137"
HOLD = "absent_or_incompatible_literal_cell_shape"


def proposal(row):
    if row["disposition"] != HOLD or row["object"] != "METPO:1000668" or row["computed_original_article_doi"] is not None:
        return None
    matches = row["compilation_row_candidates"]
    if len(matches) != 1 or len(row["raw_identity"]) != 1:
        return None
    match, = matches
    fields = match["fields"]
    if (fields["cell shape"] != "cocci" or set(row["retained_shape_by_pointer"].values()) != {"coccus-shaped"}
            or match["conflicting_collection_accessions"]):
        return None
    raw = set().union(*(deposits(f["literal"], False) for f in row["raw_collection_fields"]))
    shared = sorted(x for x in raw & deposits(fields["culture collection codes"], True) if x.split(" ", 1)[0] in COLLECTIONS)
    if shared != match["matching_deposits"]:
        raise ValueError("Deposit projection does not reproduce")
    prefixes = {d.split(" ", 1)[0] for d in shared}
    if not (len(prefixes) >= 2 or (shared and match["same_taxon_name"] and match["same_designation"])):
        return None
    doi = original_doi(fields["article doi"])
    if not doi or doi == COMPILATION:
        return None
    raw_targets = set(typed_targets(row))
    if raw_targets and raw_targets != {doi}:
        return None
    return {"ordinal": row["row_number"], "occurrence_id": row["occurrence_id"], "row_sha256": row["row_sha256"],
            "object": row["object"], "retained_shape_by_pointer": row["retained_shape_by_pointer"],
            "source_data_row": match["data_row"], "compiled_literal": fields["cell shape"],
            "compiled_doi_literal": fields["article doi"], "normalized_doi": doi,
            "matched_deposits": shared, "source_reference_paths": row["literal_compiler_source_paths"],
            "preexisting_raw_target_dois": sorted(raw_targets), "original_literal_disposition": HOLD}


def attach_inspection(lead, paper):
    lead["inspected_paper_pdf_sha256"] = None
    lead["paper_inspection_receipt_sha256"] = None
    if lead["ordinal"] == ORDINAL:
        require(lead["occurrence_id"] == paper["occurrence_id"] and lead["normalized_doi"] == paper["doi"]
                and paper["publisher_pdf_sha256"] == PDF, "Wrong paper, source receipt or occurrence attribution")
        lead["inspected_paper_pdf_sha256"] = paper["publisher_pdf_sha256"]
        lead["paper_inspection_receipt_sha256"] = PAPER


def run(root, output, ordinal):
    require(output.resolve().is_relative_to(root.resolve()) and root.stat().st_mode & 0o077 == 0, "Private output required")
    baseline = json.loads(checked(root / "raw-only-crossref-pilot-3221149-v2.json", BASELINE))
    paper = json.loads(checked(root / "singulisphaera-3221149-primary/morphology-readback-v2.json", PAPER))
    require(paper["ordinal"] == ORDINAL and paper["bibliographic_pilot_sha256"] == BASELINE, "Different paper pilot")
    rows = [json.loads(x) for x in checked(root / "compiler-shape-primary-full-v2/occurrences.jsonl", PROJECTION).splitlines()]
    direct = [json.loads(x) for x in checked(root / "bacdive-shape-paper-reuse-full/pairs.jsonl", DIRECT).splitlines()]
    prior = {(r["row_number"], doi) for r in rows for doi in set(typed_targets(r)) | {r["computed_original_article_doi"]} if doi}
    prior_ordinals = {n for n, _ in prior}
    prior_keys = {doi for _, doi in prior}
    all_keys = prior_keys | {r["normalized_doi"] for r in direct}
    require(len(prior_ordinals) == 566 and len(prior_keys) == baseline["aggregate"]["computed_and_raw_only_union"]
            and len(all_keys) == baseline["aggregate"]["union_of_all_three_doi_rosters"], "Bound roster changed")
    chosen = [r for r in rows if r["disposition"] == HOLD and (ordinal is None or r["row_number"] == ordinal)]
    require(bool(chosen), "No selected strict shape hold")
    forms = Counter()
    accepted = []
    for row in chosen:
        match, = row["compilation_row_candidates"]
        form = (match["fields"]["cell shape"], tuple(sorted(set(row["retained_shape_by_pointer"].values()))))
        forms[form] += 1
        lead = proposal(row)
        if lead:
            attach_inspection(lead, paper)
            accepted.append(lead)
    pairs = {(r["ordinal"], r["normalized_doi"]) for r in accepted}
    ords = {n for n, _ in pairs}
    keys = {d for _, d in pairs}
    require(len(accepted) == len(ords), "Duplicate occurrence in spelling overlay")
    result = {"original_projection_sha256": PROJECTION, "direct_field_stream_sha256": DIRECT,
              "original_roster_receipt_sha256": BASELINE, "paper_case_receipt_sha256": PAPER,
              "vocabulary": paper["lexical_authority"], "ordinal": ordinal,
              "paired_forms": [{"compiled": k, "raw": list(v), "occurrences": n} for (k, v), n in sorted(forms.items())],
              "selected_shape_holds": len(chosen), "overlay_occurrences": len(accepted), "overlay_distinct_dois": len(keys),
              "prior_qualified_occurrences": len(prior_ordinals), "overlap_prior_occurrences": len(ords & prior_ordinals),
              "newly_qualified_occurrences": len(ords - prior_ordinals), "combined_qualified_occurrences": len(ords | prior_ordinals),
              "new_original_occurrence_doi_pairs": len(pairs - prior), "overlap_prior_occurrence_doi_pairs": len(pairs & prior),
              "overlap_511_original_dois": len(keys & prior_keys), "new_over_511_original_dois": len(keys - prior_keys),
              "combined_original_dois": len(prior_keys | keys), "overlap_3404_all_dois": len(keys & all_keys),
              "new_over_3404_all_dois": len(keys - all_keys), "combined_all_dois": len(all_keys | keys),
              "paper_inspected_occurrences": sum(r["inspected_paper_pdf_sha256"] is not None for r in accepted),
              "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0, "leads": accepted}
    data = encoded(result)
    save_once(output, data)
    checked(output, digest(data))
    print(digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    run(args.private_root, args.output, args.ordinal)
