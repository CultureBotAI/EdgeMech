"""Trace the #611 compilation-owned Gram observations to original-article leads, 2026-12-10.

Read the two authenticated private inventories, frozen BacDive records and Figshare v3
table. Write private per-original evidence and counts. No article text is opened.
"""

import argparse
import hashlib
import json
import os
import stat
from collections import Counter, defaultdict
from pathlib import Path

from link_bacdive_cell_shape_citations_20261209 import encoded, save_once
from match_compact_type_deposits_20261209 import (
    BANKS,
    CompactCompilation,
    bank_token,
    designation_key,
    raw_banks,
)
from match_ijsem_shape_source_rows_20261209 import COMPILATION, DATASET_SHA, exact, original_doi
from trace_ijsem_shape_original_dois_20261209 import dereference
from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    iter_records,
    nested_entries,
    raw_accessions,
)

PILOT = "cd3b1bf684b87104176372164e9b185dfa6e88c51d8bec2d8a7773ffbb99bea9"
FULL = "d245c9e4fbb99dba75a81c948baf69805981fce627aa9de82aa7297e6dc4072f"
FIELDS = (
    "Genus name",
    "species name",
    "strain name",
    "culture collection codes",
    "gram status",
    "article doi",
)
VERIFIED_PILOT = "279355b2fa4542e64a21112d6df7cd86c40b79f43b5fe3b8f867424cf69cafd1"


