"""Compare signed September Gram endpoints with two model authorities (EdgeMech #607, 2026-12-10).

Inputs: original KG TSVs, local frozen model and policy, #607 count and #613 ledger.
Output: private reproducible structural observations. No new individual judgments.
"""

import argparse
import ast
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from count_bacdive_gram_oppositions_20261210 import PREDICATE, SOURCE, STRAIN, private_read, sha
from count_metatraits_accession_endpoints_20261209 import authenticated_json, require
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import encoded, save_once

MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
COHORT = "a04c34c7abbe272d2009830ddf9c8a146a68e674d45e5755b18bcda8fdd08e7d"
LEDGER = "3f34a34490475e40a6c62938330e4bcfcb3d86c95ad801fab6a199f415514125"
METPO = "fbef7ad9b436b28c59d142876eac3d98ffcf1777edab33a67e35fabd841d391a"
CHECKER = "d128d8446c46dc7177cc038e130ca1807ef9618a62c04d45425da224ce287961"
POLICY = "8e7d6548e9b43db1ed16b72ee5d4f58e8f5d98dc26a467edca061fa4a56ad044"
SIGNED = {"METPO:1000698": "positive", "METPO:1000699": "negative"}
FIVE = {3436123, 4391460, 4407370, 4442240, 6946173}
CANARY = 3436123


def checked(path, digest):
    data = path.read_bytes()
    require(sha(data) == digest, f"Wrong source: {path.name}")
    return data


def member_rows(directory, name, meta, prefix):
    """Authenticate the header and every physical byte consumed, without reopening the member."""
    digest = hashlib.sha256()
    size = 0
    count = 0
    with (directory / name).open("rb") as f:
        header = f.readline()
        require(header.rstrip(b"\r\n").split(b"\t")[:len(prefix)] == prefix, "Unexpected columns")
        size += len(header)
        digest.update(header)
        for count, raw in enumerate(f, 1):
            digest.update(raw)
            size += len(raw)
            yield count, raw
    require((digest.hexdigest(), size, count) == (meta["sha256"], meta["bytes"], meta["rows"]),
            f"Changed original member: {name}")


def model_inputs(kg, base, schema):
    fingerprint = hashlib.sha256()
    for name in ("biolink-model.yaml", "attributes.yaml", "predicate_mapping.yaml"):
        rel = f"data/raw/{name}"
        data = (kg / rel).read_bytes()
        fingerprint.update(rel.encode() + b"\0" + hashlib.sha256(data).digest() + b"\0")
        if name == "biolink-model.yaml":
            model = yaml.safe_load(data)
    require(fingerprint.hexdigest() == schema["digest"] and model["version"] == schema["version"] == "4.4.2",
            "Wrong September schema")
    policy_file = base / "docs/SEMANTIC_MODEL_DECISIONS_20260914.md"
    checked(policy_file, POLICY)
    checker = base / ".claude/skills/kg-model-review/kg_model_review.py"
    source = ast.parse(checked(checker, CHECKER))
    # Execute only the pinned, dependency-free project predicate. Importing the full
    # module would initialize unrelated model toolkits and inspect the local installation.
    [function] = [n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "_class_level_house_reason"]
    namespace = {}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(checker), "exec"), namespace)
    return model, namespace[function.name]


def lineage(items, term):
    seen = set()
    pending = [term]
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(items[node].get("mixins") or [])
            if items[node].get("is_a"):
                pending.append(items[node]["is_a"])
    return seen


def type_fit(categories, types, expected):
    if any(expected in types.get(c, ()) for c in categories):
        return "pass"
    if not categories or any(c not in types for c in categories):
        return "unknown"
    return "fail"


