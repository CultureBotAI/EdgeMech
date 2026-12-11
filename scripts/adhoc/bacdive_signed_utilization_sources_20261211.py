"""Reconstruct September immediate-field citation metadata for one utilization predicate.

Inputs are the pinned raw, release, producer and DOI catalog, plus the earlier #646
control. Private output contains positional evidence and identifiers, December 11, 2026.
"""
import argparse
import csv
import gzip
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_activity_field_citations_20261211 import (
    KIT,
    METPO,
    PINS,
    SECTION,
    compute,
    historical_selectors,
)
from bacdive_direct_field_population_20261211 import encode
from bacdive_private_report_20261210 import publish
from verify_activity_field_sources_20261211 import verify
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREDICATE = "METPO:2000028"
RELATION = "RO:0000057"
POPULATION = 323282
PRIOR = Path("wei-gu-publication-utilization-20261210")
PRIOR_PILOT = "530fb38fe473a59cce0b4fbba2b51b92fdd23cf1d03e35b01eb898d2dfeebacd"
PRIOR_FULL = "0fa45ddf1eb19627563ee92655fe60b709c571f2e87607343280b1738a1bceeb"
BLOCK = "metabolite utilization"
KIND = "kind of utilization tested"
SIGN = "utilization activity"


def selectors(root, kg):
    historical_selectors(root, kg)
    raw = kg / "data/raw"
    kits = json.loads(checked_file(raw / "assay_kits_simple.json", KIT))["api_kits"]
    require(not any(p.get("id") == PREDICATE for kit in kits
                    for p in kit.get("metpo_predicates", {}).values()), "Additional panel route")
    return entry_selectors(raw, PREDICATE), None


def entry_selectors(raw, predicate):
    lines = checked_file(raw / "metpo-properties.tsv", METPO).decode().splitlines()
    mapped = {}
    for row in csv.DictReader(lines[2:], fieldnames=lines[0].split("\t"), delimiter="\t"):
        identifier = row.get(" ID", "").strip() or row.get("ID", "").strip()
        outcome = row["assay outcome"].strip()
        if identifier and row["label"].strip() and outcome:
            for token in row["synonym property and value TUPLES"].split("|"):
                match = re.search(r"'([^']+)'", token)
                if match:
                    mapped[match[1], outcome] = identifier
    selected = {pair for pair, value in mapped.items() if value == predicate}
    require(bool(selected), "No archived utilization selector")
    return selected


def field_sources(record, selected, _):
    result = defaultdict(list)
    section = record.get(SECTION)
    if not isinstance(section, dict) or BLOCK not in section:
        return result
    block = section[BLOCK]
    cells = enumerate(block) if isinstance(block, list) else [(None, block)]
    block_position = list(section).index(BLOCK)
    for index, item in cells:
        if not isinstance(item, dict) or not item.get("Chebi-ID"):
            continue
        if (item.get(KIND), item.get(SIGN)) in selected:
            position = [block_position, index, list(item).index(SIGN)]
            result["CHEBI:" + str(item["Chebi-ID"])].append(("entry", position, item))
    return result


def compare_prior(row, prior, record_index):
    require(row["row_sha256"] == prior["row_sha256"] and row["source_class"] == "unique_entry",
            "Earlier physical row or source class differs")
    source, = row["candidates"]
    field, = prior["raw_items"]
    item_index = source["position"][1]
    ptr = f"/{record_index}/{SECTION}/{BLOCK}"
    if item_index is not None:
        ptr += f"/{item_index}"
    owners = [binding["candidate_items"] for binding in source["reference_bindings"]]
    ids = [binding["reference_id"] for binding in source["reference_bindings"]]
    producers = [(n + 1, pin) for n, pin in row["producer"]]
    require(ptr == field["observation_pointer"] and owners == field["candidate_reference_items"]
            and ids == [str(i) for i in field["raw_ref"]]
            and producers == [(p["physical_line"], p["row_sha256"]) for p in prior["producer_rows"]],
            "Earlier field, immediate references or producer differ")
    expected = {p[4:].lower() for p in prior["publications"].split("|") if p.lower().startswith("doi:")}
    require(set(source["doi"]) == expected and not field["ambiguous_or_missing_reference"],
            "Earlier uniquely linked publication differs")


