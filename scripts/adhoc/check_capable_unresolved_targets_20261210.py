"""Trace the three unresolved #669 object IDs to frozen graph and mapping evidence.

Reads the September release members, original ontology mask, source mappings and
ENVO, 2026-12-10. Outputs aggregate endpoint counts with no organism roster.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

import audit_ammonification_relation_20261210 as ammon
import compare_signed_gram_models_20261210 as gram
from audit_capable_relation_ranges_20261210 import EDGE_HEADER, REL
from count_metatraits_accession_endpoints_20261209 import authenticated_json, require
from prepare_bacdive_citation_20261208 import encoded, save_once

PRIOR = "ed32acc8229ecd25c18be0ec81c1ebed1e51152ce242469c947fef9448c04bfb"
PILOT = "0702817c9433b83fbe7b63620b34d9b7a2d826772fc0be4dc67bd4d46e2af991"
ENVO = "d676aae57774fee7f8818130c47e098367e6a5d8540a8c69d150b6575a3aebee"
PLASTIC = "ENVO:06105101"
GROWTH = "biolink:GrowthMedium"
MATERIAL = "biolink:EnvironmentalMaterial|biolink:OntologyClass"
TARGETS = {PLASTIC: MATERIAL, "kgmicrobe.medium:blood_agar": GROWTH,
           "kgmicrobe.medium:macconkey_agar": GROWTH}
MAPS = {"phenotype_mappings.tsv": "360cf010dea614151ffa52f56c1f5396d2cbf096d5fc465715b80dd0bbea25c0",
        "special_chemical_mappings.tsv": "1e6648b8489c758099c7bbb8afa4a8990cdcaa4e2bbf6296026a08884d3f4e7a"}


def mapping_rows(base, targets):
    found = {}
    for filename, pin in MAPS.items():
        data = gram.checked(base / "mappings/canonical" / filename, pin)
        for line_no, row in enumerate(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"), 2):
            key = row["object_id"]
            if key in targets:
                require(key not in found, "Multiple mapping authorities for target")
                found[key] = {"file": filename, "file_sha256": pin, "line": line_no,
                              **{name: row[name] for name in ("object_id", "object_label", "subject_label", "predicate_id")}}
    require(set(found) == set(targets), "A source mapping is absent")
    return found


def envo_path(raw):
    [graph] = json.loads(gram.checked(raw, ENVO))["graphs"]
    prefix = "http://purl.obolibrary.org/obo/"
    path = ["ENVO_06105101", "ENVO_00010483", "BFO_0000040"]
    nodes = {n["id"]: n for n in graph["nodes"]}
    edges = {(e["sub"], e["obj"]) for e in graph["edges"] if e["pred"] == "is_a"}
    require(all((prefix + a, prefix + b) in edges for a, b in zip(path, path[1:])), "Missing ENVO material path")
    return {"version": graph["meta"]["version"], "sha256": ENVO,
            "is_a": [{"id": key.replace("_", ":"), "label": nodes[prefix + key]["lbl"]} for key in path]}


def reconcile(groups, prior, targets):
    expected = Counter({(g["source"], g["native_predicate"], g["raw_object_category_cells"][0]): g["count"]
                        for g in prior["groups"] if g["range"] == "unknown"
                        and g["raw_object_category_cells"][0] in set(targets.values())})
    projected = Counter()
    for (target, source, predicate), n in groups.items():
        projected[source, predicate, targets[target]] += n
    require(projected == expected, "Exact endpoint counts differ from #669 unresolved categories")


def run(args):
    previous = authenticated_json(args.canary, PILOT) if args.canary else None
    directory = args.kg / "data/merged/20260929"
    manifest = authenticated_json(directory / "manifest.json", gram.MANIFEST)
    members = manifest["members"]
    mask = ammon.enrolled(args.scope, members)
    prior = authenticated_json(args.prior, PRIOR)
    targets = TARGETS if args.canary else {PLASTIC: MATERIAL}
    names = {k.encode() for k in targets}
    nodes = {}
    for n, raw in gram.member_rows(directory, ammon.NODE, members[ammon.NODE], [b"id", b"category", b"name"]):
        key, _, rest = raw.partition(b"\t")
        if key in names:
            target = key.decode()
            category, label, _, _, providers, *_ = rest.decode().rstrip("\r\n").split("\t")
            require(category == targets[target] and target not in nodes, "Multiple or different endpoint")
            nodes[target] = {"node_data_ordinal": n, "node_row_sha256": hashlib.sha256(raw).hexdigest(),
                             "raw_category": category, "label": label, "provided_by": providers}
    require(nodes.keys() == targets.keys(), "Missing enrolled endpoint")
    counts = Counter()
    excluded = Counter()
    control = None
    for n, raw in gram.member_rows(directory, ammon.EDGE, members[ammon.EDGE], EDGE_HEADER):
        if b"\tRO:0002215\t" not in raw:
            continue
        _, predicate, obj, relation, source, _ = raw.split(b"\t", 5)
        if obj not in names or relation != REL:
            continue
        group = obj.decode(), source.decode(), predicate.decode()
        if not mask[n - 1]:
            excluded[group] += 1
            continue
        counts[group] += 1
        if obj == PLASTIC.encode() and control is None:
            control = {"ordinal": n, "row_sha256": hashlib.sha256(raw).hexdigest(),
                       "object": group[0], "source": group[1], "native_predicate": group[2]}
    require(control is not None, "Missing eligible environmental control")
    reconcile(counts, prior, targets)
    maps = mapping_rows(args.base, targets)
    result = {"prior_sha256": PRIOR, "member_sha256": {n: members[n]["sha256"] for n in (ammon.EDGE, ammon.NODE)},
              "strict_selected_biolink_range": "UNKNOWN", "control": control, "envo": envo_path(args.kg / "data/raw/envo.json"),
              "targets": {k: {**v, "mapping": maps[k]} for k, v in sorted(nodes.items())},
              "eligible_counts": [{"object": t, "source": s, "native_predicate": p, "count": n}
                                  for (t, s, p), n in sorted(counts.items())],
              "excluded_occurrences": sum(excluded.values()), "eligible_occurrences": sum(counts.values()),
              "scientific_assessments_added": 0}
    if previous is not None:
        pilot_groups = [g for g in result["eligible_counts"] if g["object"] == PLASTIC]
        require(previous == {**result, "targets": {PLASTIC: result["targets"][PLASTIC]},
                             "eligible_counts": pilot_groups, "eligible_occurrences": sum(g["count"] for g in pilot_groups),
                             "excluded_occurrences": sum(n for (k, _, _), n in excluded.items() if k == PLASTIC)},
                "The saved one-target control differs from its complete projection")
    save_once(args.output, encoded(result))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("kg", "base", "scope", "prior", "output"):
        cli.add_argument("--" + key, type=Path, required=True)
    cli.add_argument("--canary", type=Path)
    run(cli.parse_args())
