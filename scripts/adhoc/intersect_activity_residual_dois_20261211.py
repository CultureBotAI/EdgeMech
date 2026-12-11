"""Measure 42 residual DOI keys against #850, with a separate earlier 142-original cohort.

Inputs and outputs are private files below the frozen evidence root. December 11, 2026.
"""
import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, require

PINS = {
    "residual-42-field-overlap-20261211/per-key.tsv":
        "61428986f0c029a749c4a3b69dcf8d5f54c6a2885ea75aa32ba11046becbe765",
    "residual-42-field-overlap-20261211/occurrence-identities.tsv":
        "187c5c4d3ed6e8283d55b2b77e5543d973abd1e8c7d632444004f1f0159931c6",
    "residual-42-activity-overlap-20261211/pilot.json":
        "87bd11d3b438ab1f798472f96603b2e5b4823a317316147d26a38721177ef265",
    "bacdive-activity-field-citations-20261211/verified/originals.jsonl.gz":
        "b585dff865c1aedda2f8e872ed2560d3391dc0a3b66fb577ad6fe9882b5f5c20",
}
KEYS, PRIOR, CONTROL, LOOKUP = PINS
ROLES = ("reference_doi", "bibliography_doi", "record_doi")


def record_keys(items, keys):
    roles = {role: set() for role in ROLES}
    for item in items.values():
        roles[item["role"]].update(d[2] for d in item["dois"] if d[2] in keys)
    return roles


def field_matches(row, items, keys):
    matches = {}
    for candidate in row["candidates"]:
        for key in keys.intersection(candidate["doi"]):
            refs = [binding["candidate_items"][0] for binding in candidate["reference_bindings"]
                    if len(binding["candidate_items"]) == 1]
            pointers = sorted({p for p in refs if any(
                d[2] == key for d in items.get(p, {}).get("dois", []))})
            require(pointers and all(items[p]["role"] == "reference_doi" for p in pointers),
                    "Field DOI lacks its own reference item")
            matches.setdefault(key, []).append(dict(source=candidate["source"],
                                                   position=candidate["position"], items=pointers))
    return matches


def measure(blob, roles_by_key, prior, control, full):
    keys = set(roles_by_key) if full else {control["key"]}
    columns = [*ROLES, *(role + "_without_field" for role in ROLES), "record_only",
               "any_candidate", "unique_candidate", "multiple_any", "multiple_all", "multiple_some"]
    counts = {key: dict.fromkeys(columns, 0) for key in keys}
    totals = Counter()
    positives = []
    control_hit = None
    with gzip.GzipFile(fileobj=io.BytesIO(blob), mode="rb") as stream:
        for line in stream:
            record = json.loads(line)
            if not full and record["record_index"] != control["record_index"]:
                continue
            items = record["citation_items"]
            roles = record_keys(items, keys)
            present = set.union(*roles.values())
            for row in record["originals"]:
                n = row["ordinal"]
                if not full and n != control["ordinal"]:
                    continue
                totals["originals_checked"] += 1
                if not present:  # #850 binds all field DOI keys through these same-record items.
                    continue
                hits = field_matches(row, items, present)
                nparents = len(row["candidates"])
                require(nparents > 0, "Missing candidate on the frozen activity lookup")
                for key in present:
                    for role in ROLES:
                        if key in roles[role]:
                            counts[key][role] += 1
                            counts[key][role + "_without_field"] += key not in hits
                    if key not in hits:
                        counts[key]["record_only"] += 1
                        continue
                    c = counts[key]
                    c["any_candidate"] += 1
                    c["unique_candidate"] += nparents == 1
                    c["multiple_any"] += nparents > 1
                    c["multiple_all"] += nparents > 1 and len(hits[key]) == nparents
                    c["multiple_some"] += nparents > 1 and len(hits[key]) < nparents
                totals["with_any_record_role"] += 1
                if not hits:
                    totals["record_only_no_field_key"] += 1
                    continue
                totals["unique_candidate" if nparents == 1 else "multiple_any"] += 1
                if nparents > 1:
                    totals["multiple_with_common_key"] += any(len(x) == nparents for x in hits.values())
                identity = (row["occurrence_id"], row["row_sha256"])
                if n in prior:
                    require(identity == prior[n], "Overlapping ordinal has conflicting identity")
                    totals["overlap_with_prior"] += 1
                hit = dict(ordinal=n, occurrence_id=identity[0], row_sha256=identity[1],
                           record_index=record["record_index"], source_class=row["source_class"],
                           candidate_count=nparents, matches=hits)
                positives.append(hit)
                if n == control["ordinal"]:
                    control_hit = dict(hit, matches={control["key"]: hits[control["key"]]})
            if not full:
                break
    require(control_hit and control_hit["row_sha256"] == control["row_sha256"]
            and control_hit["occurrence_id"] == control["occurrence_id"]
            and any(p["source"] == control["source"] and p["position"] == control["position"]
                    and p["items"] == control["reference_bindings"][0]["candidate_items"]
                    for p in control_hit["matches"][control["key"]]), "Pilot field differs")
    require(totals["originals_checked"] == (841227 if full else 1), "Incomplete occurrence input")
    require(len({x["ordinal"] for x in positives}) == len(positives), "Repeated matching ordinal")
    totals["any_field_candidate"] = len(positives)
    totals["overlap_with_prior"] += 0
    totals["union_with_prior_142"] = len(prior) + len(positives) - totals["overlap_with_prior"]
    return dict(inputs=PINS, totals=dict(totals), control=control_hit,
                per_key={k: dict(resource_role=roles_by_key[k], **counts[k]) for k in sorted(keys)},
                originals=sorted(positives, key=lambda row: row["ordinal"]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--full", action="store_true")
    a = p.parse_args()
    a.out.mkdir(mode=0o700, exist_ok=True)
    saved = protected(a.out / "one.json") if a.full else None
    inputs = {k: checked_file(a.root / k, v) for k, v in PINS.items()}
    roles = {r["doi"]: r["resource_role"] for r in csv.DictReader(
        inputs[KEYS].decode().splitlines(), delimiter="\t")}
    prior = {int(n): (uid, pin) for n, uid, pin in csv.reader(inputs[PRIOR].decode().splitlines(),
                                                             delimiter="\t")}
    require(len(roles) == 42 and len(prior) == 142, "Wrong enrolled DOI or original count")
    control = json.loads(inputs[CONTROL])
    pilot = measure(inputs[LOOKUP], roles, prior, control, False)
    if a.full:
        require(saved == encode(pilot), "Saved single-field pilot differs")
        result = measure(inputs[LOOKUP], roles, prior, control, True)
        require(result["control"] == pilot["control"], "Pilot changed during expansion")
        publish(a.out / "full.json", encode(result), allow_identical=True)
    else:
        publish(a.out / "one.json", encode(pilot), allow_identical=True)


if __name__ == "__main__":
    main()
