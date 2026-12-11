"""Measure v4 external citation overlap on the earlier MicrobeDecoder record index.

EdgeMech #321, 2026-12-11. Read pinned bibliographic item tables and administrative
record IDs. Emit aggregate counts and a single matched-record control. No trait
values, per-original DOI associations or release-field assignments are emitted.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

from index_microbedecoder_attribute_citations_20261211 import require
from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

V4 = "portable-bacdive-openalex-doi-20261211/"
POP = "microbedecoder-attribute-citation-index-20261211/verified/full/"
SOURCES = {
    POP + "summary.json": "28efb40b22bc95b7f86cb9592417045c8384449a0292cb46907ce80280f29d0f",
    POP + "external-record-dois.tsv.gz": "cff4e50eb19fadd95161e2b162f2fe8a35c8775be7a23b416ae48aa304bbea79",
    POP + "originals.tsv.gz": "e76394a49c570a3355b2ca11ff0023aae8427af600e238cbf34d1155d8e99c5b",
    V4 + "doi-lookup-v4.tsv.gz": "b0bdcefc8efd25a7a264204905bc07f091e402882d2c4efce67389445921fe77",
    V4 + "item-attributions-v4.tsv.gz": "b28f40a18223e0cbe8b6c345bdc3dbfbbc470a78df3d4c589959db9a9b90474b",
    "pmid-only-item-source-crosswalk-20261211/full.json.gz":
        "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7",
    "native-noid-citation-title-inventory-20261211/singleton-full.json":
        "43342a2d8124d2af90b5fb18d460eb13de13c1fc693139afde08088ac98c667a",
    "microbedecoder-attribute-roster-overlap-20261211/external-keys.txt":
        "cd570b3b6de8163d8db178506eb8a35fdfd11d93bf9add371fcfe4e9b5941192",
}


class Item(NamedTuple):
    bacdive_id: int
    index: int
    pointer: str
    doi: str
    role: str
    route: str


def rows(blob):
    return csv.DictReader(io.StringIO(gzip.decompress(blob).decode()), delimiter="\t")


def attribution_items(table, residual, crosswalk, titles):
    old, title_items, expected = {}, [], Counter()
    for row in rows(table):
        uid, doi = row["external_pmid"], row["doi"]
        for role, column in (("reference", "pmid_only_numbered_reference_items"),
                             ("bibliography", "pmid_only_bibliography_items")):
            n = int(row[column])
            if n:
                require(uid.isdecimal() and old.setdefault(uid, doi) == doi, "Ambiguous earlier PMID")
                expected[uid, role] += n
        if int(row["numbered_title_items"]):
            ptr = row["numbered_title_pointer"]
            raw = titles["details"][ptr]
            require(int(row["numbered_title_items"]) == 1 and ptr == raw["item"]
                    and str(raw["reference_number"]) == row["numbered_title_reference_id"],
                    "Different numbered title item")
            title_items.append(Item(raw["record_id"], raw["record_index"], ptr, doi, "reference", "numbered_title"))
    later = {r["item_pointer"]: r for r in rows(residual) if r["v4_confirmed_doi"]}
    found, items = Counter(), list(title_items)
    for row in crosswalk["rows"]:
        uid, ptr, role = row["pmid"], row["item_pointer"], row["source_role"]
        record = row["raw_record_pointer"]
        require(re.fullmatch(r"/(?:0|[1-9]\d*)", record), "Invalid record pointer")
        idx = int(record[1:])
        addition = later.get(ptr)
        if addition:
            require(uid not in old and (addition["pmid"], addition["native_role"], addition["record_pointer"],
                    addition["disposition"]) == (uid, role, record, "primary_article_verified"),
                    "Conflicting PMID item or disposition")
            doi, route = addition["v4_confirmed_doi"], "v4_registry_primary"
        elif uid in old:
            doi, route = old[uid], "earlier_pmid"
            found[uid, role] += 1
        else:
            continue
        items.append(Item(row["bacdive_id"], idx, ptr, doi, role, route))
    require(found == expected and sum(found.values()) == 506 and len(later) == 47 and len(items) == 556,
            "Attribution totals differ")
    require(len({i.pointer for i in items}) == len(items), "Duplicated citation item")
    for i in items:
        part = {"reference": "Reference", "bibliography": "External links/literature"}[i.role]
        # A native bibliography can contain an object directly or a list of objects.
        tail = r"(?:/(?:0|[1-9]\d*))?" if i.role == "bibliography" else r"/(?:0|[1-9]\d*)"
        require(re.fullmatch(f"/{i.index}/{part}" + tail, i.pointer), "Item outside raw record/role")
    return items


def population(external, originals, known):
    ids, reverse, literal_pairs, literal_keys, weights, versions = {}, {}, set(), set(), Counter(), Counter()
    for r in rows(external):
        idx, bid = int(r["raw_record_index"]), int(r["external_bacdive_id"])
        require(ids.setdefault(bid, idx) == idx and reverse.setdefault(idx, bid) == bid, "Ambiguous record ID")
        if r["external_role"] == "same_id_record_version_doi":
            versions[bid] += 1
        else:
            require(r["external_role"] in {"reference_doi", "bibliography_doi"}, "Unknown record role")
            literal_pairs.add((bid, r["doi"]))
            literal_keys.add(r["doi"])
    statuses = Counter()
    for r in rows(originals):
        status = r["record_status"]
        statuses[status] += 1
        if status == "unique_external_record":
            bid = int(r["bacdive_id"])
            require(bid in ids, "Admitted record missing")
            weights[bid] += 1
        else:
            require(status == "contradicted_id_held" and not r["bacdive_id"], "Hold exposed an ID")
    require(statuses == {"unique_external_record": 366838, "contradicted_id_held": 212}
            and set(versions) == set(weights) == set(ids) and len(ids) == 15794 and set(versions.values()) == {1},
            "Original cohort or version scope differs")
    require(literal_keys == set(known.decode().splitlines()) and len(literal_keys) == 38702,
            "Record article DOI census differs")
    return ids, reverse, weights, literal_keys, literal_pairs


def summarize(items, weights, literal, pairs):
    ids = {i.bacdive_id for i in items}
    keys = {i.doi for i in items}
    related = {(i.bacdive_id, i.doi) for i in items}
    return {"items": len(items), "records": len(ids), "originals": sum(weights[x] for x in ids),
            "distinct_dois": len(keys), "in_38702": len(keys & literal), "outside_38702": len(keys - literal),
            "record_doi_pairs": len(related), "already_literal_on_same_record": len(related & pairs),
            "new_record_doi_pairs": len(related - pairs)}


def measured(items, population_maps, selected=None):
    ids, reverse, weights, literal, pairs = population_maps
    hits = []
    for item in items:
        if selected is not None and item.bacdive_id != selected:
            continue
        if item.bacdive_id in ids or item.index in reverse:
            require(ids.get(item.bacdive_id) == item.index and reverse.get(item.index) == item.bacdive_id,
                    "Source ID and raw record pointer disagree")
            hits.append(item)
    groups = defaultdict(list)
    for i in hits:
        groups["role:" + i.role].append(i)
        groups["route:" + i.route].append(i)
    return {"union": summarize(hits, weights, literal, pairs),
            "groups": {key: summarize(value, weights, literal, pairs) for key, value in sorted(groups.items())},
            "population_literal_doi_union_with_matched_keys": len(literal | {i.doi for i in hits})}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    summary, external, originals, table, residual, crosswalk, titles, known = [
        checked(args.root / path, pin) for path, pin in SOURCES.items()
    ]
    require(json.loads(summary)["outputs"] == {name: SOURCES[POP + name] for name in
            ("external-record-dois.tsv.gz", "originals.tsv.gz")}, "Input population seal differs")
    items = attribution_items(table, residual, json.loads(gzip.decompress(crosswalk)), json.loads(titles))
    maps = population(external, originals, known)
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    control = measured(items, maps, selected=2568)
    require(any(i.bacdive_id == 2568 and i.index == 2439 and i.pointer == "/2439/Reference/4"
                and i.route == "numbered_title" for i in items) and control["union"]["items"] > 0,
            "Expected numbered title control absent")
    common = {"inputs": SOURCES, "scope": "Contextual external-record citations only; version DOIs are separate."}
    pilot = encoded({**common, "control_pointer": "/2439/Reference/4", "raw_record_id": 2568, **control})
    if args.phase == "pilot":
        save_once(args.out / "pilot.json", pilot)
        return
    require((args.out / "pilot.json").read_bytes() == pilot, "Saved pilot differs")
    result = {**common, "pilot_sha256": digest(pilot), "prior_article_keys": 38702, "source_items": len(items),
              "source_roles": dict(Counter(i.role for i in items)), "source_routes": dict(Counter(i.route for i in items)),
              "admitted_originals": 366838, "held_originals": 212, "version_only_record_entries": 15794,
              **measured(items, maps)}
    save_once(args.out / "full.json", encoded(result))


if __name__ == "__main__":
    main()
