"""Recover IJSEM bibliography from corroborated type-deposit spellings (#493, 2026-12-09).

Inputs are pinned #367/#369/#359 ledgers, raw BacDive, DOI catalogue and the
six-column Figshare reader. Write one private bibliographic receipt. No ratings.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import stat
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from link_bacdive_cell_shape_citations_20261209 import (
    CATALOG,
    RAW_SHA,
    RELEASE,
    checked,
    digest,
    encoded,
    save_once,
)
from match_compact_type_deposits_20261209 import (
    BANKS,
    CompactCompilation,
    designation_key,
    raw_banks,
)
from match_ijsem_shape_source_rows_20261209 import COMPILATION, DATASET_SHA
from trace_ijsem_shape_original_dois_20261209 import dereference
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions
from verify_shape_raw_cross_reference_roster_20261209 import DIRECT, PROJECTION, typed_targets

COCCI = "4fce355c8841d2686806f591205e42b8f9d8d19626ebc4a405f22d048fe3d5f6"
PILOT = 3470816


def publish_private(output, content):
    save_once(output, content, allow_existing_identical=False)
    with os.fdopen(os.open(output, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        mode = os.fstat(stream.fileno()).st_mode
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600 or stream.read() != content:
            raise ValueError("Private result type, permissions or bytes failed readback")


def named_inputs(root):
    rows = [json.loads(line) for line in checked(root / "compiler-shape-primary-full-v2/occurrences.jsonl",
                                                PROJECTION).splitlines()]
    spelling = json.loads(checked(root / "singulisphaera-3221149-primary/overlay-full-v3.json", COCCI))
    direct = [json.loads(line) for line in checked(root / "bacdive-shape-paper-reuse-full/pairs.jsonl",
                                                  DIRECT).splitlines()]
    original = {(r["row_number"], doi) for r in rows
                for doi in set(typed_targets(r)) | {r["computed_original_article_doi"]} if doi}
    ids = {r["row_number"]: r["occurrence_id"] for r in rows}
    matched = {r["row_number"] for r in rows if r["computed_original_article_doi"]}
    for lead in spelling["leads"]:
        number = lead["ordinal"]
        if ids.get(number) != lead["occurrence_id"]:
            raise ValueError("Prior spelling overlay has wrong occurrence identity")
        original.add((number, lead["normalized_doi"]))
        matched.add(number)
    direct_pairs = {(r["row_number"], r["normalized_doi"]) for r in direct}
    if (len(rows), len(ids), len(set(ids.values())), len({n for n, _ in original}),
            len({d for _, d in original}), len({d for _, d in original | direct_pairs})) != (
            3702, 3702, 3702, 620, 560, 3453):
        raise ValueError("Frozen cohort or predecessor counts differ")
    return rows, matched, original, direct_pairs


def raw_projection(path, rows):
    by_index = defaultdict(list)
    for row in rows:
        index, = row["raw_record_indices"]
        by_index[index].append(row)
    owners = defaultdict(set)
    alias_owners = defaultdict(set)
    type_status = {}
    for index, record in iter_records(path):
        accessions = [{"literal": value, "pointer": ptr} for ptr, value, _ in raw_accessions(record, index)]
        names = list(nested_entries(record, "Name and taxonomic classification", f"/{index}"))
        aliases = [entry.get("strain designation") for _, entry in names]
        aliases.extend(part for field in accessions for part in field["literal"].split(","))
        for literal in aliases:
            if (key := designation_key(literal)):
                alias_owners[key].add(index)
        for bank, tokens in raw_banks(accessions).items():
            if bank in BANKS:
                for code, _, _ in tokens:
                    owners[bank, code].add(index)
        if index not in by_index:
            continue
        identities = [{"owner_pointer": p, "species": entry.get("species"),
                       "strain_designation": entry.get("strain designation")} for p, entry in names]
        type_status[index] = [{"pointer": p + "/type strain", "value": entry["type strain"]}
                              for p, entry in names if "type strain" in entry]
        for row in by_index[index]:
            if (record["General"]["BacDive-ID"] != row["bacdive_id"] or identities != row["raw_identity"]
                    or accessions != row["raw_collection_fields"]
                    or any(dereference(record, index, p) != value for p, value in row["retained_shape_by_pointer"].items())):
                raise ValueError("Raw identity, deposit pointer or shape differs from original projection")
    if set(type_status) != set(by_index):
        raise ValueError("Missing selected raw record")
    return owners, type_status, alias_owners


def add_raw_dois(rows, catalog_path):
    """Read only the authenticated SQLite bytes. Keep every role and repeated mention for a recovered owner."""
    if not rows:
        return
    with tempfile.TemporaryDirectory() as directory:
        temp_path = Path(directory) / "catalog.sqlite"
        sha = hashlib.sha256()
        with catalog_path.open("rb") as source, temp_path.open("xb") as target:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                sha.update(block)
                target.write(block)
        if sha.hexdigest() != CATALOG:
            raise ValueError("Wrong raw DOI catalogue")
        db = sqlite3.connect(temp_path.as_uri() + "?immutable=1&mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        try:
            for entry in rows:
                values = db.execute(
                    """SELECT pointer,role,raw_token,start_char,end_char,normalized_doi,reference_pointer,reference_id
                       FROM doi_occurrences WHERE record_index=? ORDER BY pointer,start_char,end_char,role,raw_token""",
                    (entry["raw_record_index"],))
                entry["same_record_doi_mentions"] = [dict(v) for v in values]
                entry["also_in_raw_reference_or_bibliography"] = any(
                    v["normalized_doi"] == entry["doi"] and v["role"] in {"reference_doi", "bibliography_doi"}
                    for v in entry["same_record_doi_mentions"])
        finally:
            db.close()


def run(root, raw, dataset, output, ordinal=None):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    compilation = CompactCompilation.read(dataset)
    all_rows, matched, prior, direct = named_inputs(root)
    rows = [r for r in all_rows if ordinal is None or r["row_number"] == ordinal]
    if not rows:
        raise ValueError("Ordinal not in the frozen compiler-linked cohort")
    owners, type_status, alias_owners = raw_projection(raw, rows)
    predecessor_lines = {row["row_number"]: line for line, row in enumerate(all_rows, 1)}
    outcomes, results, held = Counter(), [], []
    for row in rows:
        number, index = row["row_number"], row["raw_record_indices"][0]
        if number in matched:
            outcomes["existing_compilation_association_preserved"] += 1
            continue
        outcome, link = compilation.match_row(row, owners, type_status[index], alias_owners)
        targets = set(typed_targets(row))
        if link and targets and targets != {link["doi"]}:
            outcome, link = "conflicting_resolved_bacdive_cross_reference", None
        outcomes[outcome] += 1
        if link:
            results.append({
                **link, "ordinal": number, "occurrence_id": row["occurrence_id"], "row_sha256": row["row_sha256"],
                "bacdive_id": row["bacdive_id"], "raw_record_index": index, "prior_disposition": row["disposition"],
                "predecessor_data_line": predecessor_lines[number], "producer_rows": row["producer_rows"],
                "producer_projection_sha256": row["producer_projection_sha256"], "raw_identity": row["raw_identity"],
                "raw_collection_fields": row["raw_collection_fields"], "object": row["object"],
                "retained_shape_by_pointer": row["retained_shape_by_pointer"],
                "literal_compiler_source_paths": row["literal_compiler_source_paths"],
                "raw_cross_references_by_compiler_owner": row["raw_cross_references_by_compiler_owner"],
                "other_field_doi_leads": row["other_field_doi_leads"],
            })
        else:
            held.append({"ordinal": number, "occurrence_id": row["occurrence_id"],
                         "predecessor_data_line": predecessor_lines[number], "outcome": outcome})
    add_raw_dois(results, root / "doi-full.sqlite")
    pairs = {(r["ordinal"], r["doi"]) for r in results}
    if len(pairs) != len(results) or sum(outcomes.values()) != len(rows):
        raise ValueError("Duplicate occurrence result or incomplete outcome accounting")
    previous_ordinals, previous_keys = {n for n, _ in prior}, {d for _, d in prior}
    ordinals, keys = {n for n, _ in pairs}, {d for _, d in pairs}
    all_keys = previous_keys | {d for _, d in direct}
    report = {
        "schema": "edgemech/ijsem-compact-type-deposit-bibliography/v1", "ordinal": ordinal,
        "inputs": {"compiler_shape_367": PROJECTION, "spelling_overlay_369": COCCI, "direct_fields_359": DIRECT,
                   "raw": RAW_SHA, "doi_catalog": CATALOG, "release_manifest": RELEASE, "figshare_file_6994457": DATASET_SHA},
        "dataset_doi": "10.6084/m9.figshare.4272392.v3", "compiler_doi": COMPILATION,
        "selected_occurrences": len(rows), "outcomes": dict(sorted(outcomes.items())),
        "recovered_occurrences": len(ordinals), "recovered_distinct_dois": len(keys),
        "previous_original_lead_occurrences": len(previous_ordinals), "previous_original_doi_keys": len(previous_keys),
        "occurrence_overlap": len(ordinals & previous_ordinals), "original_doi_overlap": len(keys & previous_keys),
        "occurrence_doi_pair_overlap": len(pairs & prior), "direct_field_pair_overlap": len(pairs & direct),
        "combined_original_lead_occurrences": len(ordinals | previous_ordinals),
        "combined_original_doi_keys": len(keys | previous_keys), "combined_original_pairs": len(pairs | prior),
        "previous_all_acquisition_keys": len(all_keys), "combined_all_acquisition_keys": len(all_keys | keys),
        "same_record_bibliography_agreements": sum(r["also_in_raw_reference_or_bibliography"] for r in results),
        "catalogue_applied_to_recovered_owners": bool(results), "leads": results, "held": held,
        "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0,
    }
    out = encoded(report)
    publish_private(output, out)
    return digest(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    print(run(args.private_root, args.raw, sys.stdin.buffer, args.output, args.ordinal))
