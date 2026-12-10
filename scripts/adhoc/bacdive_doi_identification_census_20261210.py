"""Join the private #522, #526, #531 and independently accepted #670/#675 records.

Emit a private literal-key census, role counts, and separately attributed
acquisition aliases for #321, 2026-12-10. All reads are offline.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_same_item_pmids_20261209 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import ROSTER_SHA, checked_file, require

REGISTRY_SHA = "b6a2f3b07300579d05affa0f207348e3997464de455248c10e7be24f62b9ce13"
IDENTITIES_SHA = "ac8ffc8a7d65eaa58ba2620eab3cbeb32820fb5a269461dfd99361ec864bfefd"
RESOLVER_SHA = "9bf3a6f9b8923eae904cd068411371626d9ce06917fe93dbfdc6f7d4749b9d21"
CANARY_RECEIPT = "a6f7e6aee9f0c2cc30134b7824b290474c6698959cae1170c95b457a4a9d019f"
FULL_RECEIPT = "1b0501f2680945fef94004c9507381673557890200bc85aa3acc98c4f8a0bfab"
CANARY_DOI = "10.1099/ijs.0.02911-0"
ROLES = ("reference_doi", "bibliography_doi")


def read_accepted_med(phase, table_path, receipt_path, selected_digest):
    expected = CANARY_RECEIPT if phase == "canary" else FULL_RECEIPT
    require(selected_digest == expected, "Expected the independently reviewed MED receipt")
    receipt = json.loads(checked_file(receipt_path, expected))
    table = json.loads(gzip.decompress(checked_file(table_path, receipt["table_sha256"])))
    return receipt, table


def aliases_by_literal(identities, resolver):
    require(identities["typed_roster_sha256"] == ROSTER_SHA
            and identities["exact_registry_result_sha256"] == REGISTRY_SHA
            and resolver["citation_identities_sha256"] == IDENTITIES_SHA, "Wrong alias inputs")
    observations = {item["literal"]: item for item in resolver["observations"]}
    result = {}
    for row in identities["rows"]:
        key = row["raw_doi"]
        require(key not in result, "Duplicate literal alias")
        result[key] = {
            "indexed_doi": row["indexed_final_doi"], "indexed_pmid": row["indexed_pmid"],
            "raw_reference_id": row["raw_reference_id"], "raw_items": row["raw_items"],
            "resolver": observations.pop(key), "registry_metadata_sha256": row["registry_metadata_sha256"],
        }
    require(not observations, "Unmatched resolver observations")
    return result


def census(keys, registry, aliases, pairs):
    """Join in the literal-key domain. An externally sourced DOI is never a new row."""
    by_key = defaultdict(dict)
    for pair in pairs:
        doi, pmid = pair["raw_doi"], pair["raw_pmid"]
        require(pmid not in by_key[doi], "Duplicate MED pair")
        by_key[doi][pmid] = pair

    groups, pair_statuses, med_keys, registry_types, registry_states = (Counter() for _ in range(5))
    disposition, matched_med_types = Counter(), Counter()
    mentions = defaultdict(Counter)
    records = {}
    for doi, source in keys.items():
        pmids = source["same_item_pmids"]
        results = by_key.pop(doi, {})
        require(results.keys() == pmids.keys(), "Missing or extra MED pair for literal key")
        roles = {role: source["mentions"].get(role, 0) for role in ROLES}
        item = {"typed_mentions": roles}
        if source["resource_type_from_scheme"] == "StrainInfo dataset":
            require(not pmids and doi not in registry, "Overlapping dataset key")
            group = "straininfo_identifier_pattern"
            identification = "straininfo_scheme_only"
        elif pmids:
            require(doi not in registry, "Overlapping MED and residual key")
            group = "same_item_med"
            # Preserve each native PMID, alongside its own comparison to indexed metadata.
            item["pairs"] = list(results.values())
            statuses = sorted({r["status"] for r in results.values()})
            require(set(statuses) <= {"DOI_MATCH", "INDEXED_DOI_ABSENT", "DOI_DIFFERS", "PMID_NOT_RETURNED"},
                    "Unknown MED status")
            med_keys[" + ".join(statuses)] += 1
            pair_statuses.update(r["status"] for r in results.values())
            if "DOI_MATCH" in statuses:
                identification = "med_exact" if len(statuses) == 1 else "med_exact_with_other_pair_status"
                # MED's free-text publication type can itself contain several terms.
                types = {r.get("indexed_publication_type") or "(unreported)"
                         for r in results.values() if r["status"] == "DOI_MATCH"}
                matched_med_types[" | ".join(sorted(types))] += 1
            else:
                identification = "med_no_exact_doi_confirmation"
        else:
            require(doi in registry, "Missing residual key")
            group = "residual_registry"
            entry = registry[doi]
            state = entry["state"]
            require(state in {"resolved", "missing_at_both_registries", "registry_error"}, "Unknown registry status")
            item["registry_status"] = state
            registry_states[state] += 1
            identification = "registry_unresolved"
            if state == "resolved":
                identification = "registry_exact"
                item["registry_type"] = entry["provider"] + "/" + entry["metadata"]["type"]
                registry_types[item["registry_type"]] += 1
            if doi in aliases:
                require(state == "missing_at_both_registries", "Alias applied outside a literal miss")
                identification = "external_citation_identity_only"
                item["external_citation_identity"] = aliases[doi]
        groups[group] += 1
        disposition[identification] += 1
        mentions[group].update(roles)
        records[doi] = {"group": group, "identification": identification, **item}

    require(not by_key and registry.keys() <= keys.keys() and aliases.keys() <= registry.keys(),
            "Extra MED, registry or alias key")
    summary = {
        "literal_keys": len(records), "keys_by_group": groups, "typed_mentions_by_group": mentions,
        "identification_by_literal": disposition, "matched_med_type_strings_by_key": matched_med_types,
        "same_item_pair_status": pair_statuses, "same_item_key_status_combinations": med_keys,
        "same_item_pairs": sum(pair_statuses.values()), "residual_registry_states": registry_states,
        "residual_registry_types": registry_types, "externally_identified_literals": len(aliases),
        "external_citation_items": sum(len(a["raw_items"]) for a in aliases.values()),
        "external_acquisition_dois_outside_selected_keys": len({a["indexed_doi"] for a in aliases.values()} - keys.keys()),
        "scientific_assessments_added": 0, "calibration_credit": 0, "production_credit": 0,
    }
    return {"summary": summary, "literal_dois": records}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "registry", "identities", "resolver", "med-table", "med-receipt", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--receipt-sha256", required=True, help="Independently accepted #675 receipt hash")
    cli.add_argument("--phase", choices=("canary", "full"), required=True)
    args = cli.parse_args()
    all_keys = json.loads(gzip.decompress(checked_file(args.roster, ROSTER_SHA)))["doi_keys"]
    registry = json.loads(checked_file(args.registry, REGISTRY_SHA))
    require(registry["prior_roster_sha256"] == ROSTER_SHA and registry["phase"] == "full", "Wrong registry scope")
    aliases = aliases_by_literal(json.loads(checked_file(args.identities, IDENTITIES_SHA)),
                                 json.loads(checked_file(args.resolver, RESOLVER_SHA)))
    receipt, table = read_accepted_med(args.phase, args.med_table, args.med_receipt, args.receipt_sha256)
    require(receipt["format"] == "bacdive-med-offline-completeness/v1"
            and receipt["roster_sha256"] == table["roster_sha256"] == ROSTER_SHA,
            "MED receipt or table refers to another source")
    if args.phase == "canary":
        result = census({CANARY_DOI: all_keys[CANARY_DOI]}, {}, {}, table["pairs"])
    else:
        result = census(all_keys, registry["records"], aliases, table["pairs"])
        require(result["summary"]["keys_by_group"] == {
            "straininfo_identifier_pattern": 46260, "same_item_med": 38312, "residual_registry": 99,
        }, "Full population differs from #522")
    summary = result["summary"]
    require(summary["same_item_pair_status"] == receipt["counts_by_pair"]
            and summary["same_item_pairs"] == receipt["unique_source_pairs"]
            and summary["keys_by_group"]["same_item_med"] == receipt["distinct_source_dois"],
            "MED receipt and joined population differ")
    result.update(format="edgemech-bacdive-doi-identification/v1", phase=args.phase, sources={
        "roster": ROSTER_SHA, "registry": REGISTRY_SHA, "identities": IDENTITIES_SHA, "resolver": RESOLVER_SHA,
        "med_table": receipt["table_sha256"], "med_receipt": args.receipt_sha256,
    })
    blob = (json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    publish(args.output, gzip_bytes(blob))


if __name__ == "__main__":
    main()
