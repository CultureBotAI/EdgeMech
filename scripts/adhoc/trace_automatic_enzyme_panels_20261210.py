"""Trace attributed enzyme annotations to raw panel and reference locations for #582.

Read the frozen private EC roster, raw BacDive array, served kit file and private pilot
selector. Save only selected field and bibliographic evidence. December 10, 2026.
"""

import argparse
import json
import os
import stat
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_bacdive_citation_20261208 import encoded  # noqa: E402
from replay_opposed_bacdive_wells_20261210 import NEW_KIT, replay  # noqa: E402
from verify_bacdive_citation_sidecars_20261208 import (  # noqa: E402
    RAW_SHA,
    iter_records,
    nested_entries,
)

checked, digest, require = replay.previous.checked, replay.previous.digest, replay.previous.require
PRIOR = "fed160b0dfaa549b5db3df31050c435abb9ea114589e12c8dc8ee7b4583bab65"
SELECTOR = "0eb17171407694713851865f89018438ef6ab43af597c32b0f63ee2d5df656ed"
PREFIX = "Automatically annotated from "
BLOCK = "Physiology and metabolism"


def child(pointer, key):
    return pointer + "/" + str(key).replace("~", "~0").replace("/", "~1")


def values(raw, pointer):
    if isinstance(raw, list):
        return [(child(pointer, i), item) for i, item in enumerate(raw)]
    return [(pointer, raw)]


def id_key(value):
    if type(value) in (int, str):
        text = str(value).strip()
        if text.isascii() and text.isdigit():
            return str(int(text))
    return None


def references(refs, mentions, field, ptr):
    if "@ref" not in field:
        return {"status": "missing_ref", "tokens": []}
    tokens = []
    for at, raw in values(field["@ref"], child(ptr, "@ref")):
        key = id_key(raw)
        candidates = []
        for path, item in refs:
            if key is None or id_key(item.get("@id")) != key:
                continue
            pmids, urls = [], []
            for name in ("pubmed", "Pubmed-ID"):
                if name in item:
                    for p, literal in values(item[name], child(path, name)):
                        normalized = id_key(literal)
                        pmids.append(
                            {
                                "pointer": p,
                                "raw": literal,
                                "pmid": normalized if normalized != "0" else None,
                            }
                        )
            for name in ("doi/url", "url", "URL"):
                if name in item:
                    for p, literal in values(item[name], child(path, name)):
                        if isinstance(literal, str) and literal.strip().lower().startswith(
                            ("http://", "https://")
                        ):
                            urls.append({"pointer": p, "raw": literal})
            dois = [
                m
                for m in mentions
                if m["role"] == "reference_doi" and m["reference_pointer"] == path
            ]
            candidates.append(
                {
                    "item_pointer": path,
                    "raw_id": item["@id"],
                    "description": item.get("title") or item.get("catalogue"),
                    "doi_mentions": dois,
                    "pmids": pmids,
                    "urls": urls,
                }
            )
        status = {0: "missing_item", 1: "unique_item"}.get(len(candidates), "ambiguous_items")
        tokens.append({"pointer": at, "raw": raw, "status": status, "candidates": candidates})
    return {"status": "has_tokens" if tokens else "empty_ref", "tokens": tokens}


def automatic_entries(old):
    return [
        e
        for e in old["competing_enzyme_entries"]
        if (e["owner"]["title_or_catalogue"] or "").startswith(PREFIX + "API ")
        and not e["owner"]["typed_reference_dois"]
    ]


def kit_wells(kits, name):
    found = []
    for i, kit in enumerate(kits["api_kits"]):
        if kit["kit_name"].casefold() != name.casefold():
            continue
        for j, well in enumerate(kit["wells"]):
            if well["name"].casefold() in ("pal", "alkaline phosphatase"):
                found.append(
                    {
                        "pointer": f"/api_kits/{i}/wells/{j}",
                        "kit": kit["kit_name"],
                        "field": well["name"],
                        "label": well.get("label"),
                        "ec_number": well.get("ec_number"),
                    }
                )
    return found


