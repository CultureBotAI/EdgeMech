"""Index source positions and bibliographic identifiers for the September residual routes.

For the Task104 provenance inventory, read frozen release/producer/raw data once
per command. Write private per-predicate positions and one census/key readback.
A population run requires the saved complete METPO:2000013 pilot. 2026-12-11.
"""

import argparse
import gzip
import json
import os
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path

from bacdive_activity_field_citations_20261211 import (
    KIT,
    PINS,
    SECTION,
    emit_record,
    record_citations,
    scan_families,
)
from bacdive_direct_field_population_20261211 import encode, load_catalogue, protected
from bacdive_fermentation_citation_sources_20261211 import (
    PANEL_RELATION,
    relation_selectors,
    source_fields,
)
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import candidates
from bacdive_signed_utilization_sources_20261211 import BLOCK, KIND, RELATION, SIGN, compare_prior
from check_bacdive_2000003_sources_20261211 import FILES, read, triples
from compare_bacdive_2000002_coverage_20261211 import key, raw_counts
from verify_activity_field_sources_20261211 import verify
from verify_bacdive_citation_sidecars_20261208 import iter_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

BASE = "bacdive-2000003-source-references-20261211/"
ROUTES = "841fcf7e1aa63b61078b2910ec376d28d8c7394bca19cef9cbf85d51efb5ba96"
PREVIOUS = "636e9527286c3bf40e9178995ca7f71395fc25a61079bbaab73fc9885773bab5"
PILOT = "METPO:2000013"
MIXED = {"METPO:2000011", "METPO:2000012"}


def name(pred):
    return pred.split(":")[1] + ".jsonl.gz"


def mixed_witnesses(record, block, row, target, predicate, selectors, kits, witnesses):
    """Independently reopen both archived route kinds for each mixed predicate."""
    relation = row["producer_relation"]
    if relation in witnesses or len(row["producer"]) != 1 or len(row["candidates"]) != 1:
        return
    candidate, = row["candidates"]
    group, idx, position = candidate["position"]
    field, parent = list(block.items())[group]
    if relation == PANEL_RELATION:
        require(idx is None and candidate["source"] == "panel", "Wrong panel parent type")
        label, observed = list(parent.items())[position]
        kit = kits[field]
        sign = {"+": "positive", "-": "negative"}[observed]
        well, = [w for w in kit["wells"] if w.get("name") == label and w.get("type", [])[:1] == ["chemical"]]
        require(kit["metpo_predicates"][sign]["id"] == predicate and target in well["chebi_id"],
                "Raw panel position differs from archived mapping")
    else:
        require(field == BLOCK and candidate["source"] == "entry", "Wrong entry parent type")
        item = parent if idx is None else parent[idx]
        require(list(item)[position] == SIGN and (item[KIND], item[SIGN]) in selectors
                and "CHEBI:" + str(item["Chebi-ID"]) == target, "Raw entry position differs")
    witnesses[relation] = dict(ordinal=row["ordinal"], occurrence_id=row["occurrence_id"],
                               row_sha256=row["row_sha256"], producer=row["producer"],
                               raw_record_index=record["record_index"], position=candidate["position"],
                               source=candidate["source"], reference_bindings=candidate["reference_bindings"])


