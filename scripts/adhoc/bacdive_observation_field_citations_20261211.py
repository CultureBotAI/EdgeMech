"""Read September METPO:2000511 field citations and separate record roles (2026-12-11)."""
import argparse
import ast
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
from bacdive_direct_field_population_20261211 import encode, packed, protected
from bacdive_location_field_citations_20261211 import CONSTANTS, committed
from bacdive_private_report_20261210 import publish
from verify_activity_field_sources_20261211 import verify
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

OBSERVATION = "METPO:2000511"
CONTROL = 4407418
CONTROL_ROW = "d290ecb9efc8bdcaa156bdefef40a0733f1fecf2f98585625bea6504113221b6"
POPULATION = 706765
CONTROL_PRODUCT = "33f8f528fb761a6ce13fb3f882762692db12f4b7a525eefa713265a286801f1d"
CONTROL_PRODUCER = "8e91a21b1eb5fe527a4647fabe18184aacd3db190f723f566a5cc5137fef24bf"
SUMMARY_PIN = "764750c6a269e11675ed0e26911fd33f9681aad24e97515ae731bde02f8432c3"


def rules(root, kg):
    panels, _ = historical_selectors(root, kg)
    data = json.loads(checked_file(kg / "data/raw/assay_kits_simple.json", KIT))
    polarities = {}
    for kit in data["api_kits"]:
        name = kit.get("kit_name")
        if name not in panels:
            continue
        polarities[name] = {sign for sign, key in (("+", "positive"), ("-", "negative"))
                            if kit.get("metpo_predicates", {}).get(key, {}).get("id")}
        require(all(p.get("id") != OBSERVATION for p in kit.get("metpo_predicates", {}).values()),
                "The same predicate is configured for a different source route")
    properties = ast.parse(committed(kg, "kg_microbe/transform_utils/constants.py", CONSTANTS))
    constants = {t.id: ast.literal_eval(node.value) for node in properties.body if isinstance(node, ast.Assign)
                 for t in node.targets if isinstance(t, ast.Name) and t.id in ("ASSAY_PREFIX", "BACDIVE_ASSAY_PREDICATE")}
    require(constants == {"ASSAY_PREFIX": "kgmicrobe.assay:", "BACDIVE_ASSAY_PREDICATE": OBSERVATION},
            "Historical predicate or identifier encoding differs")
    return panels, polarities


def observation_sources(record, panels, polarities):
    found = defaultdict(list)
    for pos, (name, parent) in enumerate(record.get(SECTION, {}).items()):
        if not name.startswith("API ") or name not in panels or not isinstance(parent, dict):
            continue
        for j, (key, value) in enumerate(parent.items()):
            item = panels[name].get(key)
            if key.startswith("@") or not item or item["type"][0] != "chemical" or not item.get("chebi_id"):
                continue
            if value in ("+", "-") and value in polarities[name]:
                identifier = ("kgmicrobe.assay:" + name + "_" + key).replace(" ", "_")
                found[identifier].append(("panel", [pos, None, j], parent))
    return found


def run(root, kg, folder, single):
    return compute(root, kg, folder, single, selectors=rules, field_reader=observation_sources,
                   family=OBSERVATION, relation="RO:0002434", pilot=CONTROL, pilot_pin=CONTROL_ROW,
                   population=POPULATION)


def pilot_bytes(sample, counts):
    row, = sample["originals"]
    require(row["ordinal"] == CONTROL and row["row_sha256"] == CONTROL_ROW
            and row["producer"] == [(1713883, CONTROL_PRODUCER)], "Physical control differs")
    counts = {key: value for key, value in counts.items() if key != "records"}
    product = dict(inputs=dict(PINS, constants=CONSTANTS), predicate=OBSERVATION, counts=counts,
                   records=[sample], scientific_reviews_added=0)
    return packed(encode(product), 6)


def verify_saved(out, full):
    control = verify(out / "pilot.json.gz", CONTROL_PRODUCT, {}, single_record_envelope=True)
    require(control["counts"]["originals"] == 1 and control["by_class"]["unique_panel"]["with_typed_doi"] == 1,
            "Single field control differs")
    pilot_report = out / "pilot-verification.json"
    if not full:
        publish(pilot_report, encode(control), allow_identical=True)
        return
    require(protected(pilot_report) == encode(control), "Prior pilot verification differs")
    summary_bytes = protected(out / "summary.json")
    require(digest(summary_bytes) == SUMMARY_PIN, "Stored population summary differs from measured version")
    summary = json.loads(summary_bytes)
    saved_control = checked_file(out / "pilot.json.gz", CONTROL_PRODUCT)
    control_record, = json.loads(gzip.decompress(saved_control))["records"]
    result = verify(out / "originals.jsonl.gz", summary["lookup_sha256"], {}, control_record=control_record)
    require(result["counts"]["originals"] == POPULATION and
            all(summary["counts"][cls] == v["originals"] for cls, v in result["by_class"].items()),
            "Physical source classifications differ")
    publish(out / "verification.json", encode(result), allow_identical=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--verify", action="store_true", help="Independently recompute identifier sets from saved field links")
    args = parser.parse_args()
    if args.verify:
        verify_saved(args.out, args.full)
        return
    args.out.mkdir(mode=0o700, exist_ok=True)
    target = args.out / "pilot.json.gz"
    saved = protected(target) if args.full else None
    if args.full:
        require(digest(saved) == CONTROL_PRODUCT, "Wrong saved control before population access")
    with tempfile.TemporaryDirectory(dir=args.out) as scratch:
        stage = Path(scratch)
        control_dir = stage / "control"
        control_dir.mkdir(mode=0o700)
        _, sample, counts = run(args.root, args.kg, control_dir, True)
        pilot = pilot_bytes(sample, counts)
        require(digest(pilot) == CONTROL_PRODUCT, "Control evidence differs from the verified source")
        if not args.full:
            publish(target, pilot, allow_identical=True)
            require(protected(target) == pilot, "Reopened control differs")
            return
        require(pilot == saved, "Independent control replay differs before expansion")
        full, matched, counts = run(args.root, args.kg, stage, False)
        require(encode(matched) == encode(sample), "Bound control differs on expansion")
        blob = full.read_bytes()
        publish(args.out / "originals.jsonl.gz", blob, allow_identical=True)
        publish(args.out / "summary.json", encode(dict(
            inputs=dict(PINS, constants=CONSTANTS), predicate=OBSERVATION, counts=counts,
            lookup_sha256=digest(blob), pilot_sha256=digest(pilot), scientific_reviews_added=0)), allow_identical=True)


if __name__ == "__main__":
    os.umask(0o077)
    main()