def named_panel(fields, root, name, sign, refs, mentions, kits):
    instances = []
    matched_keys = [k for k in fields if k.casefold() == name.casefold()]
    for key in matched_keys:
        p = child(root, key)
        for ptr, obj in values(fields[key], p):
            if not isinstance(obj, dict):
                instances.append({"pointer": ptr, "shape": "non_object", "fields": []})
                continue
            candidates = []
            for k, value in obj.items():
                if k.casefold() in ("pal", "alkaline phosphatase"):
                    candidates.append(
                        {
                            "pointer": child(ptr, k),
                            "field": k,
                            "raw": value,
                            "polarity": "matches"
                            if value == sign
                            else "opposes"
                            if value in ("+", "-")
                            else "unresolved",
                        }
                    )
            instances.append(
                {
                    "pointer": ptr,
                    "shape": "object",
                    "references": references(refs, mentions, obj, ptr),
                    "fields": candidates,
                }
            )
    return {
        "attributed_panel": name,
        "matched_keys": matched_keys,
        "instances": instances,
        "served_kit_candidates": kit_wells(kits, name),
        "field_derivation": "unresolved",
        "chemistry_and_edition": "unresolved",
    }


def trace(record, old, kits):
    bid, index = old["bacdive_id"], old["raw_record_index"]
    require(record["General"]["BacDive-ID"] == bid, "Raw record at roster index has a different ID")
    ec, well = old["original_ec"], old["original_well_12"]
    require(
        ec["role"] == "ec"
        and well["role"] == "well_12"
        and ec["scope"] == well["scope"] == "eligible"
        and ec["sign"] == well["sign"]
        and ec["ordinal"] != well["ordinal"],
        "Original roles/sign differ",
    )
    root = f"/{index}"
    mentions = old["record_doi_mentions"]
    refs = list(nested_entries(record, "Reference", root))
    block = record[BLOCK]
    block_ptr = child(root, BLOCK)
    enzymes = [
        (p, en)
        for p, en in nested_entries(block, "enzymes", block_ptr)
        if en.get("ec") == "3.1.3.1"
    ]
    panels, annotations = {}, []
    selected = automatic_entries(old)
    for previous in selected:
        projection_index = previous["projected_enzyme_index"]
        ptr, en = enzymes[projection_index]
        owner = previous["owner"]
        name = owner["title_or_catalogue"].removeprefix(PREFIX)
        require(
            en["activity"] == previous["activity"] == ec["sign"]
            and en["@ref"] == owner["reference_id"]
            and en.get("value") == previous["value"],
            "Different matching raw enzyme",
        )
        attached = references(refs, mentions, en, ptr)
        (token,) = attached["tokens"]
        (candidate,) = token["candidates"]
        require(
            candidate["description"] == PREFIX + name
            and candidate["doi_mentions"] == owner["typed_reference_dois"],
            "Automatic annotation title or reference DOI differs from the roster",
        )
        annotations.append(
            {
                "enzyme_pointer": ptr,
                "projected_enzyme_index": projection_index,
                "ec": en["ec"],
                "value": en.get("value"),
                "activity": en["activity"],
                "references": attached,
                "attributed_panel": name,
            }
        )
        if name not in panels:
            panels[name] = named_panel(block, block_ptr, name, ec["sign"], refs, mentions, kits)
    return {
        "bacdive_id": bid,
        "raw_record_index": index,
        "original_ec": ec,
        "original_well_12": well,
        "original_zym_panel_references": old["panel_references"],
        "record_doi_mentions": mentions,
        "automatic_annotations": annotations,
        "panels": list(panels.values()),
        "other_competing_enzyme_entries": [
            e for e in old["competing_enzyme_entries"] if e not in selected
        ],
    }


