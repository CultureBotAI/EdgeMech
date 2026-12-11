"""Trace September positive activity originals to archived citation owners, 2026-12-11.

Inputs are the pinned release, producer, source maps, raw records and reference catalog.
Private outputs contain physical identities, numeric source positions and citations.
"""
import argparse
import gzip
import json
import os
import tempfile
from pathlib import Path

from bacdive_activity_field_citations_20261211 import KIT, PINS, compute, historical_selectors
from bacdive_direct_field_population_20261211 import encode, packed, protected
from bacdive_private_report_20261210 import publish
from verify_activity_field_sources_20261211 import PREVIOUS, saved_controls, verify
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FAMILY = "METPO:2000302"
POPULATION = 438289
CONTROL_ROW = "20f23ee3808fe5e415b26c71e258ccedab09c120c9325ae2cee60d240fcd130d"
CONTROL_PRODUCER = "c230ab46dff7daef035b5746e6a2c97bd5a8d656f1e43d12206d3bbe379be1ec"
CONTROL_SHA = "0627ec08b51164233c6dfa3935817acde6111fdaa8d414c73b791c9fda0e1710"


def check_additional_routes(kits, panels):
    """The chemical branch has its own per-kit predicate and relation."""
    for kit in kits:
        name = kit.get("kit_name")
        predicates = kit.get("metpo_predicates", {})
        if not any(value.get("id") == FAMILY for value in predicates.values()):
            continue
        require(not any(field["type"][0] == "chemical" and field.get("chebi_id")
                        for field in panels.get(name, {}).values()),
                "An additional chemical source route needs reconciliation")


def selectors(root, kg):
    panels, signs = historical_selectors(root, kg, family=FAMILY)
    require(signs == {"+"}, "The frozen positive/weak selector differs")
    data = json.loads(checked_file(kg / "data/raw/assay_kits_simple.json", KIT))
    check_additional_routes(data["api_kits"], panels)
    return panels, signs


def run(root, kg, stage, single, ordinal):
    return compute(root, kg, stage, single, selectors=selectors, family=FAMILY,
                   pilot=ordinal, pilot_pin=CONTROL_ROW, population=POPULATION)


def check_control(sample, ordinal):
    row, = sample["originals"]
    producer, = row["producer"]
    require(row["ordinal"] == ordinal and row["row_sha256"] == CONTROL_ROW
            and producer[1] == CONTROL_PRODUCER, "Pilot release/producer differ")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot-ordinal", type=int, required=True)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, exist_ok=True)
    pilot_path = args.out / "pilot.json.gz"
    if args.full:
        saved = protected(pilot_path)
        require(digest(saved) == CONTROL_SHA, "Saved private control differs before expansion")
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        stage = Path(tmp)
        pilot_stage = stage / "pilot"
        pilot_stage.mkdir(mode=0o700)
        _, sample, _ = run(args.root, args.kg, pilot_stage, True, args.pilot_ordinal)
        check_control(sample, args.pilot_ordinal)
        pilot = packed(encode(sample), 6)
        if not args.full:
            publish(pilot_path, pilot, allow_identical=True)
            return
        require(saved == pilot, "Reconstructed control differs before expansion")
        full, matched, counts = run(args.root, args.kg, stage, False, args.pilot_ordinal)
        require(encode(matched) == encode(sample), "Pilot ancestry differs in the population")
        data = full.read_bytes()
        pin = digest(data)
        verification = verify(full, pin, saved_controls(args.root, sign="+"),
                              control_record=json.loads(gzip.decompress(saved)))
        require(verification["counts"]["originals"] == POPULATION
                and verification["counts"]["earlier_panel_rows_matched"] == 9618
                and all(counts.get(k) == v["originals"] for k, v in verification["by_class"].items()),
                "Coverage, prior controls or source classes differ")
        publish(args.out / "originals.jsonl.gz", data, allow_identical=True)
        summary = dict(predicate=FAMILY, inputs=dict(PINS, earlier_panel=PREVIOUS),
                       counts=counts, verification=verification, lookup_sha256=pin,
                       pilot_sha256=CONTROL_SHA, scientific_reviews_added=0)
        publish(args.out / "summary.json", encode(summary), allow_identical=True)


if __name__ == "__main__":
    os.umask(0o077)
    main()