def source_counts(path, prior):
    counts = Counter()
    matched = set()
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            for row in record["originals"]:
                sources = row["candidates"]
                groups = [set(c["doi"]) for c in sources]
                links = [ref for c in sources for ref in c["reference_bindings"]]
                if not sources:
                    counts["no_candidate_source_field"] += 1
                elif not links:
                    counts["candidates_without_any_reference_token"] += 1
                if any(not ref["candidate_items"] for ref in links):
                    counts["with_unresolved_reference_token"] += 1
                if any(len(ref["candidate_items"]) > 1 for ref in links):
                    counts["with_ambiguous_reference_token"] += 1
                if len(groups) > 1 and set.intersection(*groups):
                    counts["multiple_fields_with_a_common_doi"] += 1
                if row["ordinal"] in prior:
                    compare_prior(row, prior[row["ordinal"]], record["record_index"])
                    matched.add(row["ordinal"])
    require(matched == prior.keys(), "Earlier cohort member absent")
    return dict(counts, earlier_field_controls=len(matched))


def run(args):
    control, = json.loads(checked_file(args.root / PRIOR / "canary-fixed.json", PRIOR_PILOT))["rows"]
    require(control["predicate"] == PREDICATE, "Prior pilot predicate differs")
    prior = {control["ordinal"]: control}
    if args.full:
        retained = json.loads(checked_file(args.root / PRIOR / "full-fixed.json", PRIOR_FULL))
        prior = {r["ordinal"]: r for r in retained["rows"] if r["predicate"] == PREDICATE}
        require(prior.get(control["ordinal"]) == control and len(prior) == 345, "Earlier cohort differs")
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    pilot_path = args.out / "pilot.jsonl.gz"
    checked_pilot = None
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        folder = Path(tmp)
        for full in ([False, True] if args.full else [False]):
            stage = folder / ("full" if full else "pilot")
            stage.mkdir()
            result, sample, counts = compute(args.root, args.kg, stage, not full, selectors=selectors,
                                             field_reader=field_sources, family=PREDICATE, relation=RELATION,
                                             pilot=control["ordinal"], pilot_pin=control["row_sha256"],
                                             population=POPULATION)
            blob = result.read_bytes()
            pin = digest(blob)
            if not full and args.full:
                checked_pilot = checked_file(pilot_path, pin)
                require(json.loads(checked_file(args.out / "pilot-verification.json", args.pilot_verification))
                        ["lookup_sha256"] == pin, "Pilot verification differs")
                continue
            product = args.out / ("originals.jsonl.gz" if full else "pilot.jsonl.gz")
            verified = verify(result, pin, {}, control_record=json.loads(gzip.decompress(
                checked_pilot)) if full else None)
            details = source_counts(result, prior if full else {control["ordinal"]: control})
            require(verified["counts"]["originals"] == (POPULATION if full else 1)
                    and verified["counts"]["records"] == counts["records"], "Verification count differs")
            if full:
                checked_file(pilot_path, digest(checked_pilot))
            publish(product, blob, allow_identical=True)
            checked_file(product, pin)
            summary = dict(inputs=dict(PINS, prior_pilot=PRIOR_PILOT, prior_full=PRIOR_FULL),
                           predicate=PREDICATE, ordinary_reviews_added=0, by_class=verified["by_class"],
                           counts=dict(counts, **details), unique_keys=verified["counts"],
                           lookup_sha256=pin)
            publish(args.out / ("verification.json" if full else "pilot-verification.json"),
                    encode(summary), allow_identical=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--pilot-verification", help="SHA-256 of the reopened pilot verification")
    args = parser.parse_args()
    if args.full and not args.pilot_verification:
        parser.error("--full requires --pilot-verification")
    run(args)


if __name__ == "__main__":
    os.umask(0o077)
    main()