def summary(rows):
    panels = [panel for r in rows for panel in r["panels"]]
    instances = [inst for p in panels for inst in p["instances"]]
    tokens = [t for i in instances for t in i.get("references", {}).get("tokens", [])]
    items = [c for t in tokens if t["status"] == "unique_item" for c in t["candidates"]]
    pair_owners = [
        (r["raw_record_index"], p["attributed_panel"], c["item_pointer"])
        for r in rows
        for p in r["panels"]
        for i in p["instances"]
        for t in i.get("references", {}).get("tokens", [])
        if t["status"] == "unique_item"
        for c in t["candidates"]
    ]
    record_keys = {
        m["normalized_doi"]
        for r in rows
        for m in r["record_doi_mentions"]
        if m["role"] in {"bibliography_doi", "reference_doi"}
    }
    return {
        "original_occurrences": len(rows),
        "original_ec_signs": Counter(r["original_ec"]["sign"] for r in rows),
        "records_with_multiple_alternative_panels": sum(len(r["panels"]) > 1 for r in rows),
        "automatic_enzyme_entries": sum(len(r["automatic_annotations"]) for r in rows),
        "records_with_other_competing_entries": sum(
            bool(r["other_competing_enzyme_entries"]) for r in rows
        ),
        "record_panel_pairs": len(panels),
        "record_panel_pairs_by_panel": Counter(p["attributed_panel"] for p in panels),
        "attributed_panel_types": len({p["attributed_panel"] for p in panels}),
        "pairs_by_number_of_raw_instances": Counter(str(len(p["instances"])) for p in panels),
        "raw_panel_instances": len(instances),
        "candidate_fields_by_sign": Counter(f["polarity"] for i in instances for f in i["fields"]),
        "instances_by_number_of_candidate_fields": Counter(
            str(len(i["fields"])) for i in instances
        ),
        "instance_parent_status": Counter(
            i.get("references", {}).get("status", "non_object") for i in instances
        ),
        "reference_tokens_by_status": Counter(t["status"] for t in tokens),
        "unique_item_reference_tokens": len(items),
        "distinct_record_panel_reference_items": len(set(pair_owners)),
        "repeat_uses_of_same_item_within_record_panel": len(pair_owners) - len(set(pair_owners)),
        "distinct_record_reference_items_across_panels": len(
            {(idx, ptr) for idx, _, ptr in pair_owners}
        ),
        "unique_item_tokens_with_doi": sum(bool(c["doi_mentions"]) for c in items),
        "unique_item_tokens_with_pmid": sum(any(p["pmid"] for p in c["pmids"]) for c in items),
        "unique_item_tokens_with_url": sum(bool(c["urls"]) for c in items),
        "distinct_direct_panel_doi_keys": len(
            {m["normalized_doi"] for c in items for m in c["doi_mentions"]}
        ),
        "record_doi_roles": Counter(m["role"] for r in rows for m in r["record_doi_mentions"]),
        "distinct_record_bibliography_and_reference_keys": len(record_keys),
        "verified_field_to_ec_derivations": 0,
        "scientific_credit": 0,
    }


def publish(path, data):
    """Link a completed private file exactly once, retaining its identity through verification."""
    with tempfile.NamedTemporaryFile(dir=path.parent) as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
        os.link(handle.name, path)
        replay.read_private(path, data)
        original, current = os.fstat(handle.fileno()), path.lstat()
        require(
            os.path.samestat(original, current)
            and current.st_mode == original.st_mode
            and stat.S_IMODE(current.st_mode) == 0o600,
            "Published output identity changed",
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("roster", "raw", "kit", "selector", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--phase", choices=["pilot", "full"], required=True)
    p.add_argument("--accepted-pilot", type=Path)
    p.add_argument("--pilot-sha256")
    args = p.parse_args()
    os.umask(0o077)
    selector = json.loads(checked(args.selector, SELECTOR))["original_ordinal"]
    kits = json.loads(checked(args.kit, NEW_KIT))
    prior = json.loads(checked(args.roster, PRIOR))["records"]
    selected = [
        r
        for r in prior
        if automatic_entries(r)
        and (args.phase == "full" or r["original_ec"]["ordinal"] == selector)
    ]
    lookup = {r["raw_record_index"]: r for r in selected}
    require(
        len(lookup) == len(selected) == (1 if args.phase == "pilot" else 253),
        "Different automatic cohort",
    )
    pilot = None
    if args.phase == "full":
        require(args.accepted_pilot and args.pilot_sha256, "Full requires a verified pilot")
        pilot = json.loads(checked(args.accepted_pilot, args.pilot_sha256))
        require(
            pilot["phase"] == "pilot"
            and len(pilot["records"]) == 1
            and pilot["records"][0]["original_ec"]["ordinal"] == selector,
            "Different pilot",
        )
    rows = [trace(record, lookup[i], kits) for i, record in iter_records(args.raw) if i in lookup]
    require(len(rows) == len(selected), "Missing indexed record")
    rows.sort(key=lambda r: r["original_ec"]["ordinal"])
    if pilot:
        require(pilot["records"][0] in rows, "Full changed the pilot")
    data = encoded(
        {
            "roster_sha256": PRIOR,
            "raw_sha256": RAW_SHA,
            "kit_sha256": NEW_KIT,
            "selector_sha256": SELECTOR,
            "phase": args.phase,
            "records": rows,
            "summary": summary(rows),
        }
    )
    publish(args.out, data)
    print(digest(data))


if __name__ == "__main__":
    main()
