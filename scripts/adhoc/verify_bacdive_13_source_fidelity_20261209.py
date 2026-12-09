"""Join #405's single field and six-axis readbacks to the September build proof, 2026-12-09.

Reads pinned local receipts and the two preparation documents. Writes one private
successor receipt. It has no contact with the graph, paper archive or native review store.
"""

import argparse
import json
from pathlib import Path

import yaml
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_13_malorum_shape_20261209 import PACKET, PACKET_SHA
from verify_bacdive_140893_shape_preparation_20261209 import checked, require

SUCCESSOR = PACKET.with_name("bacdive-13-3296293-source-fidelity-20261209.yaml")
SUCCESSOR_SHA = "cfebbfec6dbcdb231fc1025a9d08cb781aecac1c62a39e891d016dad42a9a6c0"


def verify(previous, field, history):
    case = yaml.safe_load(checked(PACKET, PACKET_SHA))
    decision = yaml.safe_load(checked(SUCCESSOR, SUCCESSOR_SHA))
    pins = decision["input_sha256"]
    original = json.loads(checked(previous, pins["original_readback"]))
    raw = json.loads(checked(field, pins["field_replay"]))
    chain = json.loads(checked(history, pins["historical_build_full"]))
    r, b = case["release"], case["bacdive"]
    require(decision["previous_packet_sha256"] == original["packet_sha256"] == PACKET_SHA
            and decision["occurrence_id"] == original["occurrence_id"] == r["occurrence_id"]
            and r["ordinal"] == original["ordinal"] == decision["ordinal"], "Predecessor identity differs")
    require(raw["phase"] == "one_ordinal" and len(raw["citations"]) == 1, "Expected one original field")
    row, = raw["citations"]
    require((row["ordinal"], row["occurrence_id"], row["row_sha256"]) ==
            (r["ordinal"], r["occurrence_id"], r["row_sha256"])
            and (row["bacdive_id"], row["field_pointer"], row["raw_shape"], row["reference_id"]) ==
                (b["record_id"], b["field_pointer"], b["raw_value"], b["reference_id"])
            and row["producer_rows"] == [{"row_number": b["producer_ordinal"], "sha256": b["producer_row_sha256"]}],
            "Case-specific raw, producer or release row differs")
    require(chain["schema"] == "edgemech-historical-bacdive-input/1" and chain["phase"] == "full"
            and chain["full_retained_member_pairs_rehashed"] is True and chain["scientific_before_after_maps_equal"] is True
            and chain["raw_file"]["sha256"] == raw["raw_bacdive_sha256"] == b["raw_json_sha256"]
            and chain["release_manifest_sha256"] == raw["release_manifest_sha256"] == r["manifest_sha256"]
            and chain["admitted_bacdive_members"]["source_finalization.json"]["sha256"] == b["producer_finalization_sha256"]
            and chain["admitted_bacdive_members"]["edges.tsv"]["sha256"] == decision["producer_member_sha256"]
            and chain["release_members"]["merged-kg_edges.tsv"]["sha256"] == decision["release_member_sha256"],
            "September input, producer and release identities do not join")
    prior = {k: v["category"] for k, v in case["assessments"].items()}
    update = decision["source_fidelity"]
    require(prior == original["assessments"] and prior["source_fidelity"] == update["supersedes"] == "NOT_ASSESSABLE"
            and update["category"] == "SUPPORTED" and decision["status"] == case["status"]
            and decision["native_review_saved"] is False, "Revision extends beyond the provisional fidelity decision")
    credit = {k: decision[k] for k in ("scientific_review_credit", "calibration_credit", "production_credit")}
    require(all(type(v) is int and v == original[k] == 0 for k, v in credit.items()), "Credit differs")
    return {"ordinal": r["ordinal"], "occurrence_id": r["occurrence_id"],
            "assessments": {**prior, "source_fidelity": update["category"]}, "input_sha256": pins,
            "previous_packet_sha256": PACKET_SHA, "successor_packet_sha256": SUCCESSOR_SHA,
            "native_review_saved": False, **credit}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "field", "history", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    save_once(args.output, encoded(verify(args.previous, args.field, args.history)))
