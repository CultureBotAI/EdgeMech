"""Count additional article DOI leads from #367 and reopen one bibliographic pilot, 2026-12-09.

Read the two pinned private occurrence streams, retained BacDive array, frozen
release and historical membership index. Write a private receipt for one
source-only pilot and the aggregate counts. No article content is fetched.
"""
import argparse
import json
import zlib
from pathlib import Path

from bacdive_shape_references_20261209 import _key
from check_bacdive_shape_keywords_20261209 import edge_rows, require
from kg_microbe_curation.identity import occurrence_id
from link_bacdive_cell_shape_citations_20261209 import (
    RAW_SHA,
    RELEASE,
    SCOPE,
    checked,
    digest,
    encoded,
    is_eligible,
    masks,
    save_once,
)
from trace_ijsem_shape_original_dois_20261209 import dereference
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries

PROJECTION = "344725c90b4ce5e4c0ebe85a387081aaeec8cc1287367cfd2c06af51ec22fea4"
DIRECT = "8487325980a7ef76357b3b8e246d492b9b1eb80d3015a0021278b22c67a87da7"
HISTORY = "69b39e206edebedf1d06696b87285b879c775e1fd0796c61156c799057a4ecd3"
ORDINAL = 3221149
DOI = "10.1099/ijs.0.65593-0"


def typed_targets(row):
    for observations in row["raw_cross_references_by_compiler_owner"].values():
        for observation in observations:
            if observation["state"] == "unique_target":
                target, = observation["targets"]
                for token in target["doi_leads"]:
                    if token["role"] in {"bibliography_doi", "reference_doi"}:
                        yield token["normalized_doi"]


def count(rows, pairs):
    direct_pairs = {(row["row_number"], row["normalized_doi"]) for row in pairs}
    direct_dois = {doi for _, doi in direct_pairs}
    computed = {r["computed_original_article_doi"] for r in rows if r["computed_original_article_doi"]}
    raw_only = {(r["row_number"], d) for r in rows if not r["computed_original_article_doi"] for d in typed_targets(r)}
    raw_dois = {d for _, d in raw_only}
    extra_pairs = raw_only - direct_pairs
    return {
        "compiler_family_occurrences": len(rows), "computed_doi_keys": len(computed),
        "raw_only_occurrences": len({n for n, _ in raw_only}), "raw_only_pairs": len(raw_only),
        "raw_only_doi_keys": len(raw_dois), "absent_from_computed_dois": len(raw_dois - computed),
        "computed_and_raw_only_union": len(computed | raw_dois),
        "direct_all_shape_doi_keys": len(direct_dois), "absent_from_direct_dois": len(raw_dois - direct_dois),
        "extra_pairs_over_direct_pairs": len(extra_pairs), "already_attached_directly_to_same_row": len(raw_only & direct_pairs),
        "union_of_all_three_doi_rosters": len(direct_dois | computed | raw_dois),
    }, sorted((n, doi) for n, doi in extra_pairs if doi not in direct_dois)


def history(root, number, oid):
    index = json.loads(checked(root / "ordinal-index-full/manifest.json", HISTORY))
    part, = (p for p in index["partitions"] if p["first"] <= number <= p["last"])
    blob = zlib.decompress(checked(root / "ordinal-index-full" / part["file"], part["sha256"]))
    require(digest(blob) == part["uncompressed_sha256"] and index["release_manifest_sha256"] == RELEASE, "Wrong history")
    ledger = json.loads(checked(root / "historical-candidates.json", index["candidate_ledger_sha256"]))
    quote_sha = "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55"
    quotes = json.loads(checked(root / "historical-quote-release-full.json", quote_sha))
    byte = blob[number - part["first"]]
    enc = index["encoding"]
    require(not (byte & (enc["historical_candidate_bit"] | enc["historical_ten_quote_bit"])) and
            oid not in ledger["candidate_union_ids"] and all(r["occurrence_id"] != oid for r in quotes["exact_release_links"]),
            "Prior candidate or quote membership found")
    return {"index_sha256": HISTORY, "candidate_ledger_sha256": index["candidate_ledger_sha256"],
            "ten_quote_sha256": quote_sha, "partition_sha256": part["sha256"],
            "historical_candidates_and_ten_quote_hits": 0, "formal_unreviewed_status_established": False}


