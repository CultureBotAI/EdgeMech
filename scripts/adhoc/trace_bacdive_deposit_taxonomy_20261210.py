"""Bind the September collection-subject taxon cohort to raw collection and taxonomy fields.

Reuse the verified direct-taxonomy projections and recheck physical release/producer identities,
raw candidate owners and exact field references. Write private pilot and cohort reports, 2026-12-10.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from audit_bacdive_deposit_references_20261210 import (
    MEMBER,
    NAME,
    RAW_SHA,
    STRAIN,
    accession_slug,
    checked,
    digest,
    encoded,
    iter_records,
    publish,
    require,
)
from trace_bacdive_deposit_producer_encoding_20261210 import (
    CODE,
    HISTORY,
    PRODUCER,
    historical_target,
    physical_fields,
    verify_history,
)
from verify_bacdive_citation_sidecars_20261208 import nested_entries, raw_accessions
from verify_bacdive_doi_catalog_20261209 import reference_id

OLD_ROWS = "bf271c1078ba65b67e89bc35e0246d98f65c210b60467b0e00bbc69e12848292"
OLD_RAW = "48fcdbbd3b60aeec1a63a6589772ccaddbbd709c79c72d8426b9db695a461a56"
OLD_VERIFIED = "7de3a75ab87ee73eaec84d156aad9f1a065ff8862bd506ed5e11b0a7c87c0b47"
CLAIMS = "17031132837c5ff7d5efdd307273ab206ae1117f5926356a19ee8585f9803843"
REGISTRY = "10.1099/ijsem.0.004332"
PILOT = 2918065
PILOT_SHA = "9ad1932eb429253a8f481f0b8f53e8682933ae95e42d23d1b4384d86240e8bb0"


def records(path, sha):
    with gzip.open(io.BytesIO(checked(path, sha)), "rb") as fh:
        for line in fh:
            yield json.loads(line)


def cohort(folder, one):
    proof = json.loads(checked(folder / "verified-post391.json", OLD_VERIFIED))
    require(
        proof["verified"] and proof["eligible"] == 251003 and proof["excluded"] == 0,
        "Incorrect taxonomy roster",
    )
    selected = {}
    earlier = defaultdict(list)
    size = 0
    for old in records(folder / "occurrences.jsonl.gz", OLD_ROWS):
        if old["release_producer_raw_bound"]:
            earlier[old["bacdive_id"], old["target"]].append(
                {
                    "ordinal": old["ordinal"],
                    "occurrence_id": old["occurrence_id"],
                    "name_doi": old["name_owner_identifiers"]["doi"],
                    "name_pmid": old["name_owner_identifiers"]["pmid"],
                    "numeric_doi": old["numeric_owner_identifiers"]["doi"],
                }
            )
        if old["disposition"] != "subject_without_direct_bacdive_id":
            continue
        size += 1
        n = old["ordinal"]
        if not one or n == PILOT:
            require(
                n not in selected and old["bacdive_id"] is None and not old["raw_record_indices"],
                "Earlier binding differs",
            )
            selected[n] = {
                "ordinal": n,
                "occurrence_id": old["occurrence_id"],
                "row_sha256": old["release_row_sha256"],
                "target": "NCBITaxon:" + old["target"],
                "predicate": old["predicate"],
                "relation": old["relation"],
                "source": old["source"],
                "node_witnesses": old["release_nodes"],
                "producer": old["producer"],
            }
    require(
        size == 151616 and selected[PILOT]["row_sha256"] == PILOT_SHA, "Wrong residual population"
    )
    require(sum(map(len, earlier.values())) == 99381, "Earlier direct population differs")
    return selected, earlier


def attach_physical(kg, selected):
    h = hashlib.sha256()
    producer = defaultdict(list)
    with (kg / "data/merged/20260929" / NAME).open("rb") as fh:
        header = next(fh)
        h.update(header)
        head = header.decode().rstrip().split("\t")
        for n, line in enumerate(fh, 1):
            h.update(line)
            if n not in selected:
                continue
            r = selected[n]
            cells = dict(physical_fields(head, line))
            require(
                r["row_sha256"] == digest(line)
                and r["target"] == cells["object"]
                and (r["predicate"], r["relation"], r["source"])
                == (cells["predicate"], cells["relation"], cells["primary_knowledge_source"]),
                "Physical release row differs",
            )
            r["subject"] = cells["subject"]
            for p in r["producer"]:
                producer[p["ordinal"]].append((n, p["sha256"], cells))
    require(
        h.hexdigest() == MEMBER and all("subject" in r for r in selected.values()),
        "Release member differs",
    )
    h = hashlib.sha256()
    seen = set()
    with (kg / "data/transformed/bacdive/edges.tsv").open("rb") as fh:
        header = next(fh)
        h.update(header)
        head = header.decode().rstrip().split("\t")
        for n, line in enumerate(fh, 1):
            h.update(line)
            if n in producer:
                seen.add(n)
                fields = dict(physical_fields(head, line))
                for _, sha, cells in producer[n]:
                    require(
                        digest(line) == sha and fields == cells,
                        "Historical populated producer row differs",
                    )
    require(h.hexdigest() == PRODUCER and seen == producer.keys(), "Producer census differs")


def num_selected(general, idx):
    value = general.get("NCBI tax id")
    base = f"/{idx}/General/NCBI tax id"
    if isinstance(value, dict):
        return base if value.get("NCBI tax id") is not None else None
    if isinstance(value, list):
        for level in ("strain", "species"):
            for i, item in enumerate(value):
                if isinstance(item, dict) and item.get("Matching level") == level:
                    return f"{base}/{i}"
    return None


def compact_links(owner, entry, inventory):
    raw_refs = owner.get("@ref", [])
    raw_refs = raw_refs if isinstance(raw_refs, list) else [raw_refs]
    require(
        [reference_id(i) for i in raw_refs] == [link["reference_id"] for link in entry["links"]],
        "Raw taxonomy owner reference differs from the enrolled projection",
    )
    return [
        {
            "reference_pointer": link["pointer"],
            "id": link["reference_id"],
            "resolution": link["resolution"],
            "candidates": [
                {
                    "pointer": i["pointer"],
                    "pmids": i["pmids"],
                    "dois": [
                        [inventory[k]["pointer"], inventory[k]["doi"]] for k in i["doi_indices"]
                    ],
                }
                for i in link["entries"]
            ],
        }
        for link in entry["links"]
    ]


def compare_projection(raw, idx, old):
    raw_num = list(nested_entries(raw["General"], "NCBI tax id", f"/{idx}/General"))
    raw_names = list(nested_entries(raw, "Name and taxonomic classification", f"/{idx}"))
    numeric = [
        {"owner": ptr, "id": v.get("NCBI tax id"), "level": v.get("Matching level")}
        for ptr, v in raw_num
    ]
    names = [
        {"owner": ptr, "species": v.get("species") if isinstance(v.get("species"), str) else None}
        for ptr, v in raw_names
    ]
    info = {
        "numeric": numeric,
        "classification": names,
        "selected_numeric_owner": num_selected(raw["General"], idx),
        "prior_raw_projection": old is not None,
    }
    if old is None:
        return info
    require(
        raw["General"]["BacDive-ID"] == old["bacdive_id"] and old["record_index"] == idx,
        "Raw identity/projection mismatch",
    )
    inv = old["record_doi_inventory"]
    for kind, entries, actual in (
        ("numeric", numeric, raw_num),
        ("classification", names, raw_names),
    ):
        require(len(entries) == len(old[kind]), "Raw field count differs")
        for item, prior, (_, owner) in zip(entries, old[kind], actual, strict=True):
            require(all(prior[k] == v for k, v in item.items()), "Raw taxonomy field differs")
            item["links"] = compact_links(owner, prior, inv)
    info["record_doi_roles"] = {
        role: sorted({i["doi"] for i in inv if i["role"] == role})
        for role in ("bibliography_doi", "record_doi", "reference_doi")
    }
    return info


def raw_owners(kg, folder, selected):
    wanted = {r["subject"] for r in selected.values()}
    by_subject = defaultdict(list)
    info = {}
    prior = iter(records(folder / "raw-taxonomy.jsonl.gz", OLD_RAW))
    old = next(prior, None)
    for idx, raw in iter_records(kg / "data/raw/bacdive_strains.json"):
        require(old is None or old["record_index"] >= idx, "Out-of-order historical projection")
        here = old if old is not None and old["record_index"] == idx else None
        if here is not None:
            old = next(prior, None)
        matches = defaultdict(list)
        for field, text, _ in raw_accessions(raw, idx):
            for t in text.split(","):
                target = historical_target(t)
                if target in wanted:
                    matches[target].append([field, t.strip()])
        if not matches:
            continue
        bid = raw["General"]["BacDive-ID"]
        info[idx] = compare_projection(raw, idx, here)
        for subject, tokens in matches.items():
            by_subject[subject].append(
                {
                    "index": idx,
                    "bacdive_id": bid,
                    "matches": tokens,
                    "literal_token_matches": sum(
                        STRAIN + accession_slug(token) == subject for _, token in tokens
                    ),
                }
            )
    require(old is None, "Unconsumed taxonomy projection")
    return by_subject, info


def contested(kg):
    data = checked(kg / "data/transformed/bacdive/bacdive_strain_deposit_claims.tsv", CLAIMS)
    result = {}
    for n, r in enumerate(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"), 2):
        s = r.pop("strain_id")
        require(
            s not in result and int(r["parent_count"]) == len(r["parents"].split("|")),
            "Ambiguous historical report",
        )
        result[s] = {"line": n, **r}
    return result


def ids(fields):
    keys, pmids, registry = set(), set(), set()
    if len(fields) == 1:
        for link in fields[0].get("links", []):
            if link["resolution"] == "unique":
                (item,) = link["candidates"]
                for _, doi in item["dois"]:
                    (registry if doi == REGISTRY else keys).add(doi)
                pmids.update(p["pmid"] for p in item["pmids"])
    return sorted(keys), sorted(pmids), sorted(registry)


def bind(row, owners, info, conflicts, earlier):
    matches = owners.get(row["subject"], [])
    nodes = row["node_witnesses"]
    target = row["target"].removeprefix("NCBITaxon:")
    label = (
        nodes[0]["name"]
        if len(nodes) == 1 and nodes[0]["category"] == "biolink:OrganismTaxon"
        else None
    )
    canonical = (row["predicate"], row["relation"], row["source"]) == (
        "biolink:subclass_of",
        "rdfs:subClassOf",
        "infores:bacdive",
    ) and len(row["producer"]) == 1
    result = []
    for owner in matches:
        record = info[owner["index"]]
        nums = [
            x for x in record["numeric"] if type(x["id"]) in (int, str) and str(x["id"]) == target
        ]
        names = [x for x in record["classification"] if label and x["species"] == label]
        selected = next(
            (x for x in record["numeric"] if x["owner"] == record["selected_numeric_owner"]), None
        )
        result.append(
            owner
            | {
                "matching_numeric": [x["owner"] for x in nums],
                "matching_names": [x["owner"] for x in names],
                "selected_numeric_target": str(selected["id"]) if selected else None,
                "numeric_ids": ids(nums),
                "name_ids": ids(names),
                "earlier_direct_originals": earlier.get((owner["bacdive_id"], target), []),
            }
        )
    one = (
        canonical
        and len(result) == 1
        and len(result[0]["matches"]) == 1
        and info[result[0]["index"]]["prior_raw_projection"]
    )
    num, name = (
        (result[0]["numeric_ids"], result[0]["name_ids"]) if one else (([], [], []), ([], [], []))
    )
    return row | {
        "owners": result,
        "producer_canonical": canonical,
        "qualified_single_owner": one,
        "contested_claim": conflicts.get(row["subject"]),
        "strict_name_doi": name[0],
        "strict_name_pmid": name[1],
        "strict_name_registry_doi": name[2],
        "strict_numeric_doi": num[0],
        "strict_numeric_pmid": num[1],
    }


def summarize(rows, info):
    amounts = Counter()
    owner_counts = Counter()
    scopes = Counter()
    sources = Counter()
    ids_by_role = defaultdict(set)
    for r in rows:
        sources[r["source"] + " " + r["predicate"]] += 1
        owners = r["owners"]
        owner_counts[str(len(owners))] += 1
        nums = [a["selected_numeric_target"] for a in owners]
        target = r["target"].removeprefix("NCBITaxon:")
        labels = {
            "shares_raw_record_and_target_with_prior_direct_original": any(
                o["earlier_direct_originals"] for o in owners
            ),
            "same_name_doi_on_prior_direct_original": bool(r["strict_name_doi"])
            and any(
                set(r["strict_name_doi"]) & set(old["name_doi"])
                for old in owners[0]["earlier_direct_originals"]
            ),
            "same_name_pmid_on_prior_direct_original": bool(r["strict_name_pmid"])
            and any(
                set(r["strict_name_pmid"]) & set(old["name_pmid"])
                for old in owners[0]["earlier_direct_originals"]
            ),
            "canonical_unique_producer": r["producer_canonical"],
            "single_owner_and_token": r["qualified_single_owner"],
            "strict_numeric_match": r["qualified_single_owner"]
            and len(owners[0]["matching_numeric"]) == 1,
            "strict_name_match": r["qualified_single_owner"]
            and len(owners[0]["matching_names"]) == 1,
            "strict_numeric_and_name_match": r["qualified_single_owner"]
            and len(owners[0]["matching_numeric"]) == len(owners[0]["matching_names"]) == 1,
            "one_or_more_exact_literal_tokens": any(o["literal_token_matches"] for o in owners),
            "same_record_bibliography_on_unique_owner": len(owners) == 1
            and bool(info[owners[0]["index"]].get("record_doi_roles", {}).get("bibliography_doi")),
            "strict_name_doi_in_same_record_bibliography": bool(r["strict_name_doi"])
            and bool(
                set(r["strict_name_doi"])
                & set(info[owners[0]["index"]]["record_doi_roles"]["bibliography_doi"])
            ),
            "any_owner_absent_from_prior_taxonomy_projection": any(
                not info[o["index"]]["prior_raw_projection"] for o in owners
            ),
        }
        amounts.update(k for k, v in labels.items() if v)
        state = (
            "no_raw_collection_owner"
            if not nums
            else "all_claimants_selected_released_id"
            if all(n == target for n in nums)
            else "some_claimants_selected_released_id"
            if target in nums
            else "no_explicit_id_selected_for_any_claimant"
            if all(n is None for n in nums)
            else "released_id_differs_from_selected_raw_ids"
        )
        scopes[state] += 1
        if r["contested_claim"]:
            amounts["retained_claim_" + r["contested_claim"]["resolution"]] += 1
        for role in (
            "strict_numeric_doi",
            "strict_numeric_pmid",
            "strict_name_doi",
            "strict_name_pmid",
            "strict_name_registry_doi",
        ):
            amounts[role] += bool(r[role])
            ids_by_role[role].update(r[role])
    return {
        "selected": len(rows),
        "physical_source_predicates": dict(sources),
        "raw_record_owner_multiplicity": dict(owner_counts),
        "historical_numeric_selection": dict(scopes),
        "originals": dict(amounts),
        "distinct_identifiers": {k: len(v) for k, v in ids_by_role.items()},
    }


def product(rows, info, one):
    indices = {o["index"] for r in rows for o in r["owners"]}
    return {
        "format": "edgemech-deposit-taxonomy-owners/v1",
        "phase": "one" if one else "full",
        "rows": rows,
        "candidate_taxonomy_records": {i: info[i] for i in sorted(indices)},
        "summary": summarize(rows, info),
        "sources": {
            "earlier_occurrences": OLD_ROWS,
            "earlier_field_projection": OLD_RAW,
            "earlier_verification": OLD_VERIFIED,
            "raw": RAW_SHA,
            "release_member": MEMBER,
            "producer_member": PRODUCER,
            "historical_executable": CODE,
            "historical_input_check": HISTORY,
            "conflict_table": CLAIMS,
        },
        "new_individual_assessments": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "kg", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    phase = p.add_mutually_exclusive_group(required=True)
    phase.add_argument("--one", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = p.parse_args()
    verify_history(args.root, args.kg)
    folder = args.root / "taxonomy-source-cohort/full"
    selection, earlier = cohort(folder, args.one)
    attach_physical(args.kg, selection)
    owners, info = raw_owners(args.kg, folder, selection)
    conflicts = contested(args.kg)
    rows = [bind(r, owners, info, conflicts, earlier) for r in selection.values()]
    pilot = [r for r in rows if r["ordinal"] == PILOT]
    require(
        len(pilot) == 1
        and pilot[0]["strict_name_doi"]
        and pilot[0]["owners"][0]["matching_numeric"]
        and not pilot[0]["strict_numeric_doi"],
        "Pilot must bind independent name and numeric evidence",
    )
    out = product(rows, info, args.one)
    if not args.one:
        first = encoded(product(pilot, info, True))
        require(first == args.verified_pilot.read_bytes(), "Pilot changed")
        out["verified_pilot_sha256"] = digest(first)
    packed = encoded(out)
    publish(args.out, packed)
    print(digest(packed))


if __name__ == "__main__":
    main()
