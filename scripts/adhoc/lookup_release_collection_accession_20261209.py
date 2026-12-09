"""Issue 321, 2026-12-09. Prepare citation leads for one identified release accession.

Read one eligible census row, the frozen BacDive download, catalogue and verifier.
Write one private JSON report containing identifier and bibliographic provenance.
"""

import argparse
import hashlib
import json
import re
from bisect import bisect_left
from pathlib import Path

from catalog_bacdive_dois_20261209 import pointer, ref_key, references
from lookup_release_bacdive_citations_20261209 import open_lookup, record_citations
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import accession_slug, iter_records, raw_accessions

# Only collection + integer forms encode reversibly under the producer's space-to-hyphen rule.
ACCESSION = re.compile(r"[A-Z][A-Z0-9]* [1-9][0-9]*", re.ASCII)


def graph_endpoints(reader, ordinal, accession):
    if not ACCESSION.fullmatch(accession):
        raise ValueError("Expected one exact collection accession with a positive integer number")
    curie = "kgmicrobe.strain:" + accession_slug(accession)
    shard = bisect_left(reader.ends, ordinal)
    table, _ = reader.shard(shard)
    row = table.slice(ordinal - reader.census["partitions"][shard]["first_row"], 1).to_pylist()[0]
    fields = row["source_row"].decode().removesuffix("\n").removesuffix("\r").split("\t")
    header = reader.census["source"]["header"]
    matches = [name for name in ("subject", "object") if fields[header.index(name)] == curie]
    if not matches:
        raise ValueError("Exact collection accession does not encode a frozen release endpoint")
    return curie, matches


def matches(field, accession):
    """Preserve token indices and Unicode character offsets in the original scalar."""
    start = 0
    for i, segment in enumerate(field.split(",")):
        literal = segment.strip()
        if literal == accession:
            position = start + len(segment) - len(segment.lstrip())
            yield {"token_index": i, "character_span": [position, position + len(literal)]}
        start += len(segment) + 1


def numeric_pmid(entry):
    value = entry.get("pubmed", entry.get("Pubmed-ID"))
    return (
        str(value)
        if type(value) in (int, str) and re.fullmatch("[1-9][0-9]*", str(value))
        else None
    )


def reference_links(index, raw_record, owner_pointer, owner, citations):
    if "@ref" not in owner:
        return []
    entries = references(raw_record)
    token = owner["@ref"]
    locations = (
        [(f"{owner_pointer}/@ref/{n}", v) for n, v in enumerate(token)]
        if isinstance(token, list)
        else [(owner_pointer + "/@ref", token)]
    )
    links = []
    for loc, raw_id in locations:
        key = ref_key(raw_id)
        alternatives = []
        for path, entry in entries.items():
            if key is None or ref_key(entry.get("@id")) != key:
                continue
            ref_ptr = pointer(index, path)
            dois = [
                d
                for d in citations["doi_occurrences"]
                if d["role"] == "reference_doi" and d["reference_pointer"] == ref_ptr
            ]
            leads = [
                d
                for d in citations["malformed_source_doi_leads"]
                if d["source_reference_pointer"] == ref_ptr
            ]
            alternatives.append(
                {
                    "reference_pointer": ref_ptr,
                    "reference_entry_raw_id": entry["@id"],
                    "pmid": numeric_pmid(entry),
                    "literal_reference_dois": dois,
                    "externally_attributed_malformed_leads": leads,
                }
            )
        resolution = (
            "unique_reference"
            if len(alternatives) == 1
            else ("ambiguous_reference" if alternatives else "unresolved_reference")
        )
        links.append(
            {
                "owner_pointer": owner_pointer,
                "reference_id_pointer": loc,
                "reference_id": key,
                "raw_reference_id": raw_id if key is not None else None,
                "resolution": resolution,
                "reference_candidates": alternatives,
            }
        )
    return links


def accession_route(db, records, malformed, accession, direct_ids):
    candidates = []
    for index, record in records:
        fields = []
        for ptr, text, owner in raw_accessions(record, index):
            tokens = list(matches(text, accession))
            if tokens:
                fields.append((ptr, owner, tokens))
        if not fields:
            continue
        strain = record["General"]["BacDive-ID"]
        same_id = [
            row[0]
            for row in db.execute(
                "SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index",
                (strain,),
            )
        ]
        if index not in same_id:
            raise ValueError(
                "Original raw record does not match verified catalogue record identity"
            )
        citations = record_citations(db, index, malformed.get((index, strain), []))
        field_hits = []
        for ptr, owner, tokens in fields:
            parent = ptr.rsplit("/", 1)[0]
            field_hits.append(
                {
                    "collection_field_pointer": ptr,
                    "token_matches": tokens,
                    "field_owner_references": reference_links(
                        index, record, parent, owner, citations
                    ),
                }
            )
        candidates.append(
            {
                "bacdive_id": strain,
                "record_index": index,
                "record_pointer": f"/{index}",
                "catalogue_indices_for_bacdive_id": same_id,
                "matched_collection_fields": field_hits,
                "record_doi_observations": citations["doi_occurrences"],
                "record_malformed_doi_leads": citations["malformed_source_doi_leads"],
            }
        )
    resolution = "unmatched"
    selected = None
    if candidates:
        if len(candidates) > 1 or len(candidates[0]["catalogue_indices_for_bacdive_id"]) > 1:
            resolution = "ambiguous_raw_records"
        elif direct_ids and direct_ids != {candidates[0]["bacdive_id"]}:
            resolution = "conflicts_with_explicit_locator"
        else:
            resolution = "unique_exact_accession"
            selected = candidates[0]["record_pointer"]
    return {
        "resolution": resolution,
        "selected_record_pointer": selected,
        "candidate_records": candidates,
    }


def run(reader, raw, ordinal, expected_id, accession):
    explicit = reader.lookup(ordinal, expected_id)
    if explicit["scope_disposition"] != "eligible":
        raise ValueError("Accession pilot requires an eligible release occurrence")
    curie, roles = graph_endpoints(reader, ordinal, accession)
    direct_ids = {x["bacdive_id"] for x in explicit["release_locators"]}
    route = accession_route(reader.db, iter_records(raw), reader.malformed, accession, direct_ids)
    return {
        "format": "edgemech-release-accession-citations/v1",
        "frozen_release_lookup": explicit,
        "graph_accession": curie,
        "collection_token": accession,
        "matching_endpoint_roles": roles,
        "accession_route": route,
        "evidence_extent": "accession_and_record_bibliographic_leads",
        "scientific_review_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "catalog", "verifier-receipt", "raw", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ordinal", type=int, required=True)
    parser.add_argument("--occurrence-id", required=True)
    parser.add_argument("--accession", required=True)
    args = parser.parse_args()
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        report = run(reader, args.raw, args.ordinal, args.occurrence_id, args.accession)
    data = (json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Saved accession lookup differs from verified input")
    print(report["accession_route"]["resolution"], hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
