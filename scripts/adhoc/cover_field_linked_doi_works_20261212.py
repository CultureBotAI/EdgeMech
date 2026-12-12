"""Plan additional eligible physical occurrences for mapped BacDive DOIs, #321, 2026-12-12.

Reads a pinned DOI-choice/holdings table, seven-source lookup, administrative field
supplement and existing census. Writes a DOI roster and bounded minimum-cover proofs.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from compact_supplemental_doi_records_20261212 import make_plan
from prepare_bacdive_citation_20261208 import encoded, save_once


def checked_path(root, spec):
    path = root / spec["file"]
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError(f"Checksum mismatch: {path}")
    return path


def index_pairs(db, supplement, doi_filter):
    sql = "SELECT ordinal,occurrence_id,row_sha256,doi,family,qualification,sole_or_all FROM lookup"
    yield from db.execute(
        sql + (" WHERE doi=?" if doi_filter else ""), (doi_filter,) if doi_filter else ()
    )
    supplement_pairs = set()
    for row in csv.DictReader(supplement, delimiter="\t"):
        doi = row["doi"]
        if doi_filter and doi_filter != doi:
            continue
        ordinal = int(row["ordinal"])
        if (ordinal, doi) in supplement_pairs:
            raise ValueError(f"Duplicate field supplement pair {ordinal}, {doi}")
        supplement_pairs.add((ordinal, doi))
        if db.execute("SELECT 1 FROM lookup WHERE ordinal=? AND doi=?", (ordinal, doi)).fetchone():
            raise ValueError(f"Field supplement repeats indexed pair {ordinal}, {doi}")
        if row["attribution"] not in {
            "unique_source_field",
            "alternative_fields_different_numbered_sources",
        }:
            raise ValueError("Unrecognized catalogue source qualification")
        yield (
            ordinal,
            row["occurrence_id"],
            row["row_sha256"],
            doi,
            "catalogue level one",
            row["attribution"],
            int(row["attribution"] == "unique_source_field"),
        )


def cover(strong, enrolled):
    existing = {}
    outside = {}
    for doi, ordinals in strong.items():
        inside = ordinals.intersection(enrolled)
        if inside:
            existing[doi] = min(inside)
        elif ordinals:
            outside[doi] = ordinals

    # Identical uncovered-key sets are interchangeable. Keep their smallest physical ordinal.
    by_original = defaultdict(set)
    for doi, candidates in outside.items():
        for ordinal in candidates:
            by_original[ordinal].add(doi)
    representatives = {}
    for ordinal, keys in by_original.items():
        signature = frozenset(keys)
        representatives[signature] = min(representatives.get(signature, ordinal), ordinal)
    reduced = defaultdict(set)
    for keys, ordinal in representatives.items():
        for doi in keys:
            reduced[doi].add(ordinal)
    proof = make_plan(reduced, {k: min(v) for k, v in reduced.items()}, 100_000)
    chosen = proof["record_for_key"]  # The solver's integer units here are physical ordinals.
    if set(chosen) != set(outside) or any(o not in outside[k] for k, o in chosen.items()):
        raise ValueError("Invalid physical witness in cover")
    return existing | chosen, dict(
        existing_keys=len(existing),
        outside_only_keys=len(outside),
        candidate_originals=len(by_original),
        distinct_key_sets=len(representatives),
        additional_originals=proof["upper_bound"],
        lower_bound=proof["lower_bound"],
        exact=proof["optimal"],
        solver_certificate=proof,
    )


def read_census(stream):
    rows = {}
    for raw, occurrence, row_hash, _role in csv.reader(stream, delimiter="\t"):
        ordinal = int(raw)
        if ordinal in rows:
            raise ValueError(f"Duplicate census ordinal {ordinal}")
        rows[ordinal] = (occurrence, row_hash)
    return rows


def fixed_field_keys(roster, strong):
    fixed = set()
    for doi, row in roster.items():
        label_qualifies = row["field_coverage"] in {"gained", "retained"}
        ordinal = row["chosen_ordinal"]
        source_qualifies = bool(ordinal) and int(ordinal) in strong.get(doi, ())
        if label_qualifies != source_qualifies:
            raise ValueError(f"Fixed choice disagrees with the field evidence for {doi}")
        if source_qualifies:
            fixed.add(doi)
    return fixed


def run(root, manifest, expected, target):
    pins = json.loads(checked_path(root, {"file": manifest, "sha256": expected}).read_bytes())
    paths = {k: checked_path(root, v) for k, v in pins.items()}
    with gzip.open(paths["holdings"], "rt", newline="") as stream:
        roster = {}
        for row in csv.DictReader(stream, delimiter="\t"):
            doi = row["doi"]
            if doi in roster:
                raise ValueError("Duplicate roster DOI")
            if not target or doi == target:
                if row["field_coverage"] not in {"retained", "gained", "other"}:
                    raise ValueError(f"Unknown fixed-plan coverage at {doi}")
                if any(row[k] not in {"", "0", "1"} for k in ("m1_body", "m5_body")):
                    raise ValueError(f"Unknown holdings value at {doi}")
                roster[doi] = row
    if not roster:
        raise ValueError("Empty requested DOI scope")
    with paths["census"].open() as stream:
        census = read_census(stream)
    identities = {}
    strong = defaultdict(set)
    details = {}
    counts = Counter()
    map_uri = paths["map"].resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(map_uri, uri=True)) as db, paths["supplement"].open() as supp:
        for ordinal, occurrence, digest, doi, family, qual, sufficient in index_pairs(
            db, supp, target
        ):
            if doi not in roster:
                raise ValueError(f"Mapped DOI outside the roster: {doi}")
            identity = occurrence, digest
            if (
                identities.setdefault(ordinal, identity) != identity
                or census.get(ordinal, identity) != identity
            ):
                raise ValueError(f"Physical identity disagreement at ordinal {ordinal}")
            counts[doi] += 1
            if sufficient:
                strong[doi].add(ordinal)
                details[(doi, ordinal)] = family, qual
    scopes = {
        "all_keys": set(roster),
        "either_host_body": {k for k, r in roster.items() if "1" in (r["m1_body"], r["m5_body"])},
        "m5_body": {k for k, r in roster.items() if r["m5_body"] == "1"},
    }
    summaries = {}
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(
        (
            "scope",
            "doi",
            "fixed_field_coverage",
            "indexed_pairs",
            "sole_or_all_pairs",
            "already_enrolled_pairs",
            "witness_ordinal",
            "occurrence_id",
            "row_sha256",
            "selected_family",
            "selected_qualification",
            "witness_in_census",
        )
    )
    prior_field_keys = fixed_field_keys(roster, strong)
    for name, keys in scopes.items():
        assigned, proof = cover({k: strong[k] for k in keys}, census.keys())
        fixed = prior_field_keys & keys
        summaries[name] = dict(
            keys=len(keys),
            mapped_keys=sum(bool(counts[k]) for k in keys),
            strong_keys=len(assigned),
            fixed_keys=len(fixed),
            additional_keys=len(assigned.keys() - fixed),
            **proof,
        )
        for k in sorted(keys):
            o = assigned.get(k)
            writer.writerow(
                (
                    name,
                    k,
                    roster[k]["field_coverage"],
                    counts[k],
                    len(strong[k]),
                    len(strong[k].intersection(census)),
                    o,
                    *identities.get(o, ("", "")),
                    *details.get((k, o), ("", "")),
                    int(o in census) if o else "",
                )
            )
    return out.getvalue().encode(), encoded(summaries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--only-doi", help="Use the same workflow on one real DOI before the full run"
    )
    args = parser.parse_args()
    if args.only_doi is not None and not args.only_doi.strip():
        parser.error("--only-doi cannot be blank")
    rows, summary = run(args.root, args.manifest, args.manifest_sha256, args.only_doi)
    save_once(args.output / "work-witnesses.tsv.gz", gzip.compress(rows, mtime=0))
    save_once(args.output / "summary.json", summary)


if __name__ == "__main__":
    main()
