"""Compare September release participant occurrences with two Rhea snapshots and native v142 RDF.

Read the pinned KGX members, producer, cached relations and direction tables. Save
one private occurrence-level provenance audit, without changing any assessment (2026-12-10).
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from kg_microbe_curation.identity import occurrence_id
from verify_native_local_assessment_delta_20261210 import publish

PILOT = 14374714
PILOT_SHA = "d00509afb88d80a09be1d85c9949cecad2dcfa1932dffadd1ff71c280cbd7af5"
EDGE_SOURCE = "infores:rhea"
PREDICATE = "biolink:has_input"


@dataclass(frozen=True)
class ParticipantSide:
    name: str
    predicate: str
    relation_id: str
    pilot: int
    pilot_sha: str
    total: int


INPUT = ParticipantSide("input", PREDICATE, "0002233", PILOT, PILOT_SHA, 90372)
OUTPUT = ParticipantSide("output", "biolink:has_output", "0002234", 14374711,
                         "f0ef0367d0e0e06c1a081d3a190ab5daede543ef37e603c9fdaad3a260b6e78b", 90372)
SIDES = {side.name: side for side in (INPUT, OUTPUT)}
NODES = "merged-kg_nodes.tsv"
NODE_SHA = "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"
PRODUCER_SHA = "98b035558877783702662ec8c0b87a0b406082bf3cd0db564b322b1a242ccab4"
PINS = {
    "141": {
        "directions": "0b62f0cd92991b89e7b6e05707e671e80787527c30192b3d44cf7fc05a5c748f",
        "relations": "4245c9f42c938fc60d2ee90066b7edaa2e919b7104eb0880e6eb1616cdb612d8",
    },
    "142": {
        "directions": "deae1911da372c70ee8fc97992809c7923e63b288a8702fc4396edcb2633fb04",
        "relations": "5a97d0df45a42b84f39bba1ad9b0b84518e9236a9eb8f40ca4436ab35f44d63e",
    },
}
RDF_SHA = "8ee48d7044cf3eef1001fa730dae2a491902ab25b259b519d6826796bb8acedf"
KG_MODULES = {
    "native_graph": "7cefbdcd2c549da4c06063408927c4d03152a4eae7a1dfdf95904e73dacc4e2a",
    "native_rdf": "05b0ca0ef3aa24e64f1112af22036bf1f283d6bd7feafb815a81b128a9f5cac9",
    "reaction_families": "dd68799fac0f47545d554e5ee3d989792db55ce3df943ead1b0f6c782be8f017",
}
DIRECT_HEADERS = ["RHEA_ID_MASTER", "RHEA_ID_LR", "RHEA_ID_RL", "RHEA_ID_BI"]


def release_edges(path, expected_count, pilot, side=INPUT):
    digest = hashlib.sha256()
    selected = []
    source_population = 0
    predicate = side.predicate.encode()
    with path.open("rb") as stream:
        header = next(stream)
        digest.update(header)
        core.require(header.split(b"\t")[:5] == [b"subject", b"predicate", b"object", b"relation",
                                                 b"primary_knowledge_source"], "Release layout changed")
        for n, raw in enumerate(stream, 1):
            digest.update(raw)
            if b"\tinfores:rhea\t" not in raw:
                continue
            s, p, o, r, source, _ = raw.split(b"\t", 5)
            if source != b"infores:rhea":
                continue
            source_population += 1
            if p == predicate and (not pilot or n == side.pilot):
                selected.append((n, (s.decode(), o.decode()), r.decode(), core.sha(raw)))
    core.require(n == expected_count and digest.hexdigest() == core.MEMBER_SHA and source_population == 196437,
                 "Frozen primary-source population differs")
    core.require(len(selected) == (1 if pilot else side.total), "Participant population differs")
    witness = [digest for n, _, _, digest in selected if n == side.pilot]
    core.require(witness == [side.pilot_sha], "Canary release identity differs")
    return selected


def node_rows(path, expected_count, wanted):
    encoded = {v.encode() for v in wanted}
    digest = hashlib.sha256()
    found = defaultdict(list)
    with path.open("rb") as stream:
        header = next(stream)
        digest.update(header)
        core.require(header.split(b"\t")[:3] == [b"id", b"category", b"name"], "Node layout differs")
        for n, raw in enumerate(stream, 1):
            digest.update(raw)
            identifier = raw.partition(b"\t")[0]
            if identifier in encoded:
                _, category, name, _ = raw.split(b"\t", 3)
                found[identifier.decode()].append((category.decode(), name.decode(), n, core.sha(raw)))
    core.require(n == expected_count and digest.hexdigest() == NODE_SHA, "Node authority differs")
    return found


def source_records(data, heading):
    reader = csv.reader(io.StringIO(data.decode()), delimiter="\t", quoting=csv.QUOTE_NONE)
    core.require(next(reader) == heading, "Unexpected source table")
    for n, row in enumerate(reader, 2):
        core.require(len(row) == len(heading), "Incomplete source row")
        yield n, row


def reference_cache(directory, version, selected, side=INPUT):
    pins = PINS[version]
    rel = gzip.decompress(core.pinned(directory / version / "cache/relations.tsv.gz", pins["relations"]))
    inputs = defaultdict(list)
    for line, (rid, ns, relation, target_ns, tid) in source_records(
            rel, ["rhea_id", "relation_ns", "relation_id", "target_ns", "target_id"]):
        key = ("RHEA:" + rid, target_ns.upper() + ":" + tid)
        if (ns, relation) == ("ro", side.relation_id) and (selected is None or key in selected):
            inputs[key].append(line)
    directions = {}
    data = core.pinned(directory / version / "rhea-directions.tsv", pins["directions"])
    for line, cells in source_records(data, DIRECT_HEADERS):
        for role, member in zip(("UN", "LR", "RL", "BI"), cells, strict=True):
            identifier = "RHEA:" + member
            core.require(member.isdecimal() and identifier not in directions, "Ambiguous direction membership")
            directions[identifier] = ["RHEA:" + cells[0], role, line]
    return inputs, directions


def producer_records(path, selected, side=INPUT):
    data = core.pinned(path, PRODUCER_SHA)
    entries = defaultdict(list)
    for n, row in enumerate(csv.DictReader(io.StringIO(data.decode()), delimiter="\t", quoting=csv.QUOTE_NONE), 2):
        key = row["subject"], row["object"]
        if row["predicate"] == side.predicate and row["primary_knowledge_source"] == EDGE_SOURCE:
            if selected is None or key in selected:
                entries[key].append([n, row["relation"]])
    return entries


def rdf_report(args, selected, side=INPUT):
    helper = Path(__file__).with_name("rhea_native_input_witnesses_20261210.py")
    command = [str(args.kg_python), str(helper), "--cache", str(args.cache / "142"), "--side", side.name]
    if selected is not None:
        command.extend(["--subject", selected[0]])
    env = os.environ | {"PYTHONPATH": str(args.kg_source.resolve(strict=True))}
    output = subprocess.run(command, check=True, stdout=subprocess.PIPE, env=env)
    result = json.loads(output.stdout)
    core.require(result["participant_side"] == side.name, "Native participant side differs")
    core.require(result["input_sha256"] == {"rhea.rdf.gz": RDF_SHA, "rhea-directions.tsv": PINS["142"]["directions"]},
                 "Native RDF authority differs")
    core.require(result["module_sha256"] == KG_MODULES, "Native reader source differs")
    native = {}
    for subject, chemical, master, direction, paths in result["rows"]:
        key = subject, chemical
        core.require(key not in native and direction in ("LR", "RL") and paths, "Ambiguous native key")
        if selected is None or key == selected:
            native[key] = (master, direction, paths)
    return native, result["reaction_labels"]


def order_comparison(released, supplier):
    """Compare first physical appearance on common keys, independently of membership."""
    common = set(released) & set(supplier)
    left = [key for key in released if key in common]
    right = [key for key in supplier if key in common]
    return {"common": len(common), "at_same_position": sum(a == b for a, b in zip(left, right, strict=True)),
            "release_only": len(set(released) - supplier.keys()), "supplier_only": len(supplier.keys() - set(released))}


def describe(keys, producer, caches, rdf, labels, nodes):
    counts = Counter(key for _, key, _, _ in keys)
    summary = {name: Counter() for name in ("rdf_route_sets", "rdf_direction", "rdf_witness_count",
               "endpoint_status", "subject_label", "direction_141_142", "producer_relation",
               "producer_row_count", "release_key_multiplicity", "release_relation", "pyobo_141_count",
               "pyobo_142_count")}
    rows = []
    for n, key, relation, digest in keys:
        s, o = key
        native = rdf.get(key)
        routes = sorted({path[0] for path in native[2]}) if native else []
        nodestatus = []
        for identifier, category in ((s, "biolink:MolecularActivity"), (o, "biolink:ChemicalEntity")):
            matches = nodes.get(identifier, [])
            if len(matches) != 1:
                nodestatus.append("missing" if not matches else "ambiguous")
            elif not matches[0][1]:
                nodestatus.append("empty_name")
            elif category not in matches[0][0].split("|"):
                nodestatus.append("category_differs")
            else:
                nodestatus.append("present")
        label = labels.get(s)
        label_match = (len(nodes.get(s, [])) == 1 and nodes[s][0][1] == label) if label is not None else None
        cache_evidence = {v: [inputs.get(key, []), directions.get(s)] for v, (inputs, directions) in caches.items()}
        for version in PINS:
            summary[f"pyobo_{version}_count"][str(len(cache_evidence[version][0]))] += 1
        a, b = (cache_evidence[v][1] for v in ("141", "142"))
        if native:
            core.require(b and tuple(b[:2]) == native[:2], "RDF and enrolled directions disagree")
        evidence = producer.get(key, [])
        summary["rdf_route_sets"]["+".join(routes) or "missing"] += 1
        summary["rdf_direction"][native[1] if native else "missing"] += 1
        summary["rdf_witness_count"][str(len(native[2]) if native else 0)] += 1
        summary["endpoint_status"]["/".join(nodestatus)] += 1
        summary["subject_label"][str(label_match)] += 1
        summary["direction_141_142"]["missing_141" if not a else "missing_142" if not b else
                                     "equal" if a[:2] == b[:2] else "changed"] += 1
        summary["producer_row_count"][str(len(evidence))] += 1
        summary["producer_relation"]["equal" if evidence and all(v[1] == relation for v in evidence)
                                     else "missing_or_different"] += 1
        summary["release_key_multiplicity"][str(counts[key])] += 1
        summary["release_relation"][relation] += 1
        oid = occurrence_id(manifest_sha256=core.MANIFEST, member=core.MEMBER, member_sha256=core.MEMBER_SHA,
                            row_number=n, row_sha256=digest)
        rows.append({"ordinal": n, "occurrence_id": oid, "row_sha256": digest, "subject": s, "object": o,
                     "relation": relation, "producer_rows": evidence, "pyobo": cache_evidence,
                     "rdf": native, "subject_name_matches_native_label": label_match, "endpoint_status": nodestatus})
    # JSON arrays round-trip consistently in the separately reopened pilot.
    return rows, summary


def product(keys, producer, caches, rdf, labels, nodes, pilot, side=INPUT):
    rows, summary = describe(keys, producer, caches, rdf, labels, nodes)
    orders = {key: None for _, key, _, _ in keys}
    comparisons = {name: order_comparison(orders, source) for name, source in
                   (("producer", producer), *((version, caches[version][0]) for version in PINS))}
    native = {"release_only": len(orders.keys() - rdf.keys()), "rdf_only": len(rdf.keys() - orders.keys())}
    return {"format": f"edgemech-rhea-{side.name}-chemistry/v1", "phase": "one" if pilot else "full",
              "selected_occurrences": len(keys), "distinct_keys": len(orders), "summary": summary,
              "native_set": native, "ordered_comparisons": comparisons,
              "authorities": {"release": core.MANIFEST, "edge_member": core.MEMBER_SHA, "node_member": NODE_SHA,
                              "producer": PRODUCER_SHA, "rdf": RDF_SHA, "cached_tables": PINS, "native_reader": KG_MODULES},
              "endpoint_rows": nodes, "rows": rows, "scientific_review_credit": 0}


def same_pilot(path, expected):
    encoded = (json.dumps(expected, indent=2, sort_keys=True) + "\n").encode()
    core.private_readback(path, encoded)
    return core.sha(encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", choices=SIDES, default="input")
    for flag in ("release", "producer-edges", "cache", "kg-python", "kg-source", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--one", type=int)
    group.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    side = SIDES[args.side]
    pilot = args.one is not None
    if pilot and args.one != side.pilot:
        parser.error("Selected original differs from the registered pilot for this side")
    manifest = json.loads(core.pinned(args.release / "manifest.json", core.MANIFEST))["members"]
    keys = release_edges(args.release / core.MEMBER, manifest[core.MEMBER]["rows"], pilot, side)
    [canary] = [key for n, key, _, _ in keys if n == side.pilot]
    selected = {canary} if pilot else None
    nodes = node_rows(args.release / NODES, manifest[NODES]["rows"], {i for _, key, _, _ in keys for i in key})
    producer = producer_records(args.producer_edges, selected, side)
    caches = {version: reference_cache(args.cache, version, selected, side) for version in PINS}
    rdf, labels = rdf_report(args, canary if pilot else None, side)
    report = product(keys, producer, caches, rdf, labels, nodes, pilot, side)
    if not pilot:
        expected = product([entry for entry in keys if entry[0] == side.pilot], {canary: producer[canary]},
                           {v: ({canary: inputs[canary]}, directions) for v, (inputs, directions) in caches.items()},
                           {canary: rdf[canary]}, labels, {k: nodes[k] for k in canary}, True, side)
        report["pilot_sha256"] = same_pilot(args.verified_pilot, expected)
    print(publish(args.release.resolve(), args.out.absolute(), report))


if __name__ == "__main__":
    main()