def check_pilot(row, raw):
    idx, = row["raw_record_indices"]
    record, = (r for i, r in iter_records(raw) if i == idx)
    compiler, = row["literal_compiler_source_paths"]
    require(record["General"]["BacDive-ID"] == row["bacdive_id"], "Wrong retained strain")
    refs = list(nested_entries(record, "Reference", f"/{idx}"))
    def resolve(source_pointer):
        value = dereference(record, idx, source_pointer)
        entry, = ((p, e) for p, e in refs if _key(e.get("@id")) == _key(value) and _key(value) is not None)
        return value, entry
    owner_id, (owner_ptr, owner) = resolve(compiler["ref_pointer"])
    require(owner_ptr == compiler["reference_pointer"] and owner["doi/url"].lower() == compiler["normalized_doi"]
            == "10.1128/msphere.00237-17", "Wrong bibliography owner")
    relation, = row["raw_cross_references_by_compiler_owner"][owner_ptr]
    require(relation["pointer"] == owner_ptr + "/ID_cross_reference" and relation["state"] == "unique_target",
            "Different cross-reference")
    target_id, (target_ptr, ref) = resolve(relation["pointer"])
    target, = relation["targets"]
    token, = target["doi_leads"]
    require(target_id == relation["literal"] == target["raw_reference_id"] and target_ptr == target["reference_pointer"]
            and token["role"] == "reference_doi" and token["pointer"] == target_ptr + "/doi~1url"
            and ref["doi/url"][token["start_char"]:token["end_char"]] == token["raw_token"] == DOI,
            "Wrong literal target DOI")
    independent = []
    for link_ptr, external in nested_entries(record, "External links", f"/{idx}"):
        for ptr, item in nested_entries(external, "literature", link_ptr):
            if str(item.get("DOI", "")).strip().lower() == DOI:
                independent.append({"doi_pointer": ptr + "/DOI", "doi": item["DOI"],
                                    "bibliographic_identifiers": {k: v for k, v in item.items()
                                        if k.casefold().replace("-", "").replace("_", "") in {"pubmed", "pubmedid", "pmid"}}})
    require(len(independent) == 1, "Separate strain bibliography does not confirm this article DOI")
    require(ref["pubmed"] == 18450711 and independent[0]["bibliographic_identifiers"] == {"Pubmed-ID": "18450711"},
            "References do not confirm the same bibliographic PMID")
    candidate, = row["compilation_row_candidates"]
    require(row["computed_original_article_doi"] is None and row["disposition"] == "absent_or_incompatible_literal_cell_shape"
            and candidate["fields"]["article doi"].strip().lower() == DOI and candidate["same_taxon_name"]
            and candidate["same_designation"] and len(candidate["matching_deposits"]) == 3,
            "Changed bibliographic agreement or original shape hold")
    return {"ordinal": row["row_number"], "occurrence_id": row["occurrence_id"], "release_row_sha256": row["row_sha256"],
            "raw_record_index": idx, "bacdive_id": row["bacdive_id"], "raw_sha256": RAW_SHA,
            "field_pointer": compiler["field_pointer"], "field_ref_pointer": compiler["ref_pointer"],
            "compiler_id": owner_id, "compiler_reference_pointer": owner_ptr, "compiler_doi": compiler["normalized_doi"],
            "cross_reference_pointer": relation["pointer"], "target_id": target_id, "target_doi": token,
            "target_pubmed_pointer": target_ptr + "/pubmed", "target_pubmed_literal": ref["pubmed"],
            "target_bibliographic_field_names": sorted(ref.keys()), "separate_raw_record_bibliography": independent,
            "figshare_v3_data_row": candidate["data_row"], "matching_collection_numbers": len(candidate["matching_deposits"]),
            "figshare_candidate_doi": candidate["fields"]["article doi"], "computed_doi": None,
            "source_disposition": row["disposition"], "paper_content_inspected": False}


def run(kg, root, output):
    rows = [json.loads(x) for x in checked(root / "compiler-shape-primary-full-v2/occurrences.jsonl", PROJECTION).splitlines()]
    pairs = [json.loads(x) for x in checked(root / "bacdive-shape-paper-reuse-full/pairs.jsonl", DIRECT).splitlines()]
    counts, eligible = count(rows, pairs)
    require(eligible[0] == (ORDINAL, DOI), "Pilot is no longer the first novel ordinal")
    row, = (r for r in rows if r["row_number"] == ORDINAL)
    pilot = check_pilot(row, kg / "data/raw/bacdive_strains.json")
    release_dir = kg / "data/merged/20260929"
    manifest = json.loads(checked(release_dir / "manifest.json", RELEASE))
    sha = manifest["members"]["merged-kg_edges.tsv"]["sha256"]
    _, original = edge_rows(release_dir / "merged-kg_edges.tsv", sha, {ORDINAL})
    row_sha, edge = original[ORDINAL]
    oid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=sha,
                        row_number=ORDINAL, row_sha256=row_sha)
    require(row_sha == row["row_sha256"] and oid == row["occurrence_id"] and
            edge[b"subject"] == f"kgmicrobe.strain:bacdive_{row['bacdive_id']}".encode() and
            edge[b"object"] == row["object"].encode() and is_eligible(masks(root / "selected-review-scope-v1", sha), ORDINAL),
            "Wrong or excluded release row")
    report = {"projection_sha256": PROJECTION, "direct_pairs_sha256": DIRECT, "release_manifest_sha256": RELEASE,
              "scope_sha256": SCOPE, "aggregate": counts, "one_bibliographic_pilot": pilot,
              "bounded_history": history(root, ORDINAL, row["occurrence_id"]), "scientific_review_credit": 0,
              "calibration_credit": 0, "production_credit": 0}
    data = encoded(report)
    save_once(output, data)
    checked(output, digest(data))
    print(digest(data))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("kg", "private-root", "output"):
        cli.add_argument("--" + key, required=True, type=Path)
    args = cli.parse_args()
    run(args.kg, args.private_root, args.output)
