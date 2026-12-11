"""Resolve September METPO:2000002 field/reference metadata for the Task103 residual, 2026-12-11.

Read frozen release/producer/raw/catalogue files and seven dated binding controls.
Write a private position-level citation lookup and a bibliographic coverage receipt.
"""
import argparse
import csv
import gzip
import json
import os
import tempfile
from collections import Counter
from functools import partial
from pathlib import Path

from bacdive_activity_field_citations_20261211 import PINS, compute
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_fermentation_citation_sources_20261211 import (
    RELATIONS,
    relation_selectors,
    source_fields,
)
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import candidates
from bacdive_signed_utilization_sources_20261211 import (
    BLOCK,
    PRIOR,
    PRIOR_FULL,
    SECTION,
    compare_prior,
)
from verify_activity_field_sources_20261211 import verify
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREDICATE = "METPO:2000002"
POPULATION = 89290
PILOT_RECEIPT = "7485b74fed8623047574f6e37cd78548583e7e5d180cbddc2c915741c2b5525c"
BINDINGS = ("authored-229-direct-field-text-20261211/outside-nine.tsv",
            "39f485a6559f5ca01fa68f8c2b59867bc477c8dfe9e538126b3d8f150beef650")
RESIDUAL = ("bacdive-reviewed-field-residuals-74-20261211/current/remaining-73.tsv",
            "4e69345eba5d0c05a1d0ab97e3543ac3133632cd43cdfa367406d46d6b82c2b5")


def controls(root):
    def lines(source):
        return csv.reader(checked_file(root / source[0], source[1]).decode().splitlines(), delimiter="\t")

    residual = {tuple(row) for row in lines(RESIDUAL)}
    selected = {int(row[0]): row for row in lines(BINDINGS) if tuple(row[:3]) in residual}
    require(len(selected) == 7, "Dated residual control population differs")
    return selected


def check_binding(record, row, control):
    require([str(row["ordinal"]), row["occurrence_id"], row["row_sha256"]] == control[:3],
            "Dated occurrence identity differs")
    pointer = f'/{record["record_index"]}/{SECTION}/{BLOCK}'
    matches = []
    for candidate in row["candidates"]:
        index = candidate["position"][1]
        field = pointer if index is None else f"{pointer}/{index}"
        if candidate["source"] != "entry" or field != control[4]:
            continue
        for ref in candidate["reference_bindings"]:
            if ref["reference_id"] == control[6] and ref["candidate_items"] == [control[5]]:
                items = record["citation_items"][control[5]]["dois"]
                matches.extend(item for item in items if item[2] == control[7])
    require(len(matches) == 1 and control[7] == control[8], "Dated field, item or DOI mismatch")


def summarize(path, selected):
    seen, direct_keys, common_keys, possible_keys = set(), set(), set(), set()
    coverage = Counter()
    for line in gzip.open(path, "rt", encoding="utf-8"):
        record = json.loads(line)
        for row in record["originals"]:
            direct, common, possible = candidates(row)
            direct_keys.update(direct)
            common_keys.update(common)
            possible_keys.update(possible)
            if direct:
                group = "one_position_with_doi"
            elif common:
                group = "multiple_positions_sharing_doi"
            elif possible:
                group = "candidate_only_doi"
            else:
                group = "no_position_with_typed_doi"
            coverage[group] += 1
            ordinal = row["ordinal"]
            if ordinal in selected:
                check_binding(record, row, selected[ordinal])
                seen.add(ordinal)
    require(seen == selected.keys(), "A dated binding is missing from the physical lookup")
    return dict(disjoint_doi_coverage=coverage, direct_doi_keys=sorted(direct_keys),
                common_doi_keys=sorted(common_keys), possible_doi_keys=sorted(possible_keys),
                dated_controls_reopened=sorted(seen))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--verified-pilot", help="SHA-256 of the saved private pilot receipt for full mode")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    full = args.verified_pilot is not None
    pilot_path = args.out / "pilot.jsonl.gz"
    receipt_path = args.out / "pilot-verification.json"
    selected = controls(args.root)
    pilot = min(selected)
    earlier = json.loads(checked_file(args.root / PRIOR / "full-fixed.json", PRIOR_FULL))
    old, = (row for row in earlier["rows"] if row["ordinal"] == pilot)
    require(old["predicate"] == PREDICATE and old["row_sha256"] == selected[pilot][2], "Wrong pilot control")
    if full:
        receipt = protected(receipt_path)
        saved = protected(pilot_path)
        require(digest(receipt) == args.verified_pilot == PILOT_RECEIPT
                and digest(saved) == json.loads(receipt)["lookup_sha256"],
                "Submitted pilot receipt or bytes differ")
        sample = json.loads(gzip.decompress(saved))
        row, = sample["originals"]
        compare_prior(row, old, sample["record_index"])
        check_binding(sample, row, selected[pilot])
    else:
        selected = {pilot: selected[pilot]}
    with tempfile.TemporaryDirectory(dir=args.out) as stage:
        output, sample, counts = compute(
            args.root, args.kg, Path(stage), not full,
            selectors=partial(relation_selectors, predicate=PREDICATE, panel_count=14),
            field_reader=source_fields, family=PREDICATE, relation=RELATIONS,
            pilot=pilot, pilot_pin=old["row_sha256"], population=POPULATION)
        normalized = json.loads(encode(sample))
        control, = normalized["originals"]
        compare_prior(control, old, sample["record_index"])
        if full:
            require(encode(sample) == gzip.decompress(saved), "Full lookup did not reproduce saved pilot")
        blob = output.read_bytes()
        pin = digest(blob)
        verified = verify(output, pin, {}, control_record=normalized)
        result = summarize(output, selected)
        expected = POPULATION if full else 1
        require(verified["counts"]["originals"] == counts["originals"] == expected
                and sum(result["disjoint_doi_coverage"].values()) == expected, "Incomplete lookup")
        result.update(inputs=dict(PINS, dated_bindings=BINDINGS[1], residual=RESIDUAL[1], prior_rows=PRIOR_FULL),
                      predicate=PREDICATE, lookup_sha256=pin, verification=verified, counts=counts,
                      scientific_reviews_added=0)
        if full:
            result["pilot_verification_sha256"] = args.verified_pilot
            require(protected(pilot_path) == saved and protected(receipt_path) == receipt, "Pilot changed")
        product = args.out / "originals.jsonl.gz" if full else pilot_path
        publish(product, blob, allow_identical=True)
        publish(args.out / "verification.json" if full else receipt_path, encode(result), allow_identical=True)
        print(expected, pin)


if __name__ == "__main__":
    os.umask(0o077)
    main()
