"""Audit ordinary MetaTraits negative acid-formation edges, 2026-12-13.

Read pinned release/supplier TSVs, release nodes and plain native JSONL from a
local manifest. Emit aggregate counts only. See the adjacent audit note for the
manifest fields, control coordinates and interpretation.
"""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

SOURCE = "infores:metatraits"
PREDICATE = "METPO:2000028"
SHARED = (
    "subject", "predicate", "object", "relation", "primary_knowledge_source",
    "knowledge_level", "agent_type", "has_percentage", "original_object",
    "original_subject", "publications", "unit", "value",
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pinned_lines(root, pin):
    digest = hashlib.sha256()
    with (root / pin["path"]).open("rb") as stream:
        for line in stream:
            digest.update(line)
            yield line
    require(digest.hexdigest() == pin["sha256"], "File digest mismatch")


def header(lines, required):
    names = next(lines).decode().rstrip("\r\n").split("\t")
    require(len(names) == len(set(names)) and set(required) <= set(names), "Invalid TSV header")
    return names


def project_edges(root, pin, controls, *, supplier, pilot):
    lines = pinned_lines(root, pin)
    names = header(lines, SHARED)
    if supplier:
        require(set(names) == set(SHARED), "Unexpected supplier columns")
    indices = [names.index(name) for name in SHARED]
    selected = {}
    population = Counter()
    release_relations = Counter()
    # Predicate can be the first or last column. This cheap prefilter is
    # followed by an exact check of the field identified by its header.
    token = PREDICATE.encode()
    for number, raw in enumerate(lines, start=2 if supplier else 1):
        wanted = number in controls
        if (pilot and not wanted) or (not wanted and token not in raw):
            continue
        fields = raw.decode().rstrip("\r\n").split("\t")
        require(len(fields) == len(names), "Malformed edge row")
        row = tuple(fields[i] for i in indices)
        if not supplier and row[1] == PREDICATE:
            release_relations[(row[4], row[3])] += 1
        if wanted:
            require(row[1] == PREDICATE and row[4] == SOURCE, "Control outside group")
            if not supplier:
                require(hashlib.sha256(raw).hexdigest() == controls[number]["row_sha256"],
                        "Control release identity mismatch")
            selected[number] = row
        if row[1] == PREDICATE and row[4] == SOURCE:
            population[row] += 1
    require(selected.keys() == controls.keys(), "Missing physical control")
    return population, selected, release_relations


def check_native(root, manifest, controls, release, supplier):
    needed = set()
    by_line = defaultdict(list)
    for c in controls:
        row = release[c["ordinal"]]
        require(row == supplier[c["supplier_line"]], "Control supplier row differs")
        needed.update((row[0], row[2]))
        by_line[c["native_line"]].append((c, row))

    lines = pinned_lines(root, manifest["nodes"])
    names = header(lines, ("id", "name"))
    id_col, name_col = names.index("id"), names.index("name")
    labels = {}
    for raw in lines:
        parts = raw.decode().rstrip("\r\n").split("\t")
        if parts[id_col] in needed:
            require(parts[id_col] not in labels and parts[name_col], "Invalid control node")
            labels[parts[id_col]] = parts[name_col]
    require(labels.keys() == needed, "Missing control node")

    checked = 0
    minority = 0
    for n, raw in enumerate(pinned_lines(root, manifest["native"]), start=1):
        if n not in by_line:
            continue
        record = json.loads(raw, parse_float=Decimal)
        for control, row in by_line[n]:
            item = record["summaries"][control["summary_index"]]
            require(record["tax_name"] == labels[row[0]], "Native taxon differs")
            require(item["name"] == "builds acid from: " + labels[row[2]], "Native trait differs")
            pct = item["percentages"]
            true = Decimal(pct.get("true", 0))
            false = Decimal(pct["false"])
            label = re.fullmatch(r"false: \((\d+(?:\.\d+)?)%\)", item["majority_label"])
            require(item["is_discrete"] is True and set(pct) <= {"false", "true"}
                    and label and Decimal(label[1]) == false
                    and false > true >= 0 and true + false == 100
                    and true == Decimal(row[7]), "Native control sign or percentage differs")
            require(item["num_observations"] == control["observations"]
                    and item["unique_databases"] == control["databases"]
                    and true * item["num_observations"] == 100 * control["positive_observations"],
                    "Native control counts differ")
            checked += 1
            minority += true > 0
    require(checked == len(controls), "Missing native control")
    return {"verified": checked, "with_minority_positive_percentage": minority}


def audit(manifest_path, pilot=False):
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    root = manifest_path.parent
    controls = manifest["controls"]
    require(controls, "At least one native control is required")
    for field in ("ordinal", "supplier_line", "native_line", "summary_index"):
        minimum = {"ordinal": 1, "supplier_line": 2, "native_line": 1, "summary_index": 0}[field]
        require(all(type(c[field]) is int and c[field] >= minimum for c in controls),
                "Invalid control coordinate")
    for c in controls:
        require(all(type(c[field]) is int for field in ("observations", "databases",
                                                       "positive_observations"))
                and 0 < c["databases"] <= c["observations"]
                and 0 <= c["positive_observations"] <= c["observations"],
                "Invalid native control counts")
    for keys in (("ordinal",), ("supplier_line",), ("native_line", "summary_index")):
        require(len({tuple(c[k] for k in keys) for c in controls}) == len(controls),
                "Repeated control coordinate")
    if pilot:
        controls = controls[:1]
    rows, release, by_source = project_edges(root, manifest["release"],
                                             {c["ordinal"]: c for c in controls},
                                             supplier=False, pilot=pilot)
    supplied, supplier, _ = project_edges(root, manifest["supplier"],
                                          {c["supplier_line"]: c for c in controls},
                                          supplier=True, pilot=pilot)
    require(rows == supplied, "Release and supplier multisets differ")
    native = check_native(root, manifest, controls, release, supplier)
    relations = Counter()
    percentages = Counter()
    publications = 0
    digest = hashlib.sha256()
    # Match LC_ALL=C sort of the headerless common-column TSV, retaining repeats.
    for data, row, count in sorted(("\t".join(r).encode() + b"\n", r, n) for r, n in rows.items()):
        digest.update(data * count)
        pct = Decimal(row[7])
        require(pct.is_finite() and 0 <= pct <= 100, "Invalid positive percentage")
        relations[row[3]] += count
        percentages["zero" if pct == 0 else "nonzero"] += count
        publications += count if row[10] else 0
    if not pilot:
        require(digest.hexdigest() == manifest["shared_sha256"], "Full group digest mismatch")
    return {"mode": "pilot" if pilot else "full", "source": SOURCE, "predicate": PREDICATE,
            "physical_rows": rows.total(), "distinct_subjects": len({r[0] for r in rows}),
            "distinct_objects": len({r[2] for r in rows}), "relation_counts": dict(relations),
            "zero_positive_percentage": percentages["zero"],
            "nonzero_positive_percentage": percentages["nonzero"],
            "nonempty_publications": publications, "native_controls": native,
            "released_predicate_by_source_relation": [
                {"source": s, "relation": r, "physical_rows": n}
                for (s, r), n in sorted(by_source.items())
            ],
            "shared_multiset_sha256": digest.hexdigest(),
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "input_sha256": {k: manifest[k]["sha256"] for k in ("release", "supplier", "nodes", "native")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true", help="Audit the first listed control only")
    args = parser.parse_args()
    result = audit(args.manifest, args.pilot)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
