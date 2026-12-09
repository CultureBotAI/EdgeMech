"""Count the one verified embedded strain route against the September #472 union, 2026-12-09.

Input is the frozen #335, #472 and #479 accounting plus the two original-source
receipts and the held positive case's independent explicit-locator lookup. Print JSON.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from check_metatraits_embedded_atcc_20261209 import checked

PINS = {
    "positive": "9e28c1ae3d6527e2dadb3a549354a7e910b0678591f114df1a02cc6703bcf9a9",
    "negative": "4b4ac0aef756c7fa74274cb0056bc553583e45b538a46fc1192cf7e81bc311d4",
    "explicit": "66c280a467a406d3e6cfe1269b5a5be406d3d285ef0706d604e71e8123d87914",
    "baseline": "e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc",
    "extent": "5a1c867b59449f36eeae13d69875f79c71a913447e4f01b77bf23ccfd977a24a",
    "prior": "3c08e47e0fe03e758449f3ebb2ac372d10b7a786c6cfe513e44bb9da86e7a52e",
}
EDGE_MEMBER = "merged/20260929/merged-kg_edges.tsv"
TYPED = {"bibliography_doi", "reference_doi"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def count(inputs):
    positive, negative, explicit = (inputs[key] for key in ("positive", "negative", "explicit"))
    baseline, extent, prior = (inputs[key] for key in ("baseline", "extent", "prior"))
    row, = positive["graph"][EDGE_MEMBER]["selected"]
    record, = positive["raw_identity"]["exact_collection_matches"]
    field, = record["collection_fields"]
    dsmz, = record["collection_reference"]
    require(positive["atcc"] == "13985" and field["literal"] == "ATCC 13985" and
            field["ref"] == dsmz["@id"] == 2775 and dsmz["doi/url"].startswith("https://www.dsmz.de/") and
            (record["record_index"], record["bacdive_id"], record["genus"]) == (12986, 13158, "Pseudomonas"),
            "Positive record ownership differs")
    require((row["data_ordinal"], row["subject"], row["predicate"], row["object"]) ==
            (14593921, "kgmicrobe.strain:Pseudomonas_sp_ATCC_13985", "biolink:subclass_of", "NCBITaxon:286") and
            row["eligible"] is True and explicit["scope_disposition"] == "eligible" and
            explicit["record_resolution"] == "no_explicit_locator" and
            (explicit["ordinal"], explicit["row_sha256"]) == (row["data_ordinal"], row["original_row_sha256"]),
            "Original occurrence and independent locator lookup differ")
    require(negative["atcc"] == "35155" and not negative["raw_identity"]["exact_collection_matches"] and
            not negative["graph"][EDGE_MEMBER]["all_incident_source_rows_count_only"], "Negative control differs")
    source = row["primary_source"]
    earlier = baseline["by_source"][source]
    syntax = extent["producer_counts"][source]
    totals = prior["full_differential"]
    require(source == "infores:metatraits" and extent["baseline_sha256"] == PINS["baseline"] and
            extent["later_union_sha256"] == PINS["prior"] and extent["whole_graph_authenticated"] is True and
            earlier["overlap"]["neither"] == earlier["eligible"] == syntax["occurrences"] ==
            syntax["residual_lower_bound"] == syntax["residual_upper_bound"] and
            earlier["excluded"] == syntax["either_collection_form"] == 0 and
            totals["residual"] == extent["scoped_residual"] ==
            totals["eligible"] - totals["distinct_raw_or_graph_route_union"],
            "Prior graph, explicit BacDive, accession and assembly exclusions differ")
    mentions = record["record_doi_mentions"]
    roles = Counter(m["role"] for m in mentions)
    keys = sorted({m["normalized_doi"] for m in mentions if m["role"] in TYPED})
    require(len(keys) == 5 and roles == {"reference_doi": 3, "bibliography_doi": 2, "record_doi": 1} and
            all(str(m["reference_id"]) != str(field["ref"]) for m in mentions), "Typed DOI evidence differs")
    previous = totals["distinct_raw_or_graph_route_union"]
    return {
        "format": "edgemech-single-metatraits-embedded-atcc-route/v1", "input_sha256": PINS,
        "eligible": totals["eligible"], "prior_occurrences_with_measured_route": previous,
        "increment": 1, "occurrences_with_measured_route": previous + 1, "residual": totals["residual"] - 1,
        "remaining_metatraits_without_measured_route": syntax["occurrences"] - 1,
        "added_original": {**row, "occurrence_id": explicit["occurrence_id"], "bacdive_id": record["bacdive_id"],
                           "record_index": record["record_index"], "collection_pointer": field["pointer"],
                           "collection_ref": dsmz, "field_owned_dois": [],
                           "record_doi_mentions_by_role": dict(roles), "typed_record_context_keys": keys,
                           "record_version_doi": next(m["normalized_doi"] for m in mentions if m["role"] == "record_doi")},
        "evidence_extent": "strain_record_reference_and_bibliography_leads",
        "unassessed_incident_occurrences": positive["graph"][EDGE_MEMBER]["all_incident_source_rows_count_only"] - 1,
        "remaining_assembly_qualifying_unchanged": totals["qualifying_assembly_occurrences"],
        "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in PINS:
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    inputs = {k: json.loads(checked(getattr(args, k).read_bytes(), pin)) for k, pin in PINS.items()}
    print(json.dumps(count(inputs), sort_keys=True, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