def classify(edge, nodes, types, slot, house):
    cats = []
    for side in ("subject", "object"):
        rows = nodes.get(edge[side], [])
        cats.append(rows[0]["categories"] if len(rows) == 1 else [])
    result = {}
    for side, expected, actual in zip(("subject", "object"), (slot["domain"], slot["range"]), cats, strict=True):
        strict = type_fit(actual, types, expected)
        # The rule needs both actual endpoint rows: an unidentified input cannot
        # establish that the documented class-level allowance applies.
        if strict == "pass":
            project = "strict"
        elif all(cats) and house(edge, side, *cats):
            project = "house"
        elif any(not cs or any(c not in types for c in cs) for cs in cats):
            project = "unknown"
        else:
            project = "outside"
        result[side] = {"strict": strict, "project": project}
    return result


def term_paths(kg):
    [graph] = json.loads(checked(kg / "data/raw/metpo.json", METPO))["graphs"]
    prefix = "https://w3id.org/metpo/"
    entries = {n["id"]: n for n in graph["nodes"]}
    parents = defaultdict(list)
    for e in graph["edges"]:
        if e["pred"] == "is_a":
            parents[e["sub"]].append(e["obj"])

    def paths(key, path):
        require(key not in path, "Cyclic METPO is_a")
        extended = [*path, key]
        if not parents[key]:
            return [extended]
        return [p for parent in sorted(parents[key]) for p in paths(parent, extended)]

    def named(key):
        node = entries[key]
        return {"id": key.replace(prefix, "METPO:"), "label": node["lbl"], "type": node["type"]}

    return {"version": graph["meta"]["version"], "biological_process": named(prefix + "1000630"),
            "asserted_paths": {curie: [[named(i) for i in p] for p in paths(curie.replace("METPO:", prefix), [])]
                               for curie in SIGNED}}


