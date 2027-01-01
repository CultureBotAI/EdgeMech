"""Check GTDB–MetaTraits negative degradation rows against their archived summaries.

Inputs are four pinned September release, supplier, node and species files. Output
is a private JSON comparison for the EdgeMech non-subclass review, 2026-12-13.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

PREDICATE = "METPO:2000033"
SOURCE = "infores:gtdb-metatraits"
CONTROL = ("NCBITaxon:1358", "CHEBI:18246")
SHARED = (
    "subject",
    "object",
    "has_percentage",
    "predicate",
    "primary_knowledge_source",
    "relation",
    "knowledge_level",
    "agent_type",
    "publications",
    "unit",
    "value",
)


def checked_inputs(manifest):
    paths = {}
    for role, item in json.loads(manifest.read_text()).items():
        path = manifest.parent / item["path"]
        with path.open("rb") as data:
            if hashlib.file_digest(data, "sha256").hexdigest() != item["sha256"]:
                raise ValueError(f"Input hash differs for {role}")
        paths[role] = path
    return paths


def columns(header, names):
    fields = header.rstrip(b"\r\n").decode().split("\t")
    if any(fields.count(name) != 1 for name in names):
        raise ValueError("Missing or duplicate input column")
    return [fields.index(name) for name in names]


def group_rows(path, control_line, control_sha):
    rows = Counter()
    ordinals = defaultdict(list)
    marker = b"\tMETPO:2000033\t"
    source = b"\tinfores:gtdb-metatraits\t"
    with path.open("rb") as data:
        indexes = columns(next(data), SHARED)
        for lineno, line in enumerate(data, 2):
            if lineno == control_line and hashlib.sha256(line).hexdigest() != control_sha:
                raise ValueError(f"Control line differs in {path.name}")
            if marker not in line or source not in line:
                continue
            fields = line.rstrip(b"\r\n").decode().split("\t")
            row = tuple(fields[index] for index in indexes)
            if row[3:5] == (PREDICATE, SOURCE):
                rows[row] += 1
                ordinals[row].append(lineno - 1)
    return rows, ordinals


def endpoint_names(path, wanted):
    names = {}
    with path.open("rb") as data:
        i, n, s = columns(next(data), ("id", "name", "synonym"))
        for line in data:
            fields = line.rstrip(b"\r\n").split(b"\t")
            term = fields[i].decode()
            if term in wanted:
                if term in names:
                    raise ValueError(f"Duplicate node ID {term}")
                names[term] = (fields[n].decode(), fields[s].decode().split("|"))
    return names


def substrate_spellings(name, synonyms):
    spellings = {value for value in [name, *synonyms] if value}
    # Preserve case for formulas and stereochemical prefixes.
    return spellings | {s.lower() for s in spellings if re.fullmatch(r"[A-Z][a-z]{3,}", s)}


def signing(item, released):
    if item.get("is_discrete") is not True:
        return "not_discrete"
    dist = item.get("percentages")
    if not isinstance(dist, dict) or "false" not in dist or set(dist) - {"false", "true"}:
        return "not_a_negative_binary_distribution"
    if any(type(v) not in (Decimal, int) for v in dist.values()):
        return "invalid_distribution"
    negative, positive = Decimal(dist["false"]), Decimal(dist.get("true", 0))
    if not all(v.is_finite() and 0 <= v <= 100 for v in (positive, negative)):
        return "invalid_distribution"
    if abs(positive + negative - 100) > Decimal("0.01") or ("true" not in dist and negative != 100):
        return "invalid_distribution"
    sign = re.fullmatch(r"false: \((\d+(?:\.\d+)?)%\)", str(item.get("majority_label")))
    if not sign or negative <= positive:
        return "negative_majority_not_established"
    shown = Decimal(sign[1])
    if shown > 100 or abs(shown - negative) > Decimal(5).scaleb(shown.as_tuple().exponent - 1):
        return "displayed_majority_disagrees"
    return "corroborated" if positive == released else "positive_fraction_differs"


def compare(paths, pilot):
    release, ordinals = group_rows(
        paths["release"], 416740, "cfb9ff53702b1180a4f4338154308520aa9ff7acd62cac1bd09d3b24ac71255b"
    )
    supplier, supplier_ordinals = group_rows(
        paths["supplier"],
        1483605,
        "b83f6b4ed0f087c478e254d9ae717a7b0a8a6bda83ea8eaa2ad1b3432f7b15c0",
    )
    controls = [row for row in release if row[:2] == CONTROL]
    if (
        len(controls) != 1
        or ordinals[controls[0]] != [416739]
        or supplier_ordinals[controls[0]] != [1483604]
    ):
        raise ValueError("The signed control must identify one release and supplier row")
    if Decimal(controls[0][2]) != 0:
        raise ValueError("Unexpected control percentage")
    subjects = {row[0] for row in release}
    objects = {row[1] for row in release}
    names = endpoint_names(paths["nodes"], subjects | objects)
    taxa, substrates = defaultdict(set), defaultdict(set)
    for subject in subjects & names.keys():
        if names[subject][0]:
            taxa[names[subject][0]].add(subject)
    for obj in objects & names.keys():
        for text in substrate_spellings(*names[obj]):
            substrates[text].add(obj)
    selected = Counter({controls[0]: 1}) if pilot else release
    selected_pairs = {row[:2] for row in selected}
    wanted_taxa = {names[sub][0] for sub, _ in selected_pairs if sub in names}
    occurrences, items, ambiguous = Counter(), defaultdict(list), set()
    pilot_seen = False
    with gzip.open(paths["native"], "rb") as stream:
        for lineno, line in enumerate(stream, 1):
            record = json.loads(line, parse_float=Decimal)
            taxon = record["tax_name"]
            if taxon not in wanted_taxa:
                continue
            occurrences[taxon] += 1
            for idx, item in enumerate(record["summaries"]):
                trait = item["name"]
                if not trait.startswith("degradation: "):
                    continue
                label = trait.removeprefix("degradation: ")
                candidates = substrates.get(label, set())
                for subject in taxa[taxon]:
                    for obj in candidates:
                        pair = subject, obj
                        if pair not in selected_pairs:
                            continue
                        if len(candidates) > 1 or len(taxa[taxon]) > 1:
                            ambiguous.add(pair)
                        items[pair].append((lineno, idx, item))
                        if (lineno, idx, pair) == (29319, 97, CONTROL):
                            pilot_seen = (
                                trait == "degradation: cellulose"
                                and taxon == "Lactococcus lactis"
                                and item.get("num_observations") == 298
                                and item.get("unique_databases") == 2
                            )
    if not pilot_seen:
        raise ValueError("Native Lactococcus cellulose control failed")
    strata = {"zero": Counter(), "nonzero": Counter()}
    positions = []
    for row, multiplicity in selected.items():
        subject, obj, pct = row[:3]
        pair = subject, obj
        released = Decimal(pct)
        if not released.is_finite() or not 0 <= released <= 100:
            raise ValueError("Invalid release percentage")
        raw_line = raw_index = ""
        if supplier[row] != release[row]:
            result = "supplier_multiplicity_differs"
        elif subject not in names or obj not in names:
            result = "missing_endpoint_node"
        elif occurrences[names[subject][0]] != 1:
            result = "taxon_name_missing_or_nonunique_in_archive"
        elif pair in ambiguous:
            result = "ambiguous_endpoint_labels"
        elif len(items[pair]) != 1:
            result = "no_matching_named_item" if not items[pair] else "multiple_matching_items"
        else:
            raw_line, raw_index, item = items[pair][0]
            result = signing(item, released)
        if pair == CONTROL and result != "corroborated":
            raise ValueError(f"Cellulose control classified as {result}")
        strata["nonzero" if released else "zero"][result] += multiplicity
        for ordinal in ordinals[row]:
            positions.append((ordinal, row[2], result, raw_line, raw_index))
    return {
        "mode": "pilot" if pilot else "full",
        "selected_release_rows": selected.total(),
        "release_group_rows": release.total(),
        "supplier_group_rows": supplier.total(),
        "release_rows_unmatched_in_supplier": (release - supplier).total(),
        "supplier_rows_unmatched_in_release": (supplier - release).total(),
        "by_released_positive_fraction": strata,
        "control_native_line": 29319,
        "control_native_item": 97,
    }, positions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--positions", required=True, type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    if (
        args.output.exists()
        or args.positions.exists()
        or args.output.resolve() == args.positions.resolve()
    ):
        parser.error("Use two distinct, unused output paths")
    results, positions = compare(checked_inputs(args.manifest), args.pilot)
    results["manifest_sha256"] = hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    with args.positions.open("x") as table:
        table.write("ordinal\tpositive_percentage\tcomparison\tnative_line\tnative_summary_index\n")
        for position in sorted(positions):
            table.write("\t".join(map(str, position)) + "\n")
    with args.positions.open("rb") as table:
        results["positions_sha256"] = hashlib.file_digest(table, "sha256").hexdigest()
    with args.output.open("x") as out:
        json.dump(results, out, indent=2, sort_keys=True)
        out.write("\n")
