"""Pilot a classification-owner DOI on one frozen BacDive strain–taxon edge, 2026-12-09.

Inputs are the September release and finalized BacDive producer, retained raw
JSON, frozen eligibility mask and DOI catalog. The private output separates the
uncited numeric assignment, the species field's cited owner, and bibliography.
"""
import argparse
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from bacdive_shape_references_20261209 import _key, _owner_refs, _reference_entries
from check_bacdive_shape_keywords_20261209 import edge_rows, require
from kg_microbe_curation.identity import occurrence_id
from link_bacdive_cell_shape_citations_20261209 import (
    CATALOG,
    FINALIZER,
    FINGERPRINT,
    RAW_SHA,
    RELEASE,
    SCOPE,
    VERIFIER,
    checked,
    digest,
    encoded,
    is_eligible,
    iter_records,
    masks,
    save_once,
)

ORDINAL, PRODUCER_ORDINAL, NODE_ORDINAL = 3451221, 760958, 9235
INDEX, BID, NCBI = 56102, 133200, 1856322
CLASSIFICATION = "Name and taxonomic classification"
REGISTRY = "10.1099/ijsem.0.004332"


@contextmanager
def verified_catalog(path, expected):
    """Query exactly the bytes that passed the digest check, even if the path changes."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(path, expected))
        db.execute("PRAGMA query_only=ON")
        yield db


def resolve(raw, db, target_name):
    general, owner = raw["General"], raw[CLASSIFICATION]
    require(type(general["BacDive-ID"]) is int and general["BacDive-ID"] == BID and
            owner["species"].encode() == target_name, "Source species or strain identity differs")
    numeric = general["NCBI tax id"]
    require(isinstance(numeric, dict) and type(numeric["NCBI tax id"]) is int and
            numeric["NCBI tax id"] == NCBI and numeric["Matching level"] == "species" and "@ref" not in numeric,
            "Expected the singleton uncited species-level numeric assignment")
    path = f"/{INDEX}/{CLASSIFICATION}"
    raw_ids = _owner_refs(owner, path)
    require(len(raw_ids) == 1, "Expected one classification-owner ref in this pilot")
    ref_pointer, original_id = raw_ids[0]
    key = _key(original_id)
    entries = _reference_entries(raw, INDEX, {key}, db)[key]
    require(len(entries) == 1, "Ambiguous or absent source reference")
    linked = db.execute("""SELECT ref_pointer, reference_id, raw_reference_id FROM field_reference_links
                           WHERE record_index=? AND owner_pointer=?""", (INDEX, path)).fetchall()
    require(linked == [(ref_pointer, key, json.dumps(original_id))], "Catalog and raw owner refs differ")
    literal = entries[0]["doi_occurrences"]
    require(len(literal) == 1 and literal[0]["role"] == "reference_doi" and
            literal[0]["normalized_doi"] != REGISTRY, "Expected one nonregistry reference literal")
    return {"uncited_numeric_field": f"/{INDEX}/General/NCBI tax id/NCBI tax id",
            "matching_level": numeric["Matching level"], "classification_owner": path,
            "species_field": path + "/species", "released_species_label_sha256": digest(target_name),
            "reference_pointer": ref_pointer, "raw_reference_id": original_id,
            "reference_entry": entries[0], "paper_support_assessed": False}


def main(args):
    release = args.kg / "data/merged/20260929"
    producer = args.kg / "data/transformed/bacdive"
    manifest = json.loads(checked(release / "manifest.json", RELEASE))
    final = json.loads(checked(producer / "source_finalization.json", FINALIZER))
    fingerprint = json.loads(checked(producer / "source_fingerprint.json", FINGERPRINT))
    require(fingerprint["code"] == final["producer_code"]["fingerprint"], "Finalizer code differs")
    for component in manifest["provenance"]["configured_source_markers"]["bacdive"].split():
        name, short = component.split("=")
        value = fingerprint["schema"]["digest"] if name == "schema" else fingerprint[name]
        require(value.startswith(short), "September producer marker differs")
    name = "merged-kg_edges.tsv"
    edge_sha = manifest["members"][name]["sha256"]
    require(is_eligible(masks(args.private / "selected-review-scope-v1", edge_sha), ORDINAL), "Excluded occurrence")
    _, rel = edge_rows(release / name, edge_sha, {ORDINAL})
    keys, pro = edge_rows(producer / "edges.tsv", final["members"]["edges.tsv"]["sha256"], {PRODUCER_ORDINAL})
    nodes_sha = manifest["members"]["merged-kg_nodes.tsv"]["sha256"]
    _, nodes = edge_rows(release / "merged-kg_nodes.tsv", nodes_sha, {NODE_ORDINAL})
    sha, edge = rel[ORDINAL]
    psha, pe = pro[PRODUCER_ORDINAL]
    nsha, node = nodes[NODE_ORDINAL]
    curie = f"NCBITaxon:{NCBI}".encode()
    require(pe == {k: edge[k] for k in keys} and
            [edge[k] for k in keys[:5]] == [f"kgmicrobe.strain:bacdive_{BID}".encode(), b"biolink:subclass_of",
                                            curie, b"rdfs:subClassOf", b"infores:bacdive"] and
            node[b"id"] == curie and node[b"category"] == b"biolink:OrganismTaxon", "Graph identities differ")
    catalog = args.private / "doi-full.sqlite"
    checked_receipt = json.loads(checked(args.private / "doi-full-readback-v2.json", VERIFIER))
    require(checked_receipt["catalog_sha256"] == CATALOG and
            checked_receipt["raw_sha256"] == RAW_SHA, "Catalog verification differs")
    with verified_catalog(catalog, CATALOG) as db:
        require(db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (BID,)).fetchall() == [(INDEX,)],
                "Ambiguous strain in retained catalog")
        sources = [resolve(raw, db, node[b"name"]) for index, raw in iter_records(args.kg / "data/raw/bacdive_strains.json")
                   if index == INDEX]
        require(len(sources) == 1, "Missing raw record")
        bibliography = db.execute("""SELECT role,pointer,normalized_doi FROM doi_occurrences
                                     WHERE record_index=? ORDER BY pointer,start_char""", (INDEX,)).fetchall()
        raw_counts = db.execute("""SELECT count(*),count(DISTINCT l.record_index),count(DISTINCT d.normalized_doi)
            FROM field_reference_links l JOIN doi_occurrences d
              ON l.record_index=d.record_index AND l.reference_id=d.reference_id
            WHERE l.owner_pointer='/'||l.record_index||'/Name and taxonomic classification'
              AND d.role='reference_doi' AND d.normalized_doi<>?""", (REGISTRY,)).fetchone()
    result = {"release_manifest_sha256": RELEASE, "release_member_sha256": edge_sha,
              "release_row": ORDINAL, "release_row_sha256": sha,
              "occurrence_id": occurrence_id(manifest_sha256=RELEASE, member=name, member_sha256=edge_sha,
                                             row_number=ORDINAL, row_sha256=sha),
              "producer_row": PRODUCER_ORDINAL, "producer_row_sha256": psha,
              "producer_member_sha256": final["members"]["edges.tsv"]["sha256"], "finalizer_sha256": FINALIZER,
              "producer_fingerprint_sha256": FINGERPRINT, "release_node_row": NODE_ORDINAL,
              "node_row_sha256": nsha, "node_member_sha256": nodes_sha, "selected_scope_sha256": SCOPE,
              "raw_sha256": RAW_SHA, "catalog_sha256": CATALOG, "catalog_readback_sha256": VERIFIER,
              "bacdive_id": BID, "record_index": INDEX, "object_taxon_id": NCBI, "identity_evidence": sources[0],
              "record_doi_inventory_independent_of_edge": bibliography,
              "raw_catalog_screen": dict(zip(("link_token_pairs", "distinct_raw_records", "distinct_doi_keys"), raw_counts)),
              "raw_screen_excludes_registry_doi": REGISTRY, "eligible_cases_verified": 1,
              "generation_raw_version_certified": False, "scientific_review_credit": 0}
    data = encoded(result)
    save_once(args.output, data)
    checked(args.output, digest(data))
    print(digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for parameter in ("kg", "private", "output"):
        parser.add_argument("--" + parameter, type=Path, required=True)
    main(parser.parse_args())