def read_release(kg, manifest, chosen, full):
    directory = kg / "data/merged/20260929"
    members = manifest["members"]
    member = "merged-kg_edges.tsv"
    edges = []
    for ordinal, raw in member_rows(directory, member, members[member],
                                   [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"]):
        comparison = ordinal in chosen
        if not comparison and (not full or b"\tbiolink:has_phenotype\tMETPO:100069" not in raw):
            continue
        sub, pred, obj, rel, src, _ = raw.split(b"\t", 5)
        subject, target = sub.decode(), obj.decode()
        in_cohort = pred == PREDICATE and src == SOURCE and target in SIGNED and bool(STRAIN.fullmatch(sub))
        if comparison or in_cohort:
            require(pred == PREDICATE and src == SOURCE, "Comparison outside BacDive phenotype producer")
            row_sha = sha(raw)
            urn = occurrence_id(manifest_sha256=MANIFEST, member=member, member_sha256=members[member]["sha256"],
                                row_number=ordinal, row_sha256=row_sha)
            if comparison:
                require((urn, row_sha) == (chosen[ordinal]["occurrence_id"], chosen[ordinal]["row_sha256"]),
                        "Comparison identity differs from ledger")
            edges.append({"ordinal": ordinal, "row_sha256": row_sha, "occurrence_id": urn, "subject": subject,
                          "predicate": pred.decode(), "object": target, "relation": rel.decode(), "signed": in_cohort})
    require({e["ordinal"] for e in edges} >= set(chosen), "Missing selected comparison occurrence")
    return edges, endpoint_rows(directory, members, edges)


def endpoint_rows(directory, members, edges):
    wanted = {e[side].encode() for e in edges for side in ("subject", "object")}
    nodes = defaultdict(list)
    name = "merged-kg_nodes.tsv"
    for n, raw in member_rows(directory, name, members[name], [b"id", b"category", b"name"]):
        key, rest = raw.split(b"\t", 1)
        if key in wanted:
            category, label, _ = rest.decode().split("\t", 2)
            nodes[key.decode()].append({"node_ordinal": n, "row_sha256": sha(raw), "name": label,
                                        "categories": category.split("|") if category else []})
    return nodes


def biolink_types(model):
    classes = model["classes"]
    return {"biolink:" + "".join(word.capitalize() for word in term.split()): lineage(classes, term)
            for term in classes}


def report(edges, nodes, chosen, model, house, terms, pins):
    types = biolink_types(model)
    slot = model["slots"]["has phenotype"]
    assessments, outcomes, counts, subjects = {}, {}, Counter(), set()
    for e in edges:
        result = classify(e, nodes, types, slot, house)
        key = "|".join(result[side][mode] for mode in ("strict", "project") for side in ("subject", "object"))
        outcomes[key] = result
        e["model_result"] = key
        if e["signed"]:
            subjects.add(e["subject"])
            counts[(SIGNED[e["object"]], key, e["relation"])] += 1
        if e["ordinal"] in chosen:
            version = chosen[e["ordinal"]]["versions"][-1]
            assessments[e["ordinal"]] = {"assessment_sha256": version["sha256"], "categories": version["categories"],
                                         "in_signed_population": e["signed"], "model_result": key}
    ids = {e[side] for e in edges for side in ("subject", "object")}
    return {"inputs": pins, "slot": {k: slot[k] for k in ("domain", "range", "is_a", "exact_mappings")},
            "metpo": terms, "model_results": outcomes, "signed_occurrences": sum(counts.values()),
            "signed_distinct_subjects": len(subjects),
            "signed_counts": [{"polarity": sign, "model_result": key, "released_relation": rel, "count": count}
                              for (sign, key, rel), count in sorted(counts.items())],
            "nodes": {i: nodes.get(i, []) for i in sorted(ids)}, "occurrences": edges, "authored_comparison": assessments,
            "individual_assessments_added": 0, "calibration_admissions_added": 0, "production_admissions_added": 0}


def packed(result):
    return gzip.compress(encoded(result), compresslevel=6, mtime=0)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "release-base", "cohort", "ledger", "output"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--verified-canary", type=Path)
    a = p.parse_args()
    full = a.verified_canary is not None
    manifest = authenticated_json(a.kg / "data/merged/20260929/manifest.json", MANIFEST)
    cohort = authenticated_json(a.cohort, COHORT)
    ledger = authenticated_json(a.ledger, LEDGER)
    rows = {r["ordinal"]: r for r in ledger["rows"] if r["ordinal"] in (FIVE if full else {CANARY})}
    require(len(rows) == (5 if full else 1), "Missing authored comparison row")
    model, house = model_inputs(a.kg, a.release_base, manifest["provenance"]["repository_schema"])
    terms = term_paths(a.kg)
    pins = {"release_manifest": MANIFEST, "cohort": COHORT, "ledger": LEDGER, "metpo": METPO, "checker": CHECKER,
            "policy": POLICY, "repository_schema": manifest["provenance"]["repository_schema"], "members": manifest["members"]}
    edges, nodes = read_release(a.kg, manifest, rows, full)
    canary_edges = [e for e in edges if e["ordinal"] == CANARY]
    canary = report(canary_edges, nodes, {CANARY: rows[CANARY]}, model, house, terms, pins)
    require(canary["signed_occurrences"] == 1, "Canary outside signed population")
    if full:
        require(private_read(a.verified_canary) == packed(canary), "Verified one-original readback differs")
        result = report(edges, nodes, rows, model, house, terms, pins)
        profiles = cohort["profiles"].values()
        for sign in SIGNED.values():
            measured = sum(r["count"] for r in result["signed_counts"] if r["polarity"] == sign)
            require(measured == sum(p[sign + "_rows"] for p in profiles), f"Changed {sign} denominator")
        require(result["signed_distinct_subjects"] == sum(p["subjects"] for p in profiles), "Different subject count")
    else:
        result = canary
    data = packed(result)
    save_once(a.output, data)
    require(private_read(a.output) == data, "Private readback differs")
    print(sha(data), result["signed_occurrences"], result["signed_counts"])


if __name__ == "__main__":
    main()
