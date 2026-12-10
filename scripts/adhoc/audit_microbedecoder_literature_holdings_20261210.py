"""Audit M1 publication holdings for 463 frozen MicrobeDecoder edges (2026-12-10).

Input: frozen occurrences, November title resolutions and retrievals, the #754
primary-article overlay, and a local shared-literature status/list snapshot.
Output: JSON with DOI roles, affected release rows, and verified source digests.
Only publication availability is measured. The audit never contacts a provider.
"""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from find_cached_bacdive_publications_20261209 import matching_objects

from edgemech.literature_cache import EXTRACTOR, LiteratureCache, abstract_text, full_text
from edgemech.literature_probe import matching_record

INPUTS = {
    "occurrences": ("literature-cohort-full-v2-20261109/occurrences.json",
                    "06436e6f4243692805f7b9d40d241316ad27566e33900f1f974fddc4620ced2f"),
    "resolutions": ("full-snapshot-review-ledger-20261109/tier2-source-citation-resolution-20261111.json",
                    "6cd06e897902c6dd0b260612d10397bfc367c1586d8ce3c879132e09db7b2791"),
    "retrievals": ("literature-retrieval-v2-full-20261110/documents.json",
                   "6639f0c57578f77ee0d4833ea351c18c3ceb64057f3073baee26b7fadc4235de"),
}
OVERLAY_SHA = "2f81e14272689158cbda5bdc4bed08a5a8db84d8eca2d0e613fbb8a455eb166b"
STATUS_SHA = "838cfb5ce64a5e72ed235256b1dba72232c053efb3bb381eac6db0bee7d9a4ab"
CATALOG_SHA = "864950cc237c47757b4915e76eab79a62f8b735a890727e6923fe4d156fbee97"


def read_json(path, expected=None):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected and digest != expected:
        raise ValueError(f"Unexpected input digest for {path.name}")
    return json.loads(raw), digest


def citation_rows(occurrences, resolutions, overlay):
    """Preserve the original candidate, its source role, and the proposed replacement."""
    candidates = {r["source_citation"]: r["resolved_doi"] for r in resolutions["resolutions"]}
    corrections = {}
    for proposal in overlay["proposals"]:
        for original in proposal["originals"]:
            corrections[original["occurrence_id"]] = (
                original["row_sha256"], proposal["historical_candidate"]["doi"],
                proposal["proposed_primary"]["doi"],
            )
    by_doi = defaultdict(lambda: defaultdict(list))
    for row in occurrences:
        number = row["row_number"]
        if row["references"]:
            reference, = row["references"]
            role = "literal"
        else:
            reference = candidates[row["fields"]["source_citation"]]
            role = "historical_title_match"
        if not reference.startswith("doi:"):
            raise ValueError(f"Expected a DOI for occurrence {number}")
        doi = reference[4:].casefold()
        correction = corrections.pop(row["occurrence_id"], None)
        if correction:
            row_hash, old, proposed = correction
            if row_hash != row["row_sha256"] or old != doi or role != "historical_title_match":
                raise ValueError(f"Correction is bound to a different occurrence: {number}")
            by_doi[proposed]["proposed_primary"].append(number)
            role = "historical_correction_notice"
        by_doi[doi][role].append(number)
    if corrections:
        raise ValueError("Correction contains an original outside this cohort")
    return by_doi


def replay(entry, cache):
    """Verify the retained provider response and reproduce the actual v2 text."""
    def read_response(response):
        raw = cache.raw(response)
        if len(raw) != response["response_bytes"] or hashlib.sha256(raw).hexdigest() != response["response_sha256"]:
            raise ValueError("Provider response differs from the acquisition receipt")
        return raw

    doi = entry["reference"].removeprefix("doi:")
    metadata = entry["metadata"]
    record = matching_record(json.loads(read_response(metadata)), "doi", doi)
    if record is None or any(record.get(key) != entry[key] for key in ("doi", "pmid", "pmcid", "title")):
        raise ValueError(f"Unbound November metadata for {doi}")
    verified = []
    for document in entry["documents"]:
        response = document["response"]
        kind = document["kind"]
        if document["extractor"] != EXTRACTOR:
            raise ValueError("Unexpected historical text extractor")
        if kind == "abstract" and response == metadata:
            recovered = abstract_text(record["abstractText"])
        elif kind == "oa_fulltext" and record.get("isOpenAccess") == "Y" and response == entry["fulltext_retrieval"]:
            recovered = full_text(read_response(response), record["pmcid"])
        else:
            raise ValueError(f"Unexpected response binding for {doi}")
        digest = hashlib.sha256(recovered.encode()).hexdigest()
        if not recovered or recovered != document["text"] or digest != document["text_sha256"]:
            raise ValueError(f"Historical text replay mismatch for {doi}")
        verified.append({"kind": kind, "text_sha256": digest, "response_sha256": response["response_sha256"]})
    return {"status": entry["status"], "metadata_sha256": metadata["response_sha256"], "documents": verified}


