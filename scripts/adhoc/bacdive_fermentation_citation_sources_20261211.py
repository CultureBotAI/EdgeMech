"""Bind September citation owners using the producer relation on eligible physical rows.

Inputs are the archived mappings, release, producer and DOI catalogue. Output is a
private positional citation index. December 11, 2026.
"""
import argparse
import gzip
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path

from bacdive_activity_field_citations_20261211 import (
    KIT,
    PINS,
    SECTION,
    compute,
    historical_selectors,
)
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_signed_utilization_sources_20261211 import RELATION as ENTRY_RELATION
from bacdive_signed_utilization_sources_20261211 import (
    entry_selectors,
    field_sources,
    source_counts,
)
from verify_activity_field_sources_20261211 import verify
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREDICATE = "METPO:2000037"
PANEL_RELATION = "RO:0002434"
RELATIONS = frozenset((ENTRY_RELATION, PANEL_RELATION))
POPULATION = 284357
CONTROL_ROW = "a8931b1852fbd23afb3ab14a846d89725c01d6a6aac927eff153d3142f227d0f"
CONTROL_LOOKUP = "3e2838f26101324a0eff2831379f2652fbe915035312fa5ac52ac9079524ec58"
CONTROL_VERIFICATION = "7df3e7dfb94dcc895c88d754507038f5b36a57c72ee20495459cc477f8d5d95c"


def selectors(root, kg):
    raw = kg / "data/raw"
    panels, _ = historical_selectors(root, kg)
    kits = json.loads(checked_file(raw / "assay_kits_simple.json", KIT))["api_kits"]
    mapped = {}
    for kit in kits:
        name = kit.get("kit_name")
        if name not in panels:
            continue
        signs = {s for s, key in (("+", "positive"), ("-", "negative"))
                 if kit.get("metpo_predicates", {}).get(key, {}).get("id") == PREDICATE}
        if signs:
            mapped[name] = (signs, panels[name])
    require(len(mapped) == 1, "Archived panel selector differs")
    return entry_selectors(raw, PREDICATE), mapped


def source_fields(record, selected, panels):
    found = defaultdict(list)
    for target, matches in field_sources(record, selected, None).items():
        found[ENTRY_RELATION, target] = matches
    section = record.get(SECTION)
    if not isinstance(section, dict):
        return found
    for group_position, (name, parent) in enumerate(section.items()):
        if name not in panels or not isinstance(parent, dict):
            continue
        signs, wells = panels[name]
        for position, (label, value) in enumerate(parent.items()):
            well = wells.get(label)
            if (label.startswith("@") or not well or well["type"][0] != "chemical"
                    or not isinstance(value, str) or value not in signs):
                continue
            for target in dict.fromkeys(well.get("chebi_id", [])):
                found[PANEL_RELATION, target].append(("panel", [group_position, None, position], parent))
    return found


def run(args):
    args.out.mkdir(exist_ok=True, parents=True, mode=0o700)
    pilot = args.out / "pilot.jsonl.gz"
    receipt = args.out / "pilot-verification.json"
    saved = None
    if args.full:
        saved = protected(pilot)
        receipt_bytes = protected(receipt)
        require(digest(receipt_bytes) == args.pilot_verification == CONTROL_VERIFICATION
                and json.loads(receipt_bytes)["lookup_sha256"] == digest(saved) == CONTROL_LOOKUP,
                "Pilot receipt and protected content differ")
        control = json.loads(gzip.decompress(saved))
        row, = control["originals"]
        require((row["ordinal"], row["row_sha256"]) == (args.ordinal, CONTROL_ROW),
                "Prior control identity differs")
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        path, sample, counts = compute(args.root, args.kg, Path(tmp), not args.full,
                                       selectors=selectors, field_reader=source_fields, family=PREDICATE,
                                       relation=RELATIONS, pilot=args.ordinal, pilot_pin=CONTROL_ROW, population=POPULATION)
        row, = sample["originals"]
        require(len(row["producer"]) == 1 and row["source_class"] == "unique_panel"
                and row["producer_relation"] == PANEL_RELATION, "Unexpected physical control source")
        candidate, = row["candidates"]
        binding, = candidate["reference_bindings"]
        require(len(binding["candidate_items"]) == 1, "Physical control reference is unresolved")
        if saved is not None:
            require(encode(sample) == gzip.decompress(saved), "Control case differs in full lookup")
        data = path.read_bytes()
        pin = digest(data)
        if not args.full:
            require(pin == CONTROL_LOOKUP, "Reference control differs from enrolled bytes")
        verified = verify(path, pin, {}, control_record=json.loads(encode(sample)))
        details = source_counts(path, {})
        require(verified["counts"]["originals"] == (POPULATION if args.full else 1)
                and verified["counts"]["records"] == counts["records"], "Incomplete lookup")
        summary = dict(predicate=PREDICATE, inputs=PINS, lookup_sha256=pin, scientific_reviews_added=0,
                       counts=dict(counts, **details), verification=verified)
        if saved is not None:
            require(protected(pilot) == saved and protected(receipt) == receipt_bytes,
                    "Protected pilot changed during the run")
            summary["pilot_sha256"] = digest(saved)
            summary["pilot_verification_sha256"] = args.pilot_verification
        target = args.out / "originals.jsonl.gz" if args.full else pilot
        publish(target, data, allow_identical=True)
        checked_file(target, pin)
        publish(args.out / "verification.json" if args.full else receipt, encode(summary), allow_identical=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--ordinal", type=int, required=True, help="Private enrolled control ordinal")
    p.add_argument("--full", action="store_true")
    p.add_argument("--pilot-verification", help="SHA-256 of the reopened pilot verification")
    args = p.parse_args()
    if args.full and not args.pilot_verification:
        p.error("--full requires --pilot-verification")
    run(args)


if __name__ == "__main__":
    os.umask(0o077)
    main()
