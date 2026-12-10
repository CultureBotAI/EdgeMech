"""Inventory every eligible September assertion carrying RO:0002215 (2026-12-10).

Read the original edge/node members, frozen scope, Biolink schema and earlier
regional receipts. Write only aggregate counts and one authenticated control.
"""

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import audit_ammonification_relation_20261210 as ammon
import compare_signed_gram_models_20261210 as gram
from count_metatraits_accession_endpoints_20261209 import authenticated_json, require
from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import encoded, save_once

PILOT = 7869
PILOT_SHA = "43b963ac5ba2360a15e9e8f5b74ae928f41f57ac6ff448d628cb40111b821bc1"
PILOT_RECEIPT = "366c61ea83d6275377eaafff6aa2102f2940d7d9115289955353241d1c597cea"
REL = b"RO:0002215"
EDGE, NODE = ammon.EDGE, ammon.NODE
PRIORS = {
    "ammonification_667": "0342ca03b5e2fb51af44e79c747f4bedf67d20f78e8fa5b9cd16dd75f6b155a4",
    "bacdive_native_580": "924f6ecdd9df015e99f54b9df37133e9997ed3eab932a1754845c54dccac0d01",
    "signed_gram_638": "98b891789b0b58b6f9299c20489cd3824d6d11b2a0e321605c6a515342cffc76",
    "bacdive_cell_shape": "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514",
    "aerobic_593": "d174b79c246d276d43f45d97af185b7e44dff4671674670babadbd4c0fc283db",
}
EDGE_HEADER = [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"]
TAXON = re.compile(rb"NCBITaxon:[0-9]+")


def previous(a):
    expected = Counter()
    bacdive = authenticated_json(a.bacdive, PRIORS["bacdive_native_580"])
    for r in bacdive["relation_profiles"]:
        if r["population"] == "september_eligible" and r["relation"] == REL.decode():
            expected["bacdive_native_580", b"infores:bacdive", r["predicate"].encode()] += r[
                "occurrences"
            ]
    old = authenticated_json(a.ammonification, PRIORS["ammonification_667"])
    for r in old["groups"]:
        require(r["relation"] == REL.decode(), "Unexpected #667 qualifier")
        expected["ammonification_667", r["source"].encode(), r["predicate"].encode()] += r["count"]
    by_ordinal = defaultdict(list)

    def remember(row, n, name, source, pred):
        if row["relation"] == REL.decode():
            by_ordinal[n].append((name, row["row_sha256"], row["occurrence_id"]))
            expected[name, source.encode(), pred.encode()] += 1

    old = json.loads(gzip.decompress(gram.checked(a.gram, PRIORS["signed_gram_638"])))
    for row in old["occurrences"]:
        remember(
            row,
            row["ordinal"],
            "signed_gram_638",
            row["primary_knowledge_source"],
            row["predicate"],
        )
    del old
    for line in gram.checked(a.shape, PRIORS["bacdive_cell_shape"]).splitlines():
        row = json.loads(line)
        remember(
            row, row["row_number"], "bacdive_cell_shape", "infores:bacdive", "biolink:has_phenotype"
        )
    aerobic = authenticated_json(a.aerobic, PRIORS["aerobic_593"])
    require(
        aerobic["cohort"]
        == {
            "primary_knowledge_source": "infores:metatraits",
            "subject": "NCBITaxon:[0-9]+",
            "predicate": "METPO:2000102",
            "object": "METPO:1000602",
            "column": "has_percentage",
        },
        "Unexpected #593 selection",
    )
    return by_ordinal, expected


def model_classes(model):
    classes = model["classes"]
    curies = defaultdict(list)
    for name, entry in classes.items():
        curie = entry.get(
            "class_uri",
            "biolink:"
            + "".join(
                w[0].upper() + w[1:] for w in name.replace(",", "").replace("_", " ").split()
            ),
        )
        routes, seen = set(), set()
        pending = [(name, False)]
        while pending:
            current, used_mixin = pending.pop()
            if (current, used_mixin) in seen:
                continue
            seen.add((current, used_mixin))
            if current == "occurrent":
                routes.add(
                    "literal" if name == current else ("via_mixin" if used_mixin else "is_a")
                )
                continue
            parent = classes[current].get("is_a")
            if parent:
                pending.append((parent, used_mixin))
            pending.extend((m, True) for m in classes[current].get("mixins", ()))
        curies[curie].append((tuple(sorted(routes)), bool(entry.get("mixin"))))
    # Biolink 4.4.2 has both KnowledgeGraph and "knowledge graph". Treat
    # non-unique schema CURIEs as unresolved even if their ranges agree.
    return {curie: rows[0] for curie, rows in curies.items() if len(rows) == 1}


def classify(node_profiles, classes):
    """Keep each released category string. Only one physical node can resolve a target."""
    if len(node_profiles) != 1:
        return ("missing" if not node_profiles else "multiple", "unknown", (), False, False, False)
    labels = node_profiles[0].split("|")
    recognized = [classes[c] for c in labels if c in classes]
    routes = tuple(sorted({route for routes, _ in recognized for route in routes}))
    has_unknown = len(recognized) != len(labels)
    status = "pass" if routes else ("unknown" if has_unknown else "fail")
    return ("unique", status, routes, has_unknown, any(m for _, m in recognized), len(labels) > 1)


def original_id(n, raw, members):
    return occurrence_id(
        manifest_sha256=gram.MANIFEST,
        member=EDGE,
        member_sha256=members[EDGE]["sha256"],
        row_number=n,
        row_sha256=gram.sha(raw),
    )


def selection(directory, members, mask, full, known, single=None):
    groups = Counter()
    excluded = Counter()
    pilot = None
    ordinal, row_pin = single if single is not None else (PILOT, PILOT_SHA)
    for n, raw in gram.member_rows(directory, EDGE, members[EDGE], EDGE_HEADER):
        if (not full and n != ordinal) or b"\tRO:0002215\t" not in raw:
            continue
        s, p, o, relation, src, _ = raw.split(b"\t", 5)
        if relation != REL:
            continue
        if not mask[n - 1]:
            excluded[src, p] += 1
            continue
        previous_names = []
        if p in ammon.WIRE:
            previous_names.append("ammonification_667")
        if src == b"infores:bacdive" and p.startswith((b"METPO:", b"MICRO:")):
            previous_names.append("bacdive_native_580")
        if (
            src == b"infores:metatraits"
            and p == b"METPO:2000102"
            and o == b"METPO:1000602"
            and TAXON.fullmatch(s)
        ):
            previous_names.append("aerobic_593")
        for name, digest, ident in known.get(n, ()):
            require(
                gram.sha(raw) == digest and original_id(n, raw, members) == ident,
                "Prior original differs",
            )
            previous_names.append(name)
        groups[src, p, o, tuple(sorted(previous_names))] += 1
        if n == ordinal:
            require(gram.sha(raw) == row_pin, "Different selected original bytes")
            pilot = {
                "ordinal": n,
                "occurrence_id": original_id(n, raw, members),
                "row_sha256": gram.sha(raw),
                "physical_line": n + 1,
                "source": src.decode(),
                "predicate": p.decode(),
                "relation": relation.decode(),
                "subject": s.decode(),
                "object": o.decode(),
                "prior_scopes": sorted(previous_names),
            }
    require(pilot is not None, "Eligible pilot absent")
    return groups, excluded, pilot


def nodes_for(directory, members, keys, pilot):
    wanted = {k[2] for k in keys}
    control_ids = {pilot["subject"].encode(), pilot["object"].encode()}
    profiles, controls = defaultdict(list), defaultdict(list)
    for n, raw in gram.member_rows(directory, NODE, members[NODE], [b"id", b"category", b"name"]):
        key, rest = raw.split(b"\t", 1)
        if key in wanted or key in control_ids:
            category, label, _ = rest.split(b"\t", 2)
            if key in wanted:
                profiles[key].append(category.decode())
            if key in control_ids:
                controls[key.decode()].append(
                    {
                        "ordinal": n,
                        "category": category.decode(),
                        "name": label.decode(),
                        "row_sha256": gram.sha(raw),
                    }
                )
    return {obj: tuple(rows) for obj, rows in profiles.items()}, controls


def summarize(groups, excluded, profiles, classes, control, pins, expected=None):
    grouped, prior_counts, partitions, totals = Counter(), Counter(), Counter(), Counter()
    resolutions = Counter()
    features = dict.fromkeys(
        (
            "unique_node_with_multiple_labels",
            "unique_node_with_unknown_or_blank_label",
            "unique_node_with_explicit_mixin_label",
            "pass_via_mixin_only",
            "pass_with_literal_occurrent_label",
            "pass_with_is_a_path",
            "pass_including_any_mixin_path",
        ),
        0,
    )
    cached = {}
    unique_outcomes = Counter()
    for obj in {k[2] for k in groups}:
        raw = profiles.get(obj, ())
        if raw not in cached:
            cached[raw] = classify(raw, classes)
        unique_outcomes[cached[raw][1]] += 1
    for (src, pred, obj, names), count in groups.items():
        raw = profiles.get(obj, ())
        resolution, result, routes, unknown, explicit_mixin, multi = cached[raw]
        features["unique_node_with_multiple_labels"] += count * multi
        features["unique_node_with_unknown_or_blank_label"] += count * unknown
        features["unique_node_with_explicit_mixin_label"] += count * explicit_mixin
        features["pass_via_mixin_only"] += count * (routes == ("via_mixin",))
        features["pass_with_literal_occurrent_label"] += count * ("literal" in routes)
        features["pass_with_is_a_path"] += count * ("is_a" in routes)
        features["pass_including_any_mixin_path"] += count * ("via_mixin" in routes)
        grouped[
            src.decode(),
            pred.decode(),
            raw,
            resolution,
            result,
            routes,
            unknown,
            explicit_mixin,
            multi,
        ] += count
        for name in names:
            prior_counts[name, src, pred] += count
        resolutions[resolution] += count
        partitions[names, result] += count
        totals[result] += count
    if expected is not None:
        require(
            Counter({k: v for k, v in prior_counts.items() if k[0] != "aerobic_593"}) == expected,
            "Prior physical population does not reconcile",
        )
    keys = (
        "source",
        "native_predicate",
        "raw_object_category_cells",
        "node_resolution",
        "range",
        "matching_routes",
        "has_unknown_or_empty_category",
        "has_explicit_mixin_category",
        "multiple_category_labels",
    )
    distinct = sorted({names for names, _ in partitions})
    return {
        "format": "edgemech-capable-relation-ranges/v1",
        "sources": pins,
        "canary": control,
        "selector": {
            "column": "relation",
            "literal": REL.decode(),
            "biolink_version": "4.4.2",
            "slot": "capable of",
            "range": "occurrent",
            "range_is_mixin": True,
        },
        "eligible_occurrences": sum(totals.values()),
        "excluded_occurrences": sum(excluded.values()),
        "excluded_by_source_and_predicate": [
            {"source": s.decode(), "native_predicate": p.decode(), "count": n}
            for (s, p), n in sorted(excluded.items())
        ],
        "range_outcomes": {k: totals[k] for k in ("pass", "fail", "unknown")},
        "object_node_resolution": {k: resolutions[k] for k in ("unique", "multiple", "missing")},
        "occurrence_features": features,
        "distinct_objects_by_range": {k: unique_outcomes[k] for k in ("pass", "fail", "unknown")},
        "inclusive_prior_intersections": {
            k: sum(v for (name, _, _), v in prior_counts.items() if name == k) for k in PRIORS
        },
        "disjoint_prior_partitions": [
            {
                "prior_scopes": names,
                "range_outcomes": {k: partitions[names, k] for k in ("pass", "fail", "unknown")},
            }
            for names in distinct
        ],
        "groups": [dict(zip(keys, k, strict=True), count=v) for k, v in sorted(grouped.items())],
        "scientific_assessments_added": 0,
        "formal_credits_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "kg",
        "release-base",
        "scope",
        "bacdive",
        "ammonification",
        "gram",
        "shape",
        "aerobic",
        "out",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-canary", type=Path)
    parser.add_argument("--single-ordinal", type=int)
    parser.add_argument("--row-sha256")
    a = parser.parse_args()
    require((a.single_ordinal is None) == (a.row_sha256 is None), "Supply ordinal and its physical row digest")
    require(a.single_ordinal is None or not a.verified_canary, "Full comparison uses the enrolled pilot")
    directory = a.kg / "data/merged/20260929"
    manifest = authenticated_json(directory / "manifest.json", gram.MANIFEST)
    members = manifest["members"]
    mask = ammon.enrolled(a.scope, members)
    model, _ = gram.model_inputs(a.kg, a.release_base, manifest["provenance"]["repository_schema"])
    slot = model["slots"]["capable of"]
    require(
        REL.decode() in slot["exact_mappings"]
        and slot["range"] == "occurrent"
        and model["classes"]["occurrent"]["mixin"],
        "Wrong projected range",
    )
    classes = model_classes(model)
    known, expected = previous(a)
    pins = {
        "manifest": gram.MANIFEST,
        "edges": members[EDGE]["sha256"],
        "nodes": members[NODE]["sha256"],
        "scope": SCOPE,
        "scope_replay": SCOPE_REPLAY,
        "schema": manifest["provenance"]["repository_schema"],
        "prior_receipts": PRIORS,
    }
    prior = gram.checked(a.verified_canary, PILOT_RECEIPT) if a.verified_canary else None
    single = (a.single_ordinal, a.row_sha256) if a.single_ordinal is not None else None
    groups, excluded, pilot = selection(directory, members, mask, prior is not None, known, single)
    profiles, controls = nodes_for(directory, members, groups, pilot)
    require(
        all(len(controls[pilot[side]]) == 1 for side in ("subject", "object")),
        "Pilot endpoints not unique",
    )
    pilot["endpoints"] = {side: controls[pilot[side]][0] for side in ("subject", "object")}
    single = Counter(
        {
            (
                pilot["source"].encode(),
                pilot["predicate"].encode(),
                pilot["object"].encode(),
                tuple(pilot["prior_scopes"]),
            ): 1
        }
    )
    first = encoded(summarize(single, {}, profiles, classes, pilot, pins))
    if prior is None:
        result = first
    else:
        require(prior == first, "Wrong complete earlier canary")
        result = encoded(summarize(groups, excluded, profiles, classes, pilot, pins, expected))
    save_once(a.out, result)
    require(a.out.read_bytes() == result, "Saved result differs")
    print(gram.sha(result), sum(groups.values()))


if __name__ == "__main__":
    main()
