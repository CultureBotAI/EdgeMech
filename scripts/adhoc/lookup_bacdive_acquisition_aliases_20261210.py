"""Read externally identified acquisition IDs for the six #531 raw items, 2026-12-10.

Join the frozen #324 occurrence lookup, #402 preferred witnesses and #531
bibliographic decisions. Save the prior lookup intact plus separately sourced
acquisition matches. All inputs and outputs are local; no provider is queried.
"""

import argparse
import json
from bisect import bisect_left
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bacdive_doi_release_witnesses_20261209 import MENTIONS
from bacdive_same_item_pmids_20261209 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup

IDENTITIES = "ac8ffc8a7d65eaa58ba2620eab3cbeb32820fb5a269461dfd99361ec864bfefd"
RESOLVER = "9bf3a6f9b8923eae904cd068411371626d9ce06917fe93dbfdc6f7d4749b9d21"
MANIFEST = "89b8c8ecf7001752a3b79f6e5ce720922f6dc2d80895bfae226a29b3120251a6"
ORIGINALS = "1bf2800aa286b647b0ea364477506a8389d52b4737afb174ca4b0fb7afa9b70d"


def source_items(identity_dir, witness_dir, proof_path):
    decisions = json.loads(checked(identity_dir / "CITATION-IDENTITIES.json", IDENTITIES))
    resolver = json.loads(checked(identity_dir / "RESOLVER-READBACK.json", RESOLVER))
    manifest = json.loads(checked(witness_dir / "manifest.json", MANIFEST))
    proof = json.loads(checked(proof_path, ORIGINALS))
    if resolver["citation_identities_sha256"] != IDENTITIES or proof["manifest_sha256"] != MANIFEST:
        raise ValueError("Inconsistent source authorities")
    redirects = {entry["literal"]: entry for entry in resolver["observations"]}
    assignments = {}
    for decision in decisions["rows"]:
        for target in decision["raw_items"]:
            pointer = target["doi_pointer"]
            assignments[pointer] = (target["bacdive_id"], decision, redirects[decision["raw_doi"]])
    data = checked(witness_dir / "mentions.parquet", manifest["mentions"]["sha256"])
    records = pq.read_table(pa.BufferReader(data), filters=[("pointer", "in", list(assignments))])
    if records.schema != MENTIONS or sorted(records["pointer"].to_pylist()) != sorted(assignments):
        raise ValueError("Incomplete or duplicate selected source mentions")
    result = {}
    for witness in records.to_pylist():
        pointer = witness["pointer"]
        strain, decision, redirect = assignments[pointer]
        ref = decision["raw_reference_id"]
        if not (
            witness["bacdive_id"] == strain
            and witness["role"] == "reference_doi"
            and pointer.startswith(f"/{witness['record_index']}/Reference/")
            and witness["reference_pointer"] == pointer.rsplit("/", 1)[0]
            and witness["reference_id"] == str(ref)
            and witness["raw_reference_id_json"] == json.dumps(ref)
            and witness["raw_token"] == witness["normalized_doi"] == decision["raw_doi"]
        ):
            raise ValueError("Reviewed raw citation and typed catalogue witness differ")
        result[pointer] = (witness, decision, redirect)
    return result


def acquisition_matches(report, items):
    """Restrict each new identifier to the exact source record, parent, role and literal."""
    if report["scope_disposition"] != "eligible":
        return []
    matches = []
    for strain in report["strains"]:
        if strain["resolution"] != "unique_raw_record":
            continue
        for record in strain["records"]:
            for mention in record["doi_occurrences"]:
                item = items.get(mention["pointer"])
                if item is None:
                    continue
                witness, decision, redirect = item
                if not (
                    record["record_pointer"] == f"/{witness['record_index']}"
                    and strain["bacdive_id"] == witness["bacdive_id"]
                    and mention["reference_pointer"] == witness["reference_pointer"]
                    and mention["reference_id"] == witness["reference_id"]
                    and mention["role"] == witness["role"]
                    and mention["raw_doi"] == witness["raw_token"]
                    and mention["normalized_doi"] == witness["normalized_doi"]
                    and mention["character_span"] == [witness["start_char"], witness["end_char"]]
                ):
                    raise ValueError("Occurrence catalogue item differs from original witness")
                indexed = decision["indexed_final_doi"]
                matches.append(
                    {
                        "raw_mention": mention,
                        "raw_bacdive_id": strain["bacdive_id"],
                        "raw_reference_id_json": witness["raw_reference_id_json"],
                        "resolver_observation": redirect,
                        "identification_basis": decision["interpretation"],
                        "external_acquisition": {
                            "doi": indexed,
                            "pmid": decision["indexed_pmid"],
                            "pubmed_url": decision["pubmed_url"],
                            "registry_metadata_sha256": decision["registry_metadata_sha256"],
                        },
                        "same_record_indexed_key_mentions": [
                            entry
                            for entry in record["doi_occurrences"]
                            if entry["normalized_doi"] == indexed
                        ],
                    }
                )
    return matches


