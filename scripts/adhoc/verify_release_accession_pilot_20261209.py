"""Independently replay the one saved issue 321 accession pilot, 2026-12-09.

Inputs are a reported release row and the pinned raw download. Verify original
collection token, reference ownership, every DOI observation and release identity.
Write an aggregate private readback receipt with the verified report digest.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from bacdive_citation_json_20261208 import load_artifact_json
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_doi_catalog_20261209 import iter_records, source_rows

TOKEN = "KACC 16954"
STRAIN = 140893
DIRECT_REPORT = "b6d60f5ec7f95534e627ff6bb60441dd34d112058ac92f4e5d5d26bb1fbff3c6"
OUTER_KEYS = {
    "format",
    "graph_accession",
    "collection_token",
    "matching_endpoint_roles",
    "evidence_extent",
    "scientific_review_credit",
    "frozen_release_lookup",
    "accession_route",
}


def require(value, message):
    if not value:
        raise ValueError(message)


def independently_find_tokens(index, record):
    external = record.get("External links")
    if isinstance(external, dict):
        entries = [(f"/{index}/External links", external)]
    elif isinstance(external, list):
        entries = [
            (f"/{index}/External links/{n}", obj)
            for n, obj in enumerate(external)
            if isinstance(obj, dict)
        ]
    else:
        return
    for owner_ptr, obj in entries:
        value = obj.get("culture collection no.")
        if isinstance(value, str):
            for span in re.finditer(r"[^,]+", value):
                raw_token = span.group().strip()
                cleaned = re.sub(r'[()"]', "", raw_token).strip()
                if re.sub("[ :]", "-", cleaned) == "KACC-16954":
                    start = value.index(raw_token, span.start(), span.end())
                    yield (
                        owner_ptr,
                        obj,
                        raw_token,
                        {
                            "token_index": value.count(",", 0, start),
                            "character_span": [start, start + len(raw_token)],
                        },
                    )


def verify(raw_path, report_path):
    data = report_path.read_bytes()
    report = load_artifact_json(data)
    require(
        type(report) is dict and set(report) == OUTER_KEYS, "Unexpected accession report fields"
    )
    direct_bytes = (
        json.dumps(report["frozen_release_lookup"], indent=2, sort_keys=True, ensure_ascii=False)
        + "\n"
    ).encode()
    require(
        hashlib.sha256(direct_bytes).hexdigest() == DIRECT_REPORT,
        "Release occurrence or explicit route mismatch",
    )
    require(
        (
            report["format"],
            report["graph_accession"],
            report["collection_token"],
            report["matching_endpoint_roles"],
            report["evidence_extent"],
            report["scientific_review_credit"],
        )
        == (
            "edgemech-release-accession-citations/v1",
            "kgmicrobe.strain:KACC-16954",
            TOKEN,
            ["subject"],
            "accession_and_record_bibliographic_leads",
            0,
        )
        and type(report["scientific_review_credit"]) is int,
        "Saved accession route identity or evidence scope differs",
    )
    source_hits, record_indices, alternatives = [], [], []
    for index, record in iter_records(raw_path):
        if record["General"]["BacDive-ID"] == STRAIN:
            record_indices.append(index)
        for owner_ptr, owner, raw_token, token in independently_find_tokens(index, record):
            if raw_token == TOKEN:
                source_hits.append((index, record, owner_ptr, owner, token))
            else:
                alternatives.append(
                    dict(
                        record_index=index,
                        bacdive_id=record["General"]["BacDive-ID"],
                        collection_field_pointer=owner_ptr + "/culture collection no.",
                        source_token=raw_token,
                        **token,
                    )
                )
    require(
        len(source_hits) == 1 and len(record_indices) == 1,
        "Accession or strain ID is ambiguous in the frozen source",
    )
    index, record, owner_ptr, owner, token = source_hits[0]
    require(record_indices == [index], "Matched record and BacDive strain disagree")
    malformed = []
    observed = source_rows(index, record, malformed)
    require(not malformed, "Unexpected malformed DOI in pilot source")
    expected_dois = sorted(
        (
            {
                "pointer": ptr,
                "role": role,
                "raw_doi": raw,
                "normalized_doi": key,
                "character_span": [start, end],
                "reference_pointer": ref,
                "reference_id": id_,
            }
            for ptr, role, raw, start, end, key, ref, id_ in observed["doi_occurrences"]
        ),
        key=lambda d: (d["pointer"], d["character_span"], d["raw_doi"]),
    )
    owner_ref = owner["@ref"]
    refs = [
        (n, entry)
        for n, entry in enumerate(record["Reference"])
        if str(entry.get("@id")) == str(owner_ref)
    ]
    require(
        len(refs) == 1 and type(owner_ref) is int,
        "Pilot collection owner does not have one identifiable reference",
    )
    n, ref = refs[0]
    ref_ptr = f"/{index}/Reference/{n}"
    linked = [
        obs
        for obs in expected_dois
        if obs["reference_pointer"] == ref_ptr and obs["role"] == "reference_doi"
    ]
    pmid = str(ref.get("pubmed", ref.get("Pubmed-ID")))
    require(
        len(linked) == 1
        and linked[0]["normalized_doi"] == "10.1099/ijsem.0.000893"
        and pmid == "26763907",
        "Pilot linked publication differs",
    )
    reference = {
        "reference_pointer": ref_ptr,
        "reference_entry_raw_id": ref["@id"],
        "pmid": pmid,
        "literal_reference_dois": linked,
        "externally_attributed_malformed_leads": [],
    }
    field = {
        "collection_field_pointer": owner_ptr + "/culture collection no.",
        "token_matches": [token],
        "field_owner_references": [
            {
                "owner_pointer": owner_ptr,
                "reference_id_pointer": owner_ptr + "/@ref",
                "reference_id": str(owner_ref),
                "raw_reference_id": owner_ref,
                "resolution": "unique_reference",
                "reference_candidates": [reference],
            }
        ],
    }
    candidate = {
        "record_index": index,
        "bacdive_id": STRAIN,
        "record_pointer": f"/{index}",
        "catalogue_indices_for_bacdive_id": record_indices,
        "record_doi_observations": expected_dois,
        "record_malformed_doi_leads": [],
        "matched_collection_fields": [field],
    }
    expected = {
        "resolution": "ambiguous_producer_encoding"
        if any(a["record_index"] != index for a in alternatives)
        else "unique_exact_accession",
        "selected_record_pointer": None
        if any(a["record_index"] != index for a in alternatives)
        else f"/{index}",
        "candidate_records": [candidate],
        "producer_encoding_alternatives": alternatives,
        "explicit_locator_overlap": [],
    }
    require(
        json.dumps(report["accession_route"], sort_keys=True)
        == json.dumps(expected, sort_keys=True),
        "Saved accession pointer, bibliography or field-linked reference differs from original source",
    )
    return {
        "ordinal": report["frozen_release_lookup"]["ordinal"],
        "release_occurrence_id": report["frozen_release_lookup"]["occurrence_id"],
        "raw_sha256": report["frozen_release_lookup"]["raw_bacdive_sha256"],
        "report_sha256": hashlib.sha256(data).hexdigest(),
        "matched_records": len(record_indices),
        "other_source_spellings": len(alternatives),
        "resolution": expected["resolution"],
        "matched_collection_fields": 1,
        "record_doi_observations": len(expected_dois),
        "collection_linked_reference_doi_observations": len(linked),
        "verification": "passed",
        "scientific_review_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "lookup", "receipt"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    data = (json.dumps(verify(args.raw, args.lookup), sort_keys=True, indent=2) + "\n").encode()
    save_once(args.receipt, data)
    require(args.receipt.read_bytes() == data, "Saved independent readback differs")
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
