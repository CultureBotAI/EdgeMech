"""Update the frozen literal DOI ledger with Task103 and the 89,290-row family.

Read only dated M1 source metadata; write a private single-key pilot followed by
the complete typed-mention ledger. EdgeMech citation accounting, 2026-12-11.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from reconcile_literal_bacdive_keys_20261211 import (
    ADDITION,
    AUTHORED,
    INPUTS,
    MANIFEST,
    PILOT,
    ROSTER,
    encode,
    packed,
    protected,
    publish,
    read,
    require,
    tsv,
    typed_counts,
)

PREV = (
    "bacdive-literal-source-ledger-230-20261211/full.json.gz",
    "b398303e30341b3f1af826a2d0b7f72a98567a7b03ec3c5a4f3c502e5587a6f8",
)
FAMILY = (
    "bacdive-2000002-source-references-20261211/verified/verification.json",
    "298f7d6c30fbdff5e601cbb946775ff5e32dc5ad02a25924f7c8f9481d7ca1df",
)
NEW = (
    "task103-citation-attachment-236-20261211/direct-additions.tsv",
    "422fa7dde7488fc75df7cee21aaf4454e72e4f8781b1ce5a113ece2e21c7da3a",
)
AUTH = (
    "task103-citation-attachment-236-20261211/case-index-236.tsv",
    "f8c2d66859a324d283a179a309b0777f01987e9cac20bbd01ddfd702441a7874",
)
CENSUS = (
    "task103-census-236-20261211/handoff/exact-727.tsv",
    "f0417cc74a085f2fd5054f03c808cb6c90a35d2dc89d12a4c6b80a27d240e353",
)
MEMBER = (
    "bacdive-2000002-source-references-20261211/verified/originals.jsonl.gz",
    "3ec7a902bc2feeec9ffafb57d3c0101d394e6873db40799cf58852565aa41c6b",
)
LEVELS = ("direct", "common", "possible")
EDITABLE = {"partition", "field_map_status", "strongest_field_status", "case_direct_ordinals"}


def bindings(root):
    authored = {
        (r["ordinal"], r["occurrence_id"], r["row_sha256"])
        for r in csv.DictReader(io.StringIO(read(root, AUTH).decode()), delimiter="\t")
    }
    census = tsv(root, CENSUS)
    require(
        len(census) == 727
        and len(authored) == 236
        and {tuple(r[:3]) for r in census if r[3] in {"authored", "authored_and_historical"}}
        == authored,
        "Different authored or physical census",
    )
    old, new = defaultdict(list), defaultdict(list)
    legacy, prior_addition = tsv(root, AUTHORED), tsv(root, ADDITION)
    old_rows = legacy + prior_addition
    additions = tsv(root, NEW)
    for rows, dest, width in ((legacy, old, 15), (prior_addition, old, 9), (additions, new, 9)):
        for r in rows:
            require(
                len(r) == width and tuple(r[:3]) in authored and r[7],
                "Invalid physical case binding",
            )
            dest[r[7]].append(int(r[0]))
    total = old_rows + additions
    require(
        len({tuple(r[:9]) for r in total}) == len(total)
        and (
            len(old_rows),
            len(additions),
            len(total),
            len({r[0] for r in total}),
            len(set(old) | set(new)),
        )
        == (134, 3, 137, 135, 37),
        "Different case-direct scope",
    )
    return old, new


def family(root):
    doc = json.loads(read(root, FAMILY))
    require(
        doc["predicate"] == "METPO:2000002"
        and doc["counts"]["originals"] == 89290
        and doc["lookup_sha256"] == MEMBER[1],
        "Different family release",
    )
    read(root, MEMBER)
    result = {k: set(doc[k + "_doi_keys"]) for k in LEVELS}
    require(
        all(len(result[k]) == len(doc[k + "_doi_keys"]) for k in LEVELS)
        and result["direct"] | result["common"] <= result["possible"],
        "Invalid family inclusion",
    )
    return result


def update(old, typed, native, before, extra):
    require(
        old["typed_mentions"] == typed and old["case_direct_ordinals"] == sorted(before),
        "Predecessor and source counts differ",
    )
    row = dict(old)
    row["family_2000002_roles"] = [level for level in LEVELS if old["doi"] in native[level]]
    case = sorted([*before, *extra])
    mapped = old["field_map_status"]
    if old["doi"] in native["direct"] or old["doi"] in native["common"]:
        mapped = "qualified"
    elif mapped == "unmapped" and old["doi"] in native["possible"]:
        mapped = "alternative_only"
    strongest = "qualified" if case else mapped
    if strongest != "unmapped":
        require(
            old["source_availability"] != "dataset_registration", "Unexpected field-to-dataset link"
        )
        row["partition"] = "mapped_or_case_linked"
    row.update(field_map_status=mapped, strongest_field_status=strongest, case_direct_ordinals=case)
    require(
        all(row[key] == val for key, val in old.items() if key not in EDITABLE),
        "Immutable original fields changed",
    )
    return row


def run(root, out, verified):
    prev = json.loads(gzip.decompress(read(root, PREV)))
    require(prev["inputs"] == INPUTS, "Different predecessor evidence")
    native = family(root)
    before, extra = bindings(root)
    counts = typed_counts(root, verified is None)
    rows = prev["rows"]
    by_key = {r["doi"]: r for r in rows}

    def row(key):
        return update(by_key[key], counts[key], native, before.get(key, []), extra.get(key, []))

    pilot = row(PILOT)
    require(
        prev["pilot"] == by_key[PILOT]
        and prev["pilot"]["field_map_status"] == "unmapped"
        and pilot["field_map_status"] == "qualified"
        and pilot["case_direct_ordinals"] == [6916286, 6916392, 6916420, 6916438, 6916447]
        and pilot["family_2000002_roles"] == ["direct", "possible"]
        and pilot["typed_mentions"] == {"reference_doi": 1},
        "Lewin direct pilot differs",
    )
    if verified is None:
        data = encode(pilot)
    else:
        require(protected(verified) == encode(pilot), "Saved real pilot differs")
        roster = gzip.decompress(read(root, ROSTER)).decode().splitlines()
        require(
            len(roster) == len(rows) == len(by_key) == 84671
            and list(by_key) == roster
            and set(roster) == set(counts)
            and (native["possible"] | set(before) | set(extra)) <= set(by_key),
            "Literal roster differs",
        )
        updated = [row(key) for key in roster]
        totals = Counter()
        partitions = defaultdict(Counter)
        availability = defaultdict(Counter)
        change = Counter()
        for r, old in zip(updated, rows, strict=True):
            n = sum(r["typed_mentions"].values())
            totals.update(r["typed_mentions"])
            p = partitions[r["partition"]]
            p.update(
                {
                    "keys": 1,
                    "raw_mentions": n,
                    r["strongest_field_status"]: 1,
                    r["source_availability"]: 1,
                }
            )
            availability[r["source_availability"]].update({"keys": 1, "raw_mentions": n})
            for key in EDITABLE:
                change[key] += r[key] != old[key]
        manifest = json.loads(read(root, MANIFEST))["mentions"]
        require(
            totals == prev["raw_mention_counts"] == manifest["role_counts"]
            and sum(totals.values()) == manifest["rows"] == 231355
            and availability == prev["source_availability"],
            "Raw mentions or measured-text accounting differs",
        )
        result = dict(
            inputs=dict([PREV, FAMILY, MEMBER, NEW, AUTH, CENSUS]),
            predecessor_inputs=INPUTS,
            pilot=pilot,
            literal_keys=len(rows),
            authored_originals=236,
            physical_census=727,
            direct_bindings={"originals": 135, "bindings": 137, "literal_keys": 37},
            raw_mention_counts=totals,
            partition=partitions,
            source_availability=availability,
            changed_existing_columns=change,
            immutable_predecessor_fields=sorted(set(prev["pilot"]) - EDITABLE),
            rows=updated,
            new_assessments=0,
        )
        data = packed(encode(result), 6)
    publish(out, data, allow_identical=True)
    require(protected(out) == data, "Published ledger differs")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument("--pilot", action="store_true")
    m.add_argument("--verified-pilot", type=Path)
    args = p.parse_args()
    run(args.root, args.out, args.verified_pilot)