def availability_counts(rows):
    """Count distinct DOI keys and physical originals by actual available text depth."""
    totals = {}
    for population in ("managed", "archived", "combined"):
        keys = defaultdict(set)
        originals = defaultdict(set)
        for row in rows:
            kinds = set()
            if population in {"managed", "combined"}:
                kinds.update(obj["kind"] for obj in row["managed_records"]
                             if obj["state"] == "verified_local_bytes" and obj["doi_alias_count"] == 1)
            if population in {"archived", "combined"} and row["november_retrieval"]:
                kinds.update(doc["kind"] for doc in row["november_retrieval"]["documents"])
            for label, accepted in (("article_or_abstract", {"abstract", "pdf", "fulltext", "oa_fulltext"}),
                                    ("article_body", {"pdf", "fulltext", "oa_fulltext"})):
                if kinds & accepted:
                    keys[label].add(row["doi"])
                    # Keep a saved correction notice from counting as the primary paper.
                    for role, numbers in row["occurrences_by_role"].items():
                        if role != "historical_correction_notice":
                            originals[label].update(numbers)
        totals[population] = {
            depth: {"doi_keys": len(keys[depth]), "distinct_originals_with_candidate_text": len(originals[depth])}
            for depth in ("article_or_abstract", "article_body")
        }
    return totals


def audit(workspace, overlay_path, catalog_dir, only):
    inputs = {name: read_json(workspace / path, digest)[0] for name, (path, digest) in INPUTS.items()}
    overlay, overlay_sha = read_json(overlay_path, OVERLAY_SHA)
    by_doi = citation_rows(inputs["occurrences"], inputs["resolutions"], overlay)
    selected = {only} if only else set(by_doi)
    if not selected <= by_doi.keys():
        raise ValueError("Requested DOI is outside the cohort and corrections")
    status, status_sha = read_json(catalog_dir / "library-status.json", STATUS_SHA)
    catalog, catalog_sha = read_json(catalog_dir / "library-catalog.json", CATALOG_SHA)
    if status["status"] != "ok" or status["catalog_records"] != len(catalog):
        raise ValueError("Catalog/status snapshot is incomplete")
    objects = defaultdict(list)
    for obj in matching_objects(Path(status["root"]), catalog, selected):
        for doi in obj["matching_dois"]:
            objects[doi].append(obj)
    cache_path = workspace / "literature-cache-20261109"
    if not cache_path.is_dir():
        raise ValueError("Missing historical provider cache")
    cache = LiteratureCache(cache_path)
    historical = {r["reference"][4:]: r for r in inputs["retrievals"]}
    rows = []
    for doi in sorted(selected):
        archive = replay(historical[doi], cache) if doi in historical else None
        rows.append({"doi": doi, "occurrences_by_role": by_doi[doi], "managed_records": objects[doi],
                     "november_retrieval": archive})
    return {"host": status["node"], "catalog_sha256": catalog_sha, "status_sha256": status_sha,
            "frozen_inputs": {key: value[1] for key, value in INPUTS.items()},
            "overlay_sha256": overlay_sha, "availability": availability_counts(rows), "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--primary-overlay", type=Path, required=True)
    parser.add_argument("--catalog-dir", type=Path, required=True)
    parser.add_argument("--only-doi")
    args = parser.parse_args()
    print(json.dumps(audit(args.workspace, args.primary_overlay, args.catalog_dir, args.only_doi), indent=2))
