"""Bind the article identifiers for two frozen BacDive field citations, #366, 2026-12-09.

Inputs are the retained raw array, the #359 full pair stream and the reviewed
bibliographic metadata. Output is a private, occurrence-addressed JSON overlay.
"""

import argparse
import hashlib
import json
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

AUTHORITY = Path(__file__).resolve().parents[2] / "docs/reviews/bacdive-23233-article-identities-20261209.json"
AUTHORITY_SHA = "f1f5f51aebaf4f334e1e92b73388b0fd3bce4cd29fb7002b029f41158fdb4148"
PAIRS_SHA = "8487325980a7ef76357b3b8e246d492b9b1eb80d3015a0021278b22c67a87da7"
RELEASE_SHA = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
CASES = {3225222: (12, "Acetobacter cerevisiae", "rod-shaped"),
         3296293: (13, "Acetobacter malorum", "ellipsoidal")}


def checked_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Wrong source digest for {path.name}")
    return data


def bind_citation(pair, record, authority):
    """Resolve this field and compare its bibliographic title and exact strain accessions."""
    ordinal = pair["row_number"]
    bacdive_id, species, shape = CASES[ordinal]
    [raw_index] = pair["raw_record_indices"]
    [path] = pair["source_paths"]
    literal = authority["printed_ahead_of_print_doi"]
    paper = authority["indexed_article"]
    redirect = authority["observed_redirect"]
    field = record["Morphology"]["cell morphology"][0]
    field_owner = f"/{raw_index}/Morphology/cell morphology/0"
    reference_id = authority["reference_id"]
    [(position, entry)] = [(i, item) for i, item in enumerate(record["Reference"])
                           if item.get("@id") == reference_id]
    ref_owner = f"/{raw_index}/Reference/{position}"
    if not (
        pair["bacdive_id"] == record["General"]["BacDive-ID"] == bacdive_id
        and record["Name and taxonomic classification"]["species"] == species
        and field["cell shape"] == shape and field["@ref"] == path["field_raw_reference_id"] == reference_id
        and path["entry_raw_reference_id"] == reference_id and path["reference_pointer"] == ref_owner
        and path["owner_pointer"] == field_owner and path["field_pointer"] == field_owner + "/cell shape"
        and path["ref_pointer"] == field_owner + "/@ref" and path["pointer"] == ref_owner + "/doi~1url"
        and path["raw_token"] == entry["doi/url"] == literal == pair["normalized_doi"]
        and entry["title"] == paper["title"] and redirect["target_title"] != paper["title"]
        and len({literal, paper["doi"], redirect["target_doi"]}) == 3
    ):
        raise ValueError(f"Occurrence {ordinal} differs from its bibliographic source bindings")
    deposits = [value.strip() for value in record["External links"]["culture collection no."].split(",")]
    type_strain = paper["type_strain_accessions_by_species"][species]
    shared = sorted(set(type_strain).intersection(deposits))
    # Require both independent collection identifiers present in the paper for this type strain.
    if not all(any(value.startswith(prefix) for value in shared) for prefix in ("DSM ", "LMG ")):
        raise ValueError(f"Insufficient matching collection identifiers for {species}")
    return {
        "ordinal": ordinal, "occurrence_id": pair["occurrence_id"], "row_sha256": pair["row_sha256"],
        "producer_rows": pair["producer_rows"], "bacdive_id": bacdive_id, "species": species,
        "raw_shape": shape, "field_pointer": path["field_pointer"], "field_reference_pointer": path["ref_pointer"],
        "reference_id": reference_id, "reference_title": entry["title"], "title_pointer": ref_owner + "/title",
        "literal_doi_pointer": path["pointer"], "literal_printed_doi": literal,
        "observed_redirect_doi": redirect["target_doi"], "title_matched_doi": paper["doi"],
        "title_matched_pmid": paper["pmid"], "collection_pointer": f"/{raw_index}/External links/culture collection no.",
        "raw_collection_accessions": deposits, "exact_shared_collection_accessions": shared,
        "article_identity": "matched_to_field_reference_by_title_and_strain_accessions",
        "paper_support_for_this_specific_shape": "not_assessed_by_this_overlay",
    }


def make_overlay(raw, pairs, ordinal):
    allowed = set(CASES) if ordinal is None else {ordinal}
    if not allowed <= CASES.keys():
        raise ValueError("Ordinal is outside the two reviewed field citations")
    authority = json.loads(checked_bytes(AUTHORITY, AUTHORITY_SHA))
    pair_data = checked_bytes(pairs, PAIRS_SHA)
    targets = []
    for line in pair_data.splitlines():
        pair = json.loads(line)
        if pair["normalized_doi"] == authority["printed_ahead_of_print_doi"]:
            targets.append(pair)
    if sorted(pair["row_number"] for pair in targets) != sorted(CASES):
        raise ValueError("The exact-shape pair stream does not contain precisely the two expected citations")
    selected = [pair for pair in targets if pair["row_number"] in allowed]
    indices = {pair["raw_record_indices"][0] for pair in selected}
    records = {i: rec for i, rec in iter_records(raw) if i in indices}
    return {
        "schema": "edgemech-occurrence-bibliographic-overlay/v1", "release_manifest_sha256": RELEASE_SHA,
        "raw_bacdive_sha256": RAW_SHA, "full_pair_stream_sha256": PAIRS_SHA, "authority_sha256": AUTHORITY_SHA,
        "phase": "one_ordinal" if ordinal is not None else "both_occurrences",
        "generating_raw_version_certified": False, "scientific_review_credit": 0, "calibration_credit": 0,
        "production_credit": 0, "authority": authority,
        "citations": [bind_citation(pair, records[pair["raw_record_indices"][0]], authority) for pair in selected],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--pairs", type=Path, required=True)
    parser.add_argument("--ordinal", type=int, choices=CASES)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = encoded(make_overlay(args.raw, args.pairs, args.ordinal))
    save_once(args.output, payload)
    sha = hashlib.sha256(payload).hexdigest()
    checked_bytes(args.output, sha)
    print(sha)
