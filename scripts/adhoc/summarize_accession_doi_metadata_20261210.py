"""Reproduce the #546 accession key, same-item PMID and registry census for #548.

Read four frozen private products from #393, #522, #526 and #533. Save a
private compressed key-level table and summary, with no corpus or network access.
"""

import argparse
import gzip
from collections import Counter
from pathlib import Path

from lookup_accession_citation_aliases_20261210 import ALIASES, publish
from lookup_saved_accession_citations_20261209 import checked, digest, encoded, load_artifact_json

ACCESSION_KEYS = "44d1a5516aa27295764d52a8ff3b651d188dcc902eac8ce31214b3e0836d1a06"
SAME_ITEM = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"
REGISTRY = "b6a2f3b07300579d05affa0f207348e3997464de455248c10e7be24f62b9ce13"


def classify(roles, items, registry, aliases, only=None):
    keys = set(roles["reference_doi"]) | set(roles["bibliography_doi"])
    if only is not None and only not in keys:
        raise ValueError("Requested DOI is outside the typed accession roster")
    counts, types, pmids, rows = Counter(), Counter(), set(), []
    for doi in sorted(keys if only is None else {only}):
        item = items[doi]
        identifiers = sorted(item["same_item_pmids"])
        resource, triage = item["resource_type_from_scheme"], item["metadata_triage"]
        counts[resource, triage] += 1
        pmids.update(identifiers)
        reg = registry.get(doi)
        needs_registry = resource == "unclassified" and not identifiers
        if bool(reg) != needs_registry:
            raise ValueError("Unexpected registry scope for the raw citation metadata")
        row = {
            "doi": doi,
            "resource_scheme": resource,
            "global_item_triage": triage,
            "global_same_item_pmids": identifiers,
        }
        if reg:
            status = reg["state"]
            row["registry_state"] = status
            if status == "resolved":
                row["registry_type"] = reg["metadata"]["type"]
            elif status != "missing_at_both_registries":
                raise ValueError("Unexpected registry state")
            types[status, row.get("registry_type")] += 1
        if doi in aliases:
            index_doi, index_pmid = aliases[doi]
            row["externally_identified"] = {
                "doi": index_doi,
                "pmid": index_pmid,
                "indexed_doi_in_accession_typed_keys": index_doi in keys,
            }
        rows.append(row)
    return {
        "rows": rows,
        "counts": {
            "accession_typed_doi_keys_examined": len(rows),
            "global_distinct_same_item_pmids": len(pmids),
            "resource_and_raw_item_triage": [
                {"resource_scheme": r, "metadata_triage": t, "keys": n}
                for (r, t), n in sorted(counts.items())
            ],
            "registry_results": [
                {"state": state, "type": kind, "keys": n}
                for (state, kind), n in sorted(types.items())
            ],
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("accession-keys", "same-item", "registry", "aliases", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--doi")
    mode.add_argument("--all", action="store_true")
    args = parser.parse_args()
    records = load_artifact_json(checked(args.accession_keys, ACCESSION_KEYS))["result"]
    items = load_artifact_json(gzip.decompress(checked(args.same_item, SAME_ITEM)))["doi_keys"]
    registry = load_artifact_json(checked(args.registry, REGISTRY))["records"]
    sources = load_artifact_json(checked(args.aliases, ALIASES))
    aliases = {}
    for occurrence in sources["occurrences"]:
        for match in occurrence["acquisition_matches"]:
            raw = match["raw_mention"]["normalized_doi"]
            indexed = match["external_acquisition"]
            pair = indexed["doi"], indexed["pmid"]
            if aliases.setdefault(raw, pair) != pair:
                raise ValueError("Conflicting external DOI/PMID for reviewed source")
    report = classify(records["identifiers_by_role"], items, registry, aliases, args.doi)
    report.update(
        schema="accession-key-metadata-v1",
        doi_filter=args.doi,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
        source_sha256={
            "accession_keys": ACCESSION_KEYS,
            "same_item": SAME_ITEM,
            "registry": REGISTRY,
            "acquisition_aliases": ALIASES,
        },
    )
    raw = gzip.compress(encoded(report), mtime=0)
    publish(args.out, raw)
    print(digest(raw))


if __name__ == "__main__":
    main()
