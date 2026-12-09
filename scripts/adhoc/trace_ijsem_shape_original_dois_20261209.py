"""Trace #359 compiler-linked shape occurrences through Figshare v3, 2026-12-09.

Inputs: full pinned #345 shape inventory, raw BacDive JSON, DOI catalog, public
Figshare file 6994457 on stdin. Private outputs retain the six permitted dataset
columns, literal pointers and occurrence identities. No papers are acquired.
"""
import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_shape_references_20261209 import _key
from count_bacdive_shape_paper_reuse_20261209 import (
    OCCURRENCES_SHA256,
    RAW_SHA256,
    RELEASE_SHA256,
    occurrence_pairs,
)
from match_ijsem_shape_source_rows_20261209 import COMPILATION, DATASET_SHA, Compilation
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
EXPECTED = 3702


def dereference(record, index, pointer):
    root, *parts = pointer.removeprefix("/").split("/")
    if root != str(index):
        raise ValueError("Pointer escapes the raw record")
    node = record
    for part in parts:
        key = part.replace("~1", "/").replace("~0", "~")
        node = node[int(key)] if isinstance(node, list) else node[key]
    return node


def selected_occurrences(inventory, ordinal):
    data = inventory.read_bytes()
    if hashlib.sha256(data).hexdigest() != OCCURRENCES_SHA256:
        raise ValueError("Wrong #345 v2 occurrence stream")
    selected = defaultdict(list)
    population = set()
    for line in data.splitlines():
        row = json.loads(line)
        leads = {p["normalized_doi"]: p for p in occurrence_pairs(row)}
        if COMPILATION not in leads:
            continue
        population.add((row["row_number"], row["occurrence_id"]))
        if ordinal is None or row["row_number"] == ordinal:
            index, = row["raw_record_indices"]
            selected[index].append((row, leads))
    if len(population) != EXPECTED or not selected:
        raise ValueError("Wrong compiler-linked population or unknown selected ordinal")
    return selected


def record_dois(catalog, idx, record):
    query = """SELECT pointer, role, raw_token, normalized_doi, start_char, end_char, reference_pointer
               FROM doi_occurrences WHERE record_index=? AND role IN ('reference_doi', 'bibliography_doi')
               ORDER BY pointer, start_char, end_char, role, raw_token"""
    rows = [dict(r) for r in catalog.execute(query, (idx,))]
    for r in rows:
        literal = dereference(record, idx, r["pointer"])
        if literal[r["start_char"]:r["end_char"]] != r["raw_token"]:
            raise ValueError("Catalogued token differs from raw bibliography")
    return rows


def cross_reference(record, index, owner_ptr, references, citations):
    owner = dereference(record, index, owner_ptr)
    pointer = owner_ptr + "/ID_cross_reference"
    if "ID_cross_reference" not in owner:
        return [{"pointer": pointer, "state": "absent", "targets": []}]
    raw = owner["ID_cross_reference"]
    items = [(f"{pointer}/{n}", x) for n, x in enumerate(raw)] if isinstance(raw, list) else [(pointer, raw)]
    if not items:
        return [{"pointer": pointer, "literal": [], "state": "empty", "targets": []}]
    findings = []
    for ptr, value in items:
        key = _key(value)
        targets = references.get(key, []) if key is not None else []
        state = "unique_target" if len(targets) == 1 else "ambiguous_target" if targets else "unresolved_target"
        if key is None:
            state = "unsupported_literal"
        findings.append({
            "pointer": ptr, "literal": value if isinstance(value, (str, int)) else None, "state": state,
            "targets": [{"reference_pointer": p, "raw_reference_id": rid,
                         "doi_leads": [c for c in citations if c["reference_pointer"] == p]}
                        for p, rid in targets],
        })
    return findings


