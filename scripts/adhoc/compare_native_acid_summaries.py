"""Compare frozen MetaTraits negative acid rows to preferred-label native summaries.

Private inputs: the signed 13-column release projection, node TSV and species JSONL.
Output: an aggregate concordance table. EdgeMech September review, 2026-12-13.
"""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path


def verified_lines(root, pin):
    digest = hashlib.sha256()
    with (root / pin["path"]).open("rb") as stream:
        for line in stream:
            digest.update(line)
            yield line
    if digest.hexdigest() != pin["sha256"]:
        raise ValueError(f"Input digest differs: {pin['path']}")


def native_result(item, percentage):
    if item["is_discrete"] is not True:
        return "non_boolean_summary"
    distribution = item["percentages"]
    if "false" not in distribution or set(distribution) - {"true", "false"}:
        return "non_boolean_distribution"
    if any(type(value) not in (int, Decimal) for value in distribution.values()):
        return "invalid_percentage"
    positive = Decimal(distribution.get("true", 0))
    negative = Decimal(distribution["false"])
    if not (positive.is_finite() and negative.is_finite()
            and 0 <= positive <= 100 and 0 <= negative <= 100):
        return "invalid_percentage"
    if abs(positive + negative - 100) > Decimal("0.01"):
        return "invalid_percentage_sum"
    if "true" not in distribution and negative != 100:
        return "missing_positive_percentage"
    label = re.fullmatch(r"false: \((\d+(?:\.\d+)?)%\)", item["majority_label"])
    if not label or negative <= positive:
        return "nonnegative_or_indeterminate_majority"
    displayed = Decimal(label[1])
    half_unit = Decimal(5).scaleb(displayed.as_tuple().exponent - 1)
    if displayed > 100 or abs(displayed - negative) > half_unit:
        return "majority_label_percentage_differs"
    if positive != percentage:
        return "positive_percentage_differs"
    return "exact_negative_and_percentage"


def compare(manifest_path, pilot):
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes, parse_float=Decimal)
    root = manifest_path.parent
    control = manifest["control"]
    control_key = (control["subject"], control["object"], Decimal(control["positive_percent"]))
    counts = Counter()
    for raw in verified_lines(root, manifest["projection"]):
        fields = raw.rstrip(b"\r\n").decode().split("\t")
        if len(fields) != 13 or (fields[1], fields[4]) != ("METPO:2000028", "infores:metatraits"):
            raise ValueError("Expected a headerless, canonical 13-column MetaTraits projection")
        percentage = Decimal(fields[7])
        if not percentage.is_finite() or not 0 <= percentage <= 100:
            raise ValueError("Invalid released percentage")
        key = (fields[0], fields[2], percentage)
        counts[key] += 1
    if counts[control_key] != 1:
        raise ValueError("Pilot must identify one released row")

    wanted = {endpoint for subject, obj, _ in counts for endpoint in (subject, obj)}
    lines = verified_lines(root, manifest["nodes"])
    columns = next(lines).rstrip(b"\r\n").split(b"\t")
    if columns.count(b"id") != 1 or columns.count(b"name") != 1:
        raise ValueError("Missing or repeated node column")
    id_col, name_col = columns.index(b"id"), columns.index(b"name")
    labels = {}
    for raw in lines:
        fields = raw.rstrip(b"\r\n").split(b"\t")
        identifier = fields[id_col].decode()
        if identifier in wanted:
            if identifier in labels:
                raise ValueError("Repeated node identifier")
            labels[identifier] = fields[name_col].decode()

    lookup = defaultdict(set)
    for subject, obj, _ in counts:
        if labels.get(subject) and labels.get(obj):
            lookup[(labels[subject], "builds acid from: " + labels[obj])].add((subject, obj))
    if pilot:
        # A single reported row can share its names with a different released pair.
        counts = Counter({control_key: 1})
        active_routes = {(labels[control_key[0]], "builds acid from: " + labels[control_key[1]])}
    else:
        active_routes = lookup.keys()
    taxa = {name for name, _ in active_routes}
    records = Counter()
    matches = defaultdict(list)
    control_position = (control["native_line"], control["summary_index"])
    control_seen = False
    for line_number, raw in enumerate(verified_lines(root, manifest["native"]), 1):
        record = json.loads(raw, parse_float=Decimal)
        name = record["tax_name"]
        if name not in taxa:
            continue
        records[name] += 1
        for index, item in enumerate(record["summaries"]):
            route = (name, item["name"])
            if route not in active_routes:
                continue
            matches[route].append(item)
            if (line_number, index) == control_position:
                control_seen = (name == labels.get(control_key[0])
                                and route[1] == "builds acid from: " + labels[control_key[1]]
                                and item["num_observations"] == control["observations"]
                                and item["unique_databases"] == control["databases"]
                                and native_result(item, control_key[2]) == "exact_negative_and_percentage")
    if not control_seen:
        raise ValueError("Native control did not reproduce")

    totals = {"zero": Counter(), "nonzero": Counter()}
    for (subject, obj, percentage), quantity in counts.items():
        name, substrate = labels.get(subject), labels.get(obj)
        route = (name, "builds acid from: " + (substrate or ""))
        if not name or not substrate:
            outcome = "missing_endpoint_label"
        elif len(lookup[route]) != 1:
            outcome = "multiple_released_endpoint_pairs_for_labels"
        elif not records[name]:
            outcome = "no_exact_native_taxon_label"
        elif not matches[route]:
            outcome = "no_exact_native_trait_label_for_taxon"
        elif len(matches[route]) > 1:
            outcome = "multiple_native_items_for_labels"
        else:
            outcome = native_result(matches[route][0], percentage)
        totals["nonzero" if percentage else "zero"][outcome] += quantity

    return {"mode": "pilot" if pilot else "full", "physical_rows": counts.total(),
            "distinct_endpoint_and_percentage_tuples": len(counts),
            "by_released_positive_percentage": totals, "native_control_checked": True,
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    result = compare(args.manifest, args.pilot)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