def generate(root, kg, stage, routes):
    selectors = {pred: relation_selectors(root, kg, predicate=pred, panel_count=route["panel_definitions"])
                 for pred, route in routes.items()}
    relations = {p: ({RELATION, PANEL_RELATION} if v["panel_occurrences"] else {RELATION})
                 for p, v in routes.items()}
    kits = {kit["kit_name"]: kit for kit in json.loads(checked_file(
        kg / "data/raw/assay_kits_simple.json", KIT))["api_kits"] if kit.get("kit_name")}
    measured = {p: Counter() for p in routes}
    witness = defaultdict(dict)
    with ExitStack() as stack:
        db = sqlite3.connect(stage / "work.sqlite")
        cat = sqlite3.connect(":memory:")
        stack.callback(db.close)
        stack.callback(cat.close)
        outputs = {}
        for pred in routes:
            file = stack.enter_context((stage / name(pred)).open("wb"))
            outputs[pred] = stack.enter_context(gzip.GzipFile(filename="", mode="wb", fileobj=file,
                                                               compresslevel=6, mtime=0))
        scan_families(root, kg, db, relations)
        actual = {(p, rel): n for p, rel, n in db.execute(
            "SELECT predicate,relation,COUNT(*) FROM released GROUP BY predicate,relation")}
        expected = {(p, rel): r[k] for p, r in routes.items()
                    for rel, k in ((RELATION, "entry_occurrences"), (PANEL_RELATION, "panel_occurrences")) if r[k]}
        require(actual == expected, "Measured physical populations differ from the frozen inventory")
        load_catalogue(root, cat)
        pending = {x[0] for x in db.execute("SELECT DISTINCT bid FROM released")}
        for idx, raw in iter_records(kg / "data/raw/bacdive_strains.json"):
            bid = raw["General"]["BacDive-ID"]
            if bid not in pending:
                continue
            pending.remove(bid)
            rows = defaultdict(list)
            for pred, *row in db.execute(
                "SELECT predicate,n,target,hash,pin,changed,relation FROM released WHERE bid=? ORDER BY n", (bid,)
            ):
                rows[pred].append(row)
            citations = record_citations(raw, idx, cat)
            for pred, inputs in rows.items():
                entries, panels = selectors[pred]
                record = emit_record(db, cat, raw, idx, bid, entries, panels, measured[pred],
                                     field_reader=source_fields, relations=relations[pred], ordered_rows=inputs,
                                     citation_index=citations)
                if pred in MIXED and len(witness[pred]) < 2:
                    for row, source in zip(record["originals"], inputs, strict=True):
                        mixed_witnesses(record, raw[SECTION], row, source[1], pred, entries, kits, witness[pred])
                outputs[pred].write(encode(record))
        require(not pending, "Missing selected raw record")
    for pred in MIXED & routes.keys():
        require(witness[pred].keys() == relations[pred], "Both individual mixed-route controls required")
    return measured, witness


def summarize(path, pred, controls, census, seen):
    pin = digest(path.read_bytes())
    check = verify(path, pin, {})
    measured = Counter()
    reached, qualified, possible = set(), set(), set()
    reviewed = []
    read_controls = []
    with gzip.open(path, "rt") as stream:
        for line in stream:
            record = json.loads(line)
            for row in record["originals"]:
                n = row["ordinal"]
                require(n not in seen, "Duplicate or cross-predicate ordinal")
                seen.add(n)
                route = "entry" if row["producer_relation"] == RELATION else "panel"
                require(all(v["source"] == route for v in row["candidates"]),
                        "Attribution crossed producer relations")
                direct, common, any_keys = candidates(row)
                qualified.update(direct | common)
                possible.update(any_keys)
                bucket = ("unique_doi" if direct else "shared_doi" if common else
                          "alternative_only_doi" if any_keys else "no_typed_doi")
                measured[bucket] += 1
                resolved = not row["source_class"].startswith("unresolved")
                if resolved:
                    require(row["candidates"] and len(row["producer"]) == 1, "Missing physical witness")
                    reached.add(n)
                if n in controls:
                    compare_prior(row, controls[n], record["record_index"])
                    read_controls.append(n)
                if n in census:
                    identity = key(row)
                    require(identity == census[n], "Different census identity for the same ordinal")
                    reviewed.append(dict(ordinal=n, occurrence_id=identity[1], row_sha256=identity[2],
                                         resolved_position=resolved))
    require(set(read_controls) == set(controls), "Dated physical control missing")
    return dict(predicate=pred, lookup_sha256=pin, verification=check, classes=measured, mapped=len(reached),
                unresolved=check["counts"]["originals"]-len(reached), reviewed=reviewed,
                controls=sorted(read_controls), qualified=sorted(qualified), possible=sorted(possible))


