"""Inventory prospective September citation routes for the Task104 source lookup, 2026-12-11.

Read frozen mapping definitions, retained release counts and earlier control
identities. Write a private predicate inventory. No release or raw-record scan.
"""

import argparse
import csv
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_activity_field_citations_20261211 import KIT, PINS, historical_selectors
from bacdive_direct_field_population_20261211 import encode
from bacdive_fermentation_citation_sources_20261211 import PANEL_RELATION
from bacdive_private_report_20261210 import publish
from bacdive_signed_utilization_sources_20261211 import RELATION, entry_selectors
from check_bacdive_2000003_sources_20261211 import FILES, PREDICATE, read
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PROFILE = "bacdive-relation-release-20261210/full.json"
PROFILE_SHA = "924f6ecdd9df015e99f54b9df37133e9997ed3eab932a1754845c54dccac0d01"
PREDECESSOR = "METPO:2000002"


def inventory(root, kg):
    historical_selectors(root, kg)
    kits = json.loads(checked_file(kg / "data/raw/assay_kits_simple.json", KIT))["api_kits"]
    panels = defaultdict(set)
    for kit in kits:
        if any(w.get("type", [])[:1] == ["chemical"] and w.get("chebi_id") and w.get("name")
               for w in kit.get("wells", [])):
            for sign in ("positive", "negative"):
                term = kit.get("metpo_predicates", {}).get(sign, {}).get("id")
                if term:
                    panels[term].add(kit["kit_name"])
    profile = json.loads(checked_file(root / PROFILE, PROFILE_SHA))
    require(profile["september_edge_sha256"] == PINS["release_member"]
            and profile["september_manifest_sha256"] == PINS["release_manifest"]
            and profile["scope_manifest_sha256"] == PINS["selected_scope"], "Different release or scope")
    counts = defaultdict(dict)
    for row in profile["relation_profiles"]:
        if row["population"] == "september_eligible":
            group = counts[row["predicate"]]
            require(row["relation"] not in group, "Duplicate September relation summary")
            group[row["relation"]] = row["occurrences"]
    earlier = json.loads(read(root, "previous_controls"))["rows"]
    controls = Counter(r["predicate"] for r in earlier if len(r["producer_rows"]) == len(r["raw_items"]) == 1
                       and not r["raw_items"][0]["ambiguous_or_missing_reference"])
    old = json.loads(read(root, "prior_union"))
    require(old["physical"]["resulting_total"] == 3740016, "Wrong cumulative baseline")
    rows = []
    for row in csv.DictReader(read(root, "predicates").decode().splitlines(), delimiter="\t"):
        pred = row["predicate"]
        relations = counts.get(pred, {})
        if RELATION not in relations or not relations.keys() <= {RELATION, PANEL_RELATION}:
            continue
        require(sum(relations.values()) == int(row["eligible_primary_bacdive"]),
                "September predicate counts disagree")
        if not entry_selectors(kg / "data/raw", pred):
            continue
        require(bool(relations.get(PANEL_RELATION)) == bool(panels.get(pred)), "Panel route mismatch")
        covered = int(row["mapped_through_898"])
        if pred in (PREDICATE, PREDECESSOR):
            covered = sum(relations.values())
        require(covered in (0, sum(relations.values())), "Partial historical population map")
        rows.append(dict(predicate=pred, entry_occurrences=relations[RELATION],
                         panel_occurrences=relations.get(PANEL_RELATION, 0), panel_definitions=len(panels[pred]),
                         retained_single_entry_controls=controls[pred], residual=not covered))
    residual = [r for r in rows if r["residual"]]
    return dict(provenance=dict(PINS, **{PROFILE: PROFILE_SHA},
                                **{FILES[k][0]: FILES[k][1] for k in ("previous_controls", "predicates", "prior_union")}),
                scope="mapping and existing aggregate inventories only",
                residual_predicates=len(residual),
                residual_occurrences=sum(r["entry_occurrences"] + r["panel_occurrences"] for r in residual),
                rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    data = encode(inventory(args.root, args.kg))
    publish(args.out, data)
    checked_file(args.out, digest(data))
    print(digest(data))