def private_bytes(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        initial = os.fstat(handle.fileno())
        if not stat.S_ISREG(initial.st_mode) or stat.S_IMODE(initial.st_mode) != 0o600:
            raise ValueError("Expected private regular file")
        data = handle.read()
        final = path.lstat()
        if not os.path.samestat(initial, final) or initial.st_mode != final.st_mode:
            raise ValueError("Private file changed during read")
        return data


def pinned(path, digest):
    data = private_bytes(path)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Wrong input digest")
    return json.loads(data)


def compilation_signs(pair):
    for sign, observations in pair["observations"].items():
        links = []
        for observation in observations:
            for binding in observation["bindings"]:
                if binding["resolution"] != "unique":
                    continue
                (item,) = binding["items"]
                mentions = [m for m in item["doi_mentions"] if m["normalized_doi"] == COMPILATION]
                if mentions:
                    links.append(
                        {
                            "field": observation["field_pointer"],
                            "raw_value": observation["raw_value"],
                            "parent_field": observation["reference_field"],
                            "literal_refs": observation["raw_references"],
                            "reference_id": binding["raw_id"],
                            "reference_item": item["pointer"],
                            "mentions": mentions,
                        }
                    )
        if links:
            yield sign, links


def raw_identities(path, selected):
    owners, aliases = defaultdict(set), defaultdict(set)
    selected_rows = {}
    for index, record in iter_records(path):
        fields = [
            {"literal": literal, "pointer": p} for p, literal, _ in raw_accessions(record, index)
        ]
        names = list(nested_entries(record, "Name and taxonomic classification", f"/{index}"))
        labels = [n.get("strain designation") for _, n in names]
        labels.extend(token.strip() for f in fields for token in f["literal"].split(","))
        for label in labels:
            if key := designation_key(label):
                aliases[key].add(index)
        for bank, tokens in raw_banks(fields).items():
            if bank in BANKS:
                for code, _, _ in tokens:
                    owners[bank, code].add(index)
        if index not in selected:
            continue
        pair = selected[index]
        if record["General"]["BacDive-ID"] != pair["bacdive_id"]:
            raise ValueError("Raw BacDive identity changed")
        for _, links in compilation_signs(pair):
            for link in links:
                if (
                    dereference(record, index, link["field"]) != link["raw_value"]
                    or dereference(record, index, link["parent_field"]) != link["literal_refs"]
                ):
                    raise ValueError("Raw Gram observation or reference array changed")
                for mention in link["mentions"]:
                    text = dereference(record, index, mention["pointer"])
                    if (
                        mention["reference_pointer"] != link["reference_item"]
                        or text[mention["start_char"] : mention["end_char"]] != mention["raw_token"]
                    ):
                        raise ValueError("Raw compilation reference changed")
        selected_rows[index] = {
            "raw_identity": [
                {
                    "owner_pointer": p,
                    "species": n.get("species"),
                    "strain_designation": n.get("strain designation"),
                }
                for p, n in names
            ],
            "raw_collection_fields": fields,
            "raw_record_indices": [index],
            "type_status": [
                {"pointer": p + "/type strain", "value": n["type strain"]}
                for p, n in names
                if "type strain" in n
            ],
        }
    if selected_rows.keys() != selected.keys():
        raise ValueError("Missing raw identity")
    return selected_rows, owners, aliases


def identity(table, source, owners, aliases):
    names = source["raw_identity"]
    if len(names) != 1:
        return "missing_or_multiple_taxonomy_records", [], None
    (name,) = names
    fields = source["raw_collection_fields"]
    state, literal, number = table.literal_identity(
        name["species"], name["strain_designation"], [f["literal"] for f in fields]
    )
    row = dict(source, compilation_row_candidates=literal)
    raw = raw_banks(fields)
    candidates, _ = table.candidate_rows(row, raw, name)
    alternatives = [{"data_row": n, "fields": table.rows[n]} for n in sorted(candidates)]
    if not candidates:
        return "no_candidate", alternatives, None
    if len(candidates) > 1:
        return "competing_compilation_rows", alternatives, None
    (candidate,) = candidates
    if table.species(table.rows[candidate]) != exact(name["species"]):
        return "taxon_name_unmatched", alternatives, None
    if number == candidate:
        # A shared collection spelled compactly may conflict with the literal matches.
        # Delegate that case to the compact matcher, including its two-witness requirement.
        printed = table.rows[number]["culture collection codes"].split("|")
        compact_shared = any(
            "=" not in token
            and token.strip()
            and any(token.strip().startswith(bank) for bank in raw)
            for token in printed
        )
        if not compact_shared:
            for accession in literal[0]["matching_deposits"]:
                bank, code = accession.split(" ", 1)
                source_codes = {
                    parsed[1]
                    for token in printed
                    if (parsed := bank_token(token)) and parsed[0] == bank
                }
                if len({v[0] for v in raw[bank]}) != 1 or source_codes != {code}:
                    return "competing_codes_in_shared_collection", alternatives, None
                if owners.get((bank, code)) != {source["raw_record_indices"][0]}:
                    return "raw_deposit_owner_collision", alternatives, None
            return state, alternatives, {"dataset_row": number, "literal_identity": literal[0]}
    state, witness = table.compact_identity(row, owners, source["type_status"], aliases)
    return state, alternatives, witness


def trace(pair, source, table, owners, aliases):
    status, candidates, witness = identity(table, source, owners, aliases)
    rows = []
    for sign, links in compilation_signs(pair):
        other = "negative" if sign == "positive" else "positive"
        fields = table.rows[witness["dataset_row"]] if witness else {}
        dataset_sign = exact(fields.get("gram status"))
        doi = original_doi(fields.get("article doi", ""))
        if doi == COMPILATION:
            doi = None
        if not witness:
            comparison = "identity_unresolved"
        elif dataset_sign == sign:
            comparison = "matches_compilation_owned_sign"
        elif dataset_sign == other:
            comparison = "matches_comparator_sign"
        else:
            comparison = "missing_or_other_dataset_gram_value"
        for original in pair["originals"][sign]:
            rows.append(
                {
                    "original": original,
                    "bacdive_id": pair["bacdive_id"],
                    "raw_index": pair["raw_index"],
                    "sign": sign,
                    "compilation_links": links,
                    "comparator_originals": pair["originals"][other],
                    "comparator_sign": other,
                    "original_sign_observations": pair["observations"][sign],
                    "comparator_observations": pair["observations"][other],
                    "other_gram_values": pair["other_gram_values"],
                    "raw_identity": source,
                    "identity_status": status,
                    "candidates": candidates,
                    "identity_witness": witness,
                    "dataset_gram_comparison": comparison,
                    "identity_linked_article_doi": doi,
                    "same_sign_article_lead": doi
                    if comparison == "matches_compilation_owned_sign"
                    else None,
                    "raw_record_doi_mentions": pair["record_doi_mentions"],
                    "independent_raw_roles_for_article": [
                        m for m in pair["record_doi_mentions"] if m["normalized_doi"] == doi
                    ],
                }
            )
    return rows


def run(args):
    base = pinned(args.inventory, FULL)
    pilot = pinned(args.inventory_canary, PILOT)["pairs"]
    if len(pilot) != 1 or base["canary_sha256"] != PILOT or pilot[0] not in base["pairs"]:
        raise ValueError("Unexpected inventory pilot")
    previous = private_bytes(args.verified_canary) if args.verified_canary else None
    if previous is not None and hashlib.sha256(previous).hexdigest() != VERIFIED_PILOT:
        raise ValueError("Prior published pilot is required")
    cases = base["pairs"] if previous else pilot
    selected = {p["raw_index"]: p for p in cases if any(compilation_signs(p))}
    with args.dataset.open("rb") as f:
        table = CompactCompilation.read(f, fields=FIELDS)
    identities, owners, aliases = raw_identities(args.raw, selected)
    rows = sorted(
        [r for i, p in selected.items() for r in trace(p, identities[i], table, owners, aliases)],
        key=lambda r: r["original"]["ordinal"],
    )

    def report(phase, records):
        return {
            "phase": phase,
            "inputs": {
                "inventory": FULL,
                "inventory_canary": PILOT,
                "raw": RAW_SHA,
                "dataset": DATASET_SHA,
            },
            "records": records,
            "summary": {
                "originals": len(records),
                "distinct_subjects": len({r["bacdive_id"] for r in records}),
                "identity_status": dict(Counter(r["identity_status"] for r in records)),
                "gram_comparison": dict(Counter(r["dataset_gram_comparison"] for r in records)),
                "identity_linked_article_keys": len(
                    {r["identity_linked_article_doi"] for r in records} - {None}
                ),
                "same_sign_leads": sum(bool(r["same_sign_article_lead"]) for r in records),
                "same_sign_article_keys": len(
                    {r["same_sign_article_lead"] for r in records} - {None}
                ),
            },
            "new_scientific_credit": 0,
            "new_production_credit": 0,
            "new_calibration_credit": 0,
        }

    if len(rows) != (38 if previous else 1):
        raise ValueError("Unexpected number of compilation-owned originals")
    if (
        previous
        and encoded(report("canary", [r for r in rows if r["raw_index"] == pilot[0]["raw_index"]]))
        != previous
    ):
        raise ValueError("Pilot differs from its full-run reproduction")
    result = report("full" if previous else "canary", rows)
    if previous:
        result["verified_canary_sha256"] = VERIFIED_PILOT
    content = encoded(result)
    save_once(args.output, content, allow_existing_identical=False)
    if private_bytes(args.output) != content:
        raise ValueError("Published bytes differ")
    print(hashlib.sha256(content).hexdigest(), json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inventory", "inventory-canary", "raw", "dataset", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--verified-canary", type=Path)
    run(parser.parse_args())