def read_occurrence(reader, ordinal, expected_id, items):
    native = reader.lookup(ordinal, expected_id)
    shard = bisect_left(reader.ends, ordinal)
    table, _ = reader.shard(shard)
    offset = ordinal - reader.census["partitions"][shard]["first_row"]
    raw = table["source_row"][offset].as_py()
    fields = dict(
        zip(reader.census["source"]["header"], raw.decode().rstrip("\r\n").split("\t"), strict=True)
    )
    aliases = acquisition_matches(native, items)
    for witness, _, _ in items.values():
        if witness["release_ordinal"] != ordinal:
            continue
        role = witness["locator_role"]
        token = fields[role].split("|")[witness["locator_token_index"]]
        if not (
            witness["occurrence_id"] == native["occurrence_id"]
            and witness["row_sha256"] == native["row_sha256"]
            and token[witness["locator_start_char"] : witness["locator_end_char"]]
            == witness["locator_token"]
            and {
                "release_field": role,
                "bacdive_id": witness["bacdive_id"],
                "token_index": witness["locator_token_index"],
            }
            in native["release_locators"]
            and any(match["raw_mention"]["pointer"] == witness["pointer"] for match in aliases)
        ):
            raise ValueError("Preferred original or its literal source locator differs")
    return {
        "original": {key: fields[key] for key in ("subject", "predicate", "object")},
        "native_lookup": native,
        "acquisition_matches": aliases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "identities",
        "witnesses",
        "original-readback",
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "out",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--ordinal", type=int)
    mode.add_argument(
        "--source-pointer", help="Select one canonical eligible witness by complete raw DOI pointer"
    )
    mode.add_argument("--all-witnesses", action="store_true")
    parser.add_argument("--occurrence-id", help="Required identity when supplied with --ordinal")
    args = parser.parse_args()
    items = source_items(args.identities, args.witnesses, args.original_readback)
    if args.ordinal is not None:
        selected = [(args.ordinal, args.occurrence_id)]
    else:
        if args.occurrence_id is not None:
            parser.error("--occurrence-id requires --ordinal")
        if args.source_pointer is not None and args.source_pointer not in items:
            parser.error("source pointer is outside the six reviewed source objects")
        pointers = [args.source_pointer] if args.source_pointer is not None else items
        selected = sorted(
            {(items[p][0]["release_ordinal"], items[p][0]["occurrence_id"]) for p in pointers}
        )
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        rows = [read_occurrence(reader, ordinal, expected, items) for ordinal, expected in selected]
    out = {
        "schema": "edgemech-bacdive-external-acquisition-lookup/v1",
        "authorities": {
            "bibliographic_decisions": IDENTITIES,
            "resolver_observations": RESOLVER,
            "mention_witness_manifest": MANIFEST,
            "original_readback": ORIGINALS,
        },
        "occurrences": rows,
        "scope": "External identifiers locate candidate reading. Citation membership does not establish support for a graph assertion.",
        "calibration_credit": 0,
        "scientific_credit": 0,
        "production_credit": 0,
    }
    data = (
        json.dumps(out, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()
    publish(args.out, data)
    print(digest(data), len(rows), sum(len(row["acquisition_matches"]) for row in rows))


if __name__ == "__main__":
    main()
