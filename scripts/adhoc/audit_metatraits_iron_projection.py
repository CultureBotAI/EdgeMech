"""Compare native chemical labels with released MetaTraits iron(0) endpoints, Dec 13 2026.

A pinned JSON inventory supplies path and sha256 per source. The report contains
aggregate chemical labels and source/predicate counts. A native correspondence
is an exact producer-node name, chemical alias, signed predicate and percentage
match. It does not reconstruct the original transform's taxon resolution.
"""

import argparse
import bisect
import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from count_signed_utilization_20261213 import AUTHORED, checked, file_sha, occurrence, scope_bits

TARGET = "CHEBI:82664"
SOURCES = {"ordinary": "infores:metatraits", "gtdb": "infores:gtdb-metatraits"}
COMMON_COLUMNS = (
    "subject predicate object relation primary_knowledge_source knowledge_level "
    "agent_type has_percentage publications unit value"
).split()
PRODUCER_COLUMNS = {
    "ordinary": set(COMMON_COLUMNS) | {"original_object", "original_subject"},
    "gtdb": set(COMMON_COLUMNS),
}
IRON = re.compile(r"\biron\b|ferric|ferrous|\bfe(?:\b|[0-9(])", re.I)


def records(path):
    with path.open("rb") as probe:
        compressed = probe.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rt") if compressed else path.open()


def classification(name):
    name = name.casefold()
    if name == "iron":
        return "generic"
    if name in {"iron(0)", "fe(0)", "iron metal", "iron powder", "iron dust"}:
        return "zero_or_metal"
    return "other_target_alias"


def read_aliases(path):
    aliases = set()
    with records(path) as stream:
        for r in csv.DictReader(
            (line for line in stream if not line.startswith("#")), delimiter="\t"
        ):
            if r["object_id"] == TARGET:
                aliases.update(
                    s.casefold().strip()
                    for s in (r["subject_label"], r["object_label"])
                    if s.strip()
                )
    checked("iron" in aliases and "iron(0)" in aliases, "incomplete target alias set")
    return aliases


def signed_prefixes(path):
    mapping = {}
    with path.open() as stream:
        for r in csv.DictReader(stream, delimiter="\t"):
            if r["assay outcome"] in {"+", "-"}:
                for prefix in re.findall("'([^']+)'", r["synonym property and value TUPLES"]):
                    mapping[r["ID"], prefix] = r["assay outcome"]
    return mapping


def read_ledgers(names, paths, manifest_sha, member):
    result = {}
    previous = {}
    for name in names:
        entries = {}
        with paths[name].open() as stream:
            for ordinal, key, row_sha, role in csv.reader(stream, delimiter="\t"):
                ordinal = int(ordinal)
                checked(1 <= ordinal <= member["rows"] and ordinal not in entries, "ledger ordinal")
                checked(role in AUTHORED | {"historical_only", "reported_only"}, "unknown role")
                checked(
                    occurrence(manifest_sha, member["sha256"], ordinal, row_sha) == key,
                    "ledger occurrence",
                )
                entries[ordinal] = (row_sha, role)
        checked(previous.items() <= entries.items(), "cutoff did not retain predecessor")
        result[name] = entries
        previous = entries
    return result