def run(args):
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    inv = json.loads(checked_file(args.root / BASE / "route-inventory.json", ROUTES))
    routes = {r["predicate"]: r for r in inv["rows"] if r["residual"]}
    prior = json.loads(checked_file(args.root / BASE / "verified/verification.json", PREVIOUS))["coverage"]
    census = {int(t[0]): t for t in triples(args.root, "census", 728)}
    primary = triples(args.root, "primary", 259)
    old_mapped = triples(args.root, "mapped", 206) | {key(r) for r in prior["reviewed"]}
    require(len(old_mapped) == 207 and old_mapped <= primary <= set(census.values()), "Wrong census baseline")
    controls = defaultdict(dict)
    for row in json.loads(read(args.root, "previous_controls"))["rows"]:
        controls[row["predicate"]][row["ordinal"]] = row
    if args.verified_pilot:
        before = protected(args.out / "pilot.json")
        require(digest(before) == args.verified_pilot, "Wrong saved complete-predicate pilot")
        pilot_report = json.loads(before)
        check = protected(args.out / name(PILOT))
        require(digest(check) == pilot_report["families"][PILOT]["lookup_sha256"], "Saved pilot bytes differ")
    else:
        routes = {PILOT: routes[PILOT]}
    with tempfile.TemporaryDirectory(dir=args.out) as temp:
        stage = Path(temp)
        counts, witnesses = generate(args.root, args.kg, stage, routes)
        results, seen = {}, set()
        q, p = set(prior["union_qualified"]), set(prior["union_possible"])
        reviewed, newly_covered = [], 0
        for pred, route in routes.items():
            result = summarize(stage / name(pred), pred, controls[pred], census, seen)
            size = route["entry_occurrences"] + route["panel_occurrences"]
            require(counts[pred]["originals"] == result["verification"]["counts"]["originals"] == size,
                    "Reopened per-predicate count differs")
            require(len(result["controls"]) == route["retained_single_entry_controls"], "Prior controls differ")
            result["mixed_route_witnesses"] = witnesses.get(pred, {})
            results[pred] = result
            q.update(result["qualified"])
            p.update(result["possible"])
            newly_covered += result["mapped"]
            reviewed.extend(result["reviewed"])
        if args.verified_pilot:
            require(protected(args.out / name(PILOT)) == (stage / name(PILOT)).read_bytes()
                    and results[PILOT] == pilot_report["families"][PILOT], "Full run changed the complete pilot")
        hits = {key(row) for row in reviewed if row["resolved_position"]}
        require(hits <= primary and len(seen) == sum(routes[p]["entry_occurrences"] + routes[p]["panel_occurrences"]
                for p in routes), "Unexpected cohort or census scope")
        groups = dict(combined_qualified=q, combined_possible=p, newly_qualified=q-set(prior["union_qualified"]),
                      newly_possible=p-set(prior["union_possible"]))
        combined = prior["physical"]["combined"] + newly_covered
        report = dict(inputs=dict(PINS, **{BASE + "route-inventory.json": ROUTES,
                                         BASE + "verified/verification.json": PREVIOUS},
                                  **{FILES[k][0]: FILES[k][1] for k in ("previous_controls", "raw", "mapped",
                                                                        "census", "primary")}),
                      families=results, enrolled=len(seen), mapped=newly_covered, combined_physical=combined,
                      physical_remaining=prior["physical"]["eligible"]-combined,
                      combined_census_mapped=len(old_mapped | hits), reviewed=reviewed,
                      qualified_added=sorted(groups["newly_qualified"]), possible_added=sorted(groups["newly_possible"]),
                      union_qualified=sorted(q), union_possible=sorted(p), raw_positions=raw_counts(args.root, groups),
                      pilot_sha256=args.verified_pilot, scientific_assessments_added=0)
        for pred in routes:
            publish(args.out / name(pred), (stage / name(pred)).read_bytes(), allow_identical=True)
        data = encode(report)
        target = args.out / ("full.json" if args.verified_pilot else "pilot.json")
        publish(target, data, allow_identical=True)
        checked_file(target, digest(data))
        print(target.name, len(routes), len(seen), digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name_ in ("root", "kg", "out"):
        parser.add_argument("--" + name_, required=True, type=Path)
    parser.add_argument("--verified-pilot")
    os.umask(0o077)
    run(parser.parse_args())