def trace(row, leads, index, record, citations, compilation):
    if record["General"]["BacDive-ID"] != row["bacdive_id"]:
        raise ValueError("Wrong BacDive record for release occurrence")
    names = list(nested_entries(record, "Name and taxonomic classification", f"/{index}"))
    accessions = [{"pointer": ptr, "literal": value} for ptr, value, _ in raw_accessions(record, index)]
    references = defaultdict(list)
    for ptr, entry in nested_entries(record, "Reference", f"/{index}"):
        if (key := _key(entry.get("@id"))) is not None:
            references[key].append((ptr, entry["@id"]))
    compiler = leads[COMPILATION]
    shapes = {}
    owners = {}
    for path in compiler["source_paths"]:
        owner_ptr = path["reference_pointer"]
        ref = dereference(record, index, owner_ptr)
        if (_key(dereference(record, index, path["ref_pointer"])) != path["reference_id"]
                or ref["@id"] != path["entry_raw_reference_id"]
                or references[path["reference_id"]] != [(owner_ptr, ref["@id"])]):
            raise ValueError("The compiler reference has changed or is ambiguous")
        token = dereference(record, index, path["pointer"])[path["start_char"]:path["end_char"]]
        if token != path["raw_token"]:
            raise ValueError("The source token no longer matches the retained reference")
        shapes[path["field_pointer"]] = dereference(record, index, path["field_pointer"])
        if owner_ptr not in owners:
            owners[owner_ptr] = cross_reference(record, index, owner_ptr, references, citations)
    name_fields = [
        {"owner_pointer": p, "species": n.get("species"), "strain_designation": n.get("strain designation")}
        for p, n in names
    ]
    if len(name_fields) == 1:
        name, = name_fields
        state, candidates, doi = compilation.match(
            name["species"], name["strain_designation"], [a["literal"] for a in accessions], shapes.values())
    else:
        state, candidates, doi = "missing_or_multiple_taxonomy_records", [], None
    bibliography = [c for c in citations if c["normalized_doi"] == doi]
    return {
        **{k: compiler[k] for k in ("row_number", "occurrence_id", "row_sha256", "bacdive_id",
                                    "raw_record_indices", "producer_projection_sha256", "producer_rows")},
        "object": row["object"], "retained_shape_by_pointer": shapes, "raw_identity": name_fields,
        "raw_collection_fields": accessions, "literal_compiler_source_paths": compiler["source_paths"],
        "raw_cross_references_by_compiler_owner": owners,
        "other_field_doi_leads": [p for d, p in leads.items() if d != COMPILATION],
        "disposition": state, "compilation_row_candidates": candidates, "computed_original_article_doi": doi,
        "separate_same_record_bibliography_for_computed_doi": bibliography,
        "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0,
    }


def summarize(rows):
    states = Counter()
    cross_states = Counter()
    corroborated = matched = literal_originals = has_literal = literal_only = 0
    dois = set()
    for row in rows:
        states[row["disposition"]] += 1
        doi = row["computed_original_article_doi"]
        links = [x for values in row["raw_cross_references_by_compiler_owner"].values() for x in values]
        cross_states.update({x["state"] for x in links})
        literal_dois = {c["normalized_doi"] for x in links if x["state"] == "unique_target"
                        for t in x["targets"] for c in t["doi_leads"]}
        has_literal += bool(literal_dois)
        literal_only += bool(literal_dois) and doi is None
        if doi is not None:
            matched += 1
            dois.add(doi)
            corroborated += bool(row["separate_same_record_bibliography_for_computed_doi"])
            literal_originals += doi in literal_dois
    return {
        "occurrences": len(rows), "dispositions": dict(states), "matched_original_doi_occurrences": matched,
        "distinct_computed_original_dois": len(dois), "same_record_corroborated_occurrences": corroborated,
        "raw_cross_reference_states_by_occurrence_nonexclusive": dict(cross_states),
        "resolved_raw_cross_reference_to_computed_original_occurrences": literal_originals,
        "resolved_raw_cross_reference_with_typed_doi_occurrences": has_literal,
        "resolved_raw_cross_reference_with_typed_doi_and_no_computed_doi_occurrences": literal_only,
        "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0,
    }


def run(inventory, raw, catalog_path, dataset_stream, ordinal, output):
    if output.exists():
        raise FileExistsError(output)
    cohort = selected_occurrences(inventory, ordinal)
    compilation = Compilation.read(dataset_stream)
    with catalog_path.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != CATALOG:
            raise ValueError("Wrong frozen DOI catalogue")
    rows = []
    seen = set()
    with sqlite3.connect(catalog_path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        for idx, record in iter_records(raw):
            if idx in cohort:
                seen.add(idx)
                citations = record_dois(db, idx, record)
                for row, leads in cohort[idx]:
                    rows.append(trace(row, leads, idx, record, citations, compilation))
    if seen != set(cohort):
        raise ValueError("Original raw array did not yield all requested records")
    rows.sort(key=lambda r: r["row_number"])
    report = summarize(rows)
    content = b"".join(json.dumps(r, sort_keys=True, separators=(",", ":")).encode() + b"\n" for r in rows)
    report.update(dataset_doi="10.6084/m9.figshare.4272392.v3", dataset_file_id=6994457,
                  dataset_sha256=DATASET_SHA, compilation_doi=COMPILATION, ordinal=ordinal,
                  raw_sha256=RAW_SHA256, catalog_sha256=CATALOG, release_manifest_sha256=RELEASE_SHA256,
                  input_shape_occurrences_sha256=OCCURRENCES_SHA256, source_provenance="retained_raw",
                  output_occurrences_sha256=hashlib.sha256(content).hexdigest())
    with tempfile.TemporaryDirectory(dir=output.parent) as private:
        stage = Path(private) / "result"
        stage.mkdir(mode=0o700)
        for name, data in [("occurrences.jsonl", content),
                           ("summary.json", (json.dumps(report, sort_keys=True, indent=2) + "\n").encode())]:
            dest = stage / name
            dest.write_bytes(data)
            dest.chmod(0o600)
            if dest.read_bytes() != data:
                raise ValueError("Private saved bytes failed readback")
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inventory", "raw", "catalog", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    run(args.inventory, args.raw, args.catalog, sys.stdin.buffer, args.ordinal, args.output)