def read_physical(paths, manifest_sha, member, ledgers, pilot):
    ends, shards = scope_bits(paths["scope"], manifest_sha, member)
    enrolled = set().union(*(x.keys() for x in ledgers.values()))
    digest = hashlib.sha256()
    rows = {}
    with paths["release"].open("rb") as stream:
        header = stream.readline()
        digest.update(header)
        columns = header.decode().rstrip("\n").split("\t")
        for ordinal, line in enumerate(stream, 1):
            digest.update(line)
            relevant = b"\tCHEBI:82664\t" in line
            if ordinal not in enrolled and not relevant:
                continue
            part = bisect.bisect_left(ends, ordinal)
            checked(part < len(ends), "ordinal outside scope")
            offset = ordinal - (ends[part - 1] if part else 0) - 1
            eligible = shards[part][offset // 8] & (1 << (offset % 8))
            if ordinal in enrolled:
                row_sha = hashlib.sha256(line).hexdigest()
                checked(
                    eligible
                    and all(
                        table.get(ordinal, (row_sha,))[0] == row_sha for table in ledgers.values()
                    ),
                    "ineligible or stale ledger row",
                )
            if relevant and eligible and (pilot is None or ordinal == pilot):
                row = dict(zip(columns, line.decode().rstrip("\n").split("\t"), strict=True))
                if row["object"] == TARGET and row["primary_knowledge_source"] in SOURCES.values():
                    rows[ordinal] = row
    checked(
        digest.hexdigest() == member["sha256"] and ordinal == member["rows"],
        "release bytes or row count",
    )
    checked(pilot is None or set(rows) == {pilot}, "pilot is outside eligible selection")
    return rows


def native_evidence(paths, key, subjects, aliases):
    labels = defaultdict(set)
    with paths[key + "_nodes"].open() as stream:
        for r in csv.DictReader(stream, delimiter="\t"):
            if r["id"] in subjects and r["name"]:
                labels[r["name"]].add(r["id"])
    native, vocab = defaultdict(Counter), Counter()
    with records(paths[key + "_raw"]) as stream:
        for line in stream:
            obj = json.loads(line)
            ids = labels.get(obj["tax_name"], set())
            for summary in obj["summaries"]:
                label = summary["name"]
                prefix, delim, substance = label.partition(":")
                if not delim:
                    continue
                term = substance.strip().casefold()
                if term in aliases or IRON.search(term):
                    vocab[label] += 1
                if term not in aliases or not ids:
                    continue
                majority = summary.get("majority_label", "")
                if majority == "No robust majority":
                    continue
                sign = "+" if not majority or "true" in majority.lower() else "-"
                pct = float(summary.get("percentages", {}).get("true") or 0)
                for subject in ids:
                    native[subject, prefix, sign, pct][label] += 1
    return native, vocab


def grouped(counter, fields):
    return [dict(zip(fields, key, strict=True), count=n) for key, n in sorted(counter.items())]


def run(inventory, pilot):
    conf = json.loads(inventory.read_bytes())
    paths = {k: Path(v["path"]) for k, v in conf["inputs"].items()}
    expected = {k: v["sha256"] for k, v in conf["inputs"].items()}
    for k, path in paths.items():
        if k != "release":
            checked(file_sha(path) == expected[k], "input pin mismatch: " + k)
    manifest = json.loads(paths["manifest"].read_bytes())
    member = manifest["members"]["merged-kg_edges.tsv"]
    checked(member["sha256"] == expected["release"], "release pin")
    ledgers = read_ledgers(conf["ledgers"], paths, expected["manifest"], member)
    original = read_physical(paths, expected["manifest"], member, ledgers, pilot)
    aliases = read_aliases(paths["sssom"])
    predicates = signed_prefixes(paths["dictionary"])
    physical, matching, vocabulary, reading = Counter(), Counter(), Counter(), Counter()
    for key, source in SOURCES.items():
        rows = {o: r for o, r in original.items() if r["primary_knowledge_source"] == source}
        with paths[key + "_producer"].open() as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            fields = reader.fieldnames
            expected_columns = PRODUCER_COLUMNS[key]
            checked(
                fields and len(fields) == len(expected_columns) and set(fields) == expected_columns,
                "unexpected producer schema for " + key,
            )
            required = Counter(tuple(r[f] for f in fields) for r in rows.values())
            found = Counter()
            for r in reader:
                if r["object"] == TARGET and r["primary_knowledge_source"] == source:
                    checked(None not in r and None not in r.values(), "malformed producer line")
                    projection = tuple(r[f] for f in fields)
                    if projection in required:
                        found[projection] += 1
            checked(not required - found, "release lacks complete producer tuple")
        candidates, vocab = native_evidence(
            paths, key, {r["subject"] for r in rows.values()}, aliases
        )
        for label, n in vocab.items():
            vocabulary[(source, label, label.partition(":")[2].strip().casefold() in aliases)] = n
        for o, r in rows.items():
            pred = r["predicate"]
            checks = [(prefix, sign) for (p, prefix), sign in predicates.items() if p == pred]
            checked(checks, "unmapped signed predicate: " + pred)
            labels = Counter()
            for prefix, sign in checks:
                labels.update(
                    candidates.get((r["subject"], prefix, sign, float(r["has_percentage"])), {})
                )
            if not labels:
                disposition = "unresolved_exact_route"
            elif sum(labels.values()) == 1:
                disposition = "one_compatible_native_position"
            else:
                disposition = "multiple_compatible_native_positions"
            kinds = sorted({classification(name.partition(":")[2].strip()) for name in labels})
            physical[source, pred, disposition, "|".join(kinds) or "unknown"] += 1
            matching[source, "|".join(sorted(labels)) or "(unresolved)"] += 1
            for cutoff, table in ledgers.items():
                if o in table:
                    reading[cutoff, source, pred, table[o][1]] += 1
    checked(
        sum(physical.values()) == sum(matching.values()) == len(original), "population conservation"
    )
    return {
        "inventory_sha256": file_sha(inventory),
        "inputs": expected,
        "pilot": pilot,
        "eligible_originals": len(original),
        "alias_vocabulary": sorted(aliases),
        "membership": {name: len(table) for name, table in ledgers.items()},
        "physical": grouped(physical, ["source", "predicate", "route", "compound_class"]),
        "spelling_sets": grouped(matching, ["source", "compatible_native_names"]),
        "native_vocabulary": grouped(
            vocabulary, ["source", "literal_summary_name", "exact_target_alias"]
        ),
        "reviewed": grouped(reading, ["cutoff", "source", "predicate", "role"]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--pilot", type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = run(args.inventory, args.pilot)
    with args.output.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write("\n")
