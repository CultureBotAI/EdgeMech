"""Reopen one strain-specific evidence assessment for #399, 2026-12-09.

Read the retained one-case field replay, original Europe PMC metadata, frozen
model/term audits and September build receipt. Save only a local preparation receipt.
"""

import argparse
import hashlib
import json
from pathlib import Path

import yaml
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_140893_shape_preparation_20261209 import checked, require

from edgemech.occurrence_review import CATEGORIES

PACKET = Path(__file__).resolve().parents[2] / "docs/reviews/bacdive-133098-filament-arrangement-20261209.yaml"
PACKET_SHA = "3c7311f356cba5da45d4106e413edb51aeaefd5fb922de8d4582cb22f6ffe00d"
MODEL_SHA = "67dc410eb11f4d1d3455230e2573cc211195930681b7a1f40c51f3bcd352f74c"
PAPER_SHA = "595f48b8528052dad36e36381d299eec74229805b4df782b984793f79fc84bef"
LOOKUP_SHA = "bf46a2bc8f776bd229c936c795cb5a4b51f34a5c9ac2e2960721c2b8d9d40a43"


def verify(evidence, field, model, ontology, history, lookup):
    packet_bytes = checked(PACKET, PACKET_SHA)
    packet = yaml.safe_load(packet_bytes)
    source, paper, release, authority = (packet[k] for k in ("source", "paper", "release", "authorities"))
    bound = json.loads(checked(field, source["one_ordinal_field_readback_sha256"]))
    selected = json.loads(checked(lookup, LOOKUP_SHA))
    require(selected["ordinal"] == bound["row_number"] == release["ordinal"]
            and selected["row_sha256"] == bound["row_sha256"] == release["row_sha256"]
            and selected["occurrence_id"] == bound["occurrence_id"] == release["occurrence_id"]
            and selected["scope_disposition"] == release["scope"] == "eligible", "Released occurrence differs")
    require(release["subject"] == f"kgmicrobe.strain:bacdive_{bound['bacdive_id']}"
            and bound["object"] == release["object"] and bound["relation"] == release["relation"],
            "Source endpoints or relation differ")
    observation, = bound["matching_field_observations"]
    link, = observation["reference_links"]
    entry, = link["entries"]
    citation, = entry["doi_occurrences"]
    require((observation["field_pointer"], observation["raw_shape"]) == (source["field_pointer"], source["field_value"])
            and link["resolution"] == "unique" and link["raw_reference_id"] == entry["raw_reference_id"] == source["reference_id"]
            and citation["pointer"] == source["reference_pointer"] and citation["raw_token"] == paper["doi"],
            "Exact field or its paper reference differs")
    chain = json.loads(checked(history, source["generating_file_full_readback_sha256"]))
    require(chain["phase"] == "full" and chain["full_retained_member_pairs_rehashed"] is True
            and chain["release_manifest_sha256"] == selected["release_manifest_sha256"] == release["manifest_sha256"]
            and chain["raw_file"]["sha256"] == selected["raw_bacdive_sha256"] == source["raw_bacdive_sha256"]
            and bound["producer_rows"] == [{"row_number": source["producer_ordinal"], "sha256": source["producer_row_sha256"]}],
            "Historical raw, producer or release binding differs")
    hit, = json.loads(checked(evidence, PAPER_SHA))["resultList"]["result"]
    abstract = hit["abstractText"]
    require(hit["id"] == paper["pmid"] and hit["doi"] == paper["doi"] and paper["snippet"] in abstract
            and all(deposit in abstract for deposit in source["deposits"])
            and hashlib.sha256((abstract + "\n").encode()).hexdigest() == paper["indexed_abstract_sha256"]
            and paper["paper_body_inspected"] is False and paper["extent"] == "primary_paper_abstract",
            "Paper identity, passage or extent differs")
    cohort = json.loads(checked(model, MODEL_SHA))
    row, = [r for r in cohort["rows"] if r["ordinal"] == release["ordinal"]]
    require(row["occurrence_id"] == release["occurrence_id"] and row["object_curie"] == release["object"]
            and row["strict_domain"] == row["strict_range"] == "fails"
            and row["project_outcome"] == "accepted_under_house_rule", "Model binding differs")
    terms = json.loads(checked(ontology, authority["source_comparison_sha256"]))
    term, = [t for t in terms["rows"] if t["id"] == release["object"]]
    require(term["metpo_definition"] is None and term["locators"] == [authority["definition_source"]]
            and "arrangement" in terms["external_terms"][authority["definition_source"]]["definition"],
            "Versioned ontology source differs")
    axes = {k: item["category"] for k, item in packet["assessments"].items()}
    require(axes.keys() == CATEGORIES.keys() and all(v in CATEGORIES[k] for k, v in axes.items()),
            "Unknown assessment category")
    credits = {k: packet[k] for k in ("scientific_review_credit", "calibration_credit", "production_credit")}
    require(packet["native_review_saved"] is False and all(type(v) is int and v == 0 for v in credits.values()),
            "Preparation credit changed")
    return {"ordinal": release["ordinal"], "occurrence_id": release["occurrence_id"],
            "packet_sha256": hashlib.sha256(packet_bytes).hexdigest(), "assessments": axes,
            "doi": paper["doi"], "paper_extent": paper["extent"], "native_review_saved": False, **credits}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("evidence", "field", "model", "ontology", "history", "lookup", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = vars(parser.parse_args())
    target = args.pop("output")
    data = encoded(verify(**args))
    save_once(target, data)
    require(target.read_bytes() == data, "Saved readback differs")
