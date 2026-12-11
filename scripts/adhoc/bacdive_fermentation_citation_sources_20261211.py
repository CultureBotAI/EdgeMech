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
from dataclasses import dataclass
from functools import partial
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
from bacdive_signed_utilization_sources_20261211 import (
    PRIOR,
    PRIOR_FULL,
    entry_selectors,
    field_sources,
    source_counts,
)
from bacdive_signed_utilization_sources_20261211 import RELATION as ENTRY_RELATION
from verify_activity_field_sources_20261211 import verify
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREDICATE = "METPO:2000037"
PANEL_RELATION = "RO:0002434"
RELATIONS = frozenset((ENTRY_RELATION, PANEL_RELATION))
POPULATION = 284357
CONTROL_ROW = "a8931b1852fbd23afb3ab14a846d89725c01d6a6aac927eff153d3142f227d0f"
CONTROL_LOOKUP = "3e2838f26101324a0eff2831379f2652fbe915035312fa5ac52ac9079524ec58"
CONTROL_VERIFICATION = "7df3e7dfb94dcc895c88d754507038f5b36a57c72ee20495459cc477f8d5d95c"


@dataclass(frozen=True)
class Family:
    predicate: str
    size: int
    panels: int
    pilot_row: str
    pilot_lookup: str
    pilot_verification: str
    pilot_source: str


PREVIOUS = Family(PREDICATE, POPULATION, 1, CONTROL_ROW, CONTROL_LOOKUP, CONTROL_VERIFICATION, "panel")
ADDITIONAL = Family("METPO:2000027", 163942, 14,
                    "14cb44cef14e39c74cea1f25b47e858bc5fd22aa9001f46650e363fbbab729dc",
                    "72d14452850b3b69f4a4cc7b22d1238d620dc24ce6f37c55101fd76397ef6dee",
                    "422fdfddc73eaef7ecc7f676fc4597991285437dc7fc4227577bd27636a9466c", "entry")
SOURCE_38 = Family("METPO:2000038", 157890, 1,
                   "174defa2a9226cea7e7e25525769441ed44f45d0d446731413a200e653d18cd7",
                   "58479c70eb1d1c91dcde0409610dcde419d4f4313238b535f1953fc2ec9a2deb",
                   "96f681d2333299ba5e18f0509bfc462715ac78e6b65bbdd106ed23243e6999e8", "entry")
FAMILIES = {item.predicate: item for item in (PREVIOUS, ADDITIONAL, SOURCE_38)}


def selectors(root, kg, *, family=PREVIOUS):
    return relation_selectors(root, kg, predicate=family.predicate, panel_count=family.panels)


def relation_selectors(root, kg, *, predicate, panel_count):
    raw = kg / "data/raw"
    panels, _ = historical_selectors(root, kg)
    kits = json.loads(checked_file(raw / "assay_kits_simple.json", KIT))["api_kits"]
    mapped = {}
    for kit in kits:
        name = kit.get("kit_name")
        if name not in panels:
            continue
        signs = {s for s, key in (("+", "positive"), ("-", "negative"))
                 if kit.get("metpo_predicates", {}).get(key, {}).get("id") == predicate}
        if signs:
            mapped[name] = (signs, panels[name])
    require(len(mapped) == panel_count, "Archived panel selector differs")
    return entry_selectors(raw, predicate), mapped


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


def run(args, family=PREVIOUS):
    args.out.mkdir(exist_ok=True, parents=True, mode=0o700)
    pilot = args.out / "pilot.jsonl.gz"
    receipt = args.out / "pilot-verification.json"
    saved = None
    if args.full:
        saved = protected(pilot)
        receipt_bytes = protected(receipt)
        require(digest(receipt_bytes) == args.pilot_verification == family.pilot_verification
                and json.loads(receipt_bytes)["lookup_sha256"] == digest(saved) == family.pilot_lookup,
                "Pilot receipt and protected content differ")
        control = json.loads(gzip.decompress(saved))
        row, = control["originals"]
        require((row["ordinal"], row["row_sha256"]) == (args.ordinal, family.pilot_row),
                "Prior control identity differs")
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        path, sample, counts = compute(args.root, args.kg, Path(tmp), not args.full,
                                       selectors=partial(selectors, family=family), field_reader=source_fields,
                                       family=family.predicate, relation=RELATIONS, pilot=args.ordinal,
                                       pilot_pin=family.pilot_row, population=family.size)
        row, = sample["originals"]
        relation = PANEL_RELATION if family.pilot_source == "panel" else ENTRY_RELATION
        require(len(row["producer"]) == 1 and row["source_class"] == "unique_" + family.pilot_source
                and row["producer_relation"] == relation, "Unexpected physical control source")
        candidate, = row["candidates"]
        binding, = candidate["reference_bindings"]
        require(len(binding["candidate_items"]) == 1, "Physical control reference is unresolved")
        if saved is not None:
            require(encode(sample) == gzip.decompress(saved), "Control case differs in full lookup")
        data = path.read_bytes()
        pin = digest(data)
        if not args.full:
            require(pin == family.pilot_lookup, "Reference control differs from enrolled bytes")
        verified = verify(path, pin, {}, control_record=json.loads(encode(sample)))
        inputs = PINS.copy()
        prior = {}
        if args.full and family == ADDITIONAL:
            old = json.loads(checked_file(args.root / PRIOR / "full-fixed.json", PRIOR_FULL))
            prior = {r["ordinal"]: r for r in old["rows"] if r["predicate"] == family.predicate}
            require(len(prior) == 14 and args.ordinal in prior, "Earlier reference controls differ")
            inputs["earlier_field_comparison"] = PRIOR_FULL
        details = source_counts(path, prior)
        require(verified["counts"]["originals"] == (family.size if args.full else 1)
                and verified["counts"]["records"] == counts["records"], "Incomplete lookup")
        summary = dict(predicate=family.predicate, inputs=inputs, lookup_sha256=pin, scientific_reviews_added=0,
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
    p.add_argument("--predicate", default=PREDICATE, choices=FAMILIES)
    p.add_argument("--full", action="store_true")
    p.add_argument("--pilot-verification", help="SHA-256 of the reopened pilot verification")
    args = p.parse_args()
    if args.full and not args.pilot_verification:
        p.error("--full requires --pilot-verification")
    run(args, FAMILIES[args.predicate])


if __name__ == "__main__":
    os.umask(0o077)
    main()
