"""Locate released BacDive object rows and count qualified field DOI links.

EdgeMech, 2026-12-14. Inputs: signed September release TSV and physical citation
lookup. Outputs: release-row locators, field-owned work identities and dated
cohort counts. Use --ordinal to check one original through the same reader.
"""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pyarrow as pa
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output


def release_rows(path, release_sha, object_id, selected):
    wanted = object_id.encode()
    rows = []
    with path.open("rb") as stream:
        first = stream.readline()
        sha = hashlib.sha256(first)
        head = first.rstrip(b"\r\n").split(b"\t")
        if len(set(head)) != len(head):
            raise ValueError("Duplicate release header fields")
        obj, src, pred = map(head.index, (b"object", b"primary_knowledge_source", b"predicate"))
        physical = 0
        for physical, raw in enumerate(stream, 1):
            sha.update(raw)
            if (selected is not None and selected != physical) or wanted not in raw:
                continue
            fields = raw.rstrip(b"\r\n").split(b"\t")
            if fields[obj] == wanted and fields[src] == b"infores:bacdive":
                rows.append((physical, fields[pred].decode(), hashlib.sha256(raw).hexdigest()))
    if sha.hexdigest() != release_sha or not rows:
        raise ValueError("Release digest mismatch or requested physical selection is empty")
    return physical, rows


def compare(db, rows, physical):
    if db.execute("SELECT count(*) FROM ordinal_status").fetchall() != [(physical,)]:
        raise ValueError("Lookup status population differs from the release")
    ordinal, predicate, sha = zip(*rows, strict=True)
    db.register(
        "selected_input", pa.table({"ordinal": ordinal, "predicate": predicate, "sha": sha})
    )
    records = db.execute("""
        SELECT t.ordinal,t.predicate,t.sha,s.status,f.row_sha256,f.literal_doi,
               f.indexed_work,f.evidence
        FROM selected_input t LEFT JOIN ordinal_status s USING(ordinal)
        LEFT JOIN field_citations f USING(ordinal)
        ORDER BY t.ordinal, f.literal_doi
    """).fetchall()
    seen = set()
    pairs = []
    predicate_counts = {}
    all_counts = dict.fromkeys(
        (
            "originals",
            "combined_documented",
            "combined_authored",
            "public_m5_documented",
            "public_m5_authored",
            "originals_with_field_doi",
            "original_doi_pairs",
        ),
        0,
    )
    for ordinal, pred, row_sha, status, bound_sha, doi, work, evidence in records:
        if status is None or (doi is not None and (bound_sha != row_sha or not work)):
            raise ValueError(f"Physical status or signed field citation differs at {ordinal}")
        if status & 3 != 3:
            continue
        first = ordinal not in seen
        seen.add(ordinal)
        for stats in (predicate_counts.setdefault(pred, {}), all_counts):
            for key, value in (
                ("originals", first),
                ("combined_documented", first and bool(status & 4)),
                ("combined_authored", first and bool(status & 8)),
                ("public_m5_documented", first and bool(status & 16)),
                ("public_m5_authored", first and bool(status & 32)),
                ("originals_with_field_doi", first and doi is not None),
                ("original_doi_pairs", doi is not None),
            ):
                stats[key] = stats.get(key, 0) + int(value)
        pairs.append([ordinal, pred, row_sha, status, doi, work, evidence])
    if len({(r[0], r[4]) for r in pairs}) != len(pairs):
        raise ValueError("Duplicate release original and literal DOI pair")
    return dict(
        selected_physical=len(rows),
        eligible=all_counts,
        by_predicate=predicate_counts,
        literal_doi_keys=len({r[4] for r in pairs if r[4]}),
        indexed_works=len({r[5] for r in pairs if r[5]}),
        columns=[
            "ordinal",
            "predicate",
            "row_sha256",
            "status",
            "literal_doi",
            "indexed_work",
            "field_evidence",
        ],
        rows=pairs,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("release", "database", "review-manifest", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    for arg in ("database-sha256", "object"):
        parser.add_argument("--" + arg, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    manifest_bytes = args.review_manifest.read_bytes()
    manifest = json.loads(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    with TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "citations.duckdb"
        shutil.copyfile(args.database, snapshot)
        with snapshot.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != args.database_sha256:
                raise ValueError("Physical-lookup digest mismatch")
        with duckdb.connect(str(snapshot), read_only=True) as db:
            pins = db.execute(
                "SELECT sha256 FROM input_digests WHERE source='review_manifest'"
            ).fetchall()
            if pins != [(manifest_sha,)]:
                raise ValueError("Lookup and supplied review manifest disagree")
            physical, rows = release_rows(
                args.release, manifest["release_sha256"], args.object, args.ordinal
            )
            if physical != manifest["status_bytes"]:
                raise ValueError("Physical row count differs from authenticated manifest")
            result = compare(db, rows, physical)
            [(cutoff,)] = db.execute("SELECT review_cutoff FROM build_info").fetchall()
    result.update(
        release_sha256=manifest["release_sha256"],
        database_sha256=args.database_sha256,
        review_manifest_sha256=manifest_sha,
        object=args.object,
        pilot_ordinal=args.ordinal,
        review_cutoff=cutoff,
    )
    with staged_output(args.output) as stage:
        stage.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
