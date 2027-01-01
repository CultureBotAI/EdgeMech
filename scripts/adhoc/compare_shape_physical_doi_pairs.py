"""Compare the archived cell-shape field publications with a pinned physical lookup.

Source rows are from the September raw-reference and external-identity audit.
Keep every occurrence–literal DOI relation and any lookup-only relation separately.
EdgeMech cell-shape citation provenance comparison, 2026-12-14.
"""

import argparse
import csv
import gzip
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import duckdb

SOURCE = "b87d965b5944754eaab275bd1543499dfe7ffa0158200156f8b07af2d0002a0c"
PHYSICAL_DATABASE = "67250024e3397497ff22654f418f218eebc905378836e20cbbcd2b63a539568b"
EXPECTED_ORDINALS = 17_637_435
EXPECTED_FIELD_PAIRS = 281_562
FIELDS = (
    "ordinal",
    "occurrence_id",
    "row_sha256",
    "structured_doi_count",
    "literal_doi",
    "structured_reference_paths",
    "identity_status",
    "lookup_present",
    "indexed_work",
)


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def compare(source, database, database_sha256, output, ordinal=None):
    if database_sha256 != PHYSICAL_DATABASE:
        raise ValueError("Use the signed physical lookup at cutoff 1,134")
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE or file_sha(database) != database_sha256:
        raise ValueError("Source identity differs")
    rows = json.loads(gzip.decompress(raw))["rows"]
    matched = [r for r in rows if ordinal is None or r["row_number"] == ordinal]
    if not matched:
        raise ValueError("Ordinal outside shape audit")
    if output.exists():
        raise FileExistsError(output)
    with duckdb.connect(str(database), read_only=True) as db:
        if db.execute("select review_cutoff, pilot_ordinal from build_info").fetchall() != [
            (1134, None)
        ]:
            raise ValueError("Physical lookup must cover the full release")
        domain = db.execute(
            "select min(ordinal), max(ordinal), count(*) from ordinal_status"
        ).fetchone()
        pairs = db.execute("select count(*) from field_citations").fetchone()[0]
        if domain != (1, EXPECTED_ORDINALS, EXPECTED_ORDINALS) or pairs != EXPECTED_FIELD_PAIRS:
            raise ValueError(
                "Physical lookup lacks the full release or its signed field population"
            )
        db.execute(
            """create temp table selected as
               select unnest(?::bigint[]) as o, unnest(?::varchar[]) as occ, unnest(?::varchar[]) as h""",
            [[r[name] for r in matched] for name in ("row_number", "occurrence_id", "row_sha256")],
        )
        invalid = db.execute("""
            select count(*) from selected left join ordinal_status s on selected.o=s.ordinal
            where s.status is null or (s.status & 3) != 3 or not exists
              (select 1 from record_locators r where r.ordinal=selected.o and r.occurrence_id=selected.occ)
        """).fetchone()[0]
        if invalid:
            raise ValueError("Missing eligible physical identity")
        lookup = {}
        for o, occ, h, key, work, expected_occ, expected_h in db.execute("""
            select f.ordinal, f.occurrence_id, f.row_sha256, f.literal_doi, f.indexed_work, s.occ,s.h
            from field_citations f join selected s on s.o=f.ordinal
        """).fetchall():
            pairs = lookup.setdefault(o, {})
            if (occ, h) != (expected_occ, expected_h) or key in pairs:
                raise ValueError("Conflicting physical field citation")
            pairs[key] = work
    if file_sha(database) != database_sha256:
        raise ValueError("Physical lookup changed during comparison")
    output.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        staged = Path(staging) / "rows.tsv"
        with staged.open("w", newline="") as handle:
            writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
            writer.writerow(FIELDS)
            for r in matched:
                o = r["row_number"]
                links = {link["literal_doi"]: link for link in r["links"]}
                if len(links) != len(r["links"]):
                    raise ValueError("Duplicate structured DOI for one ordinal")
                stored = lookup.get(o, {})
                counts[
                    (len(links), len(set(links) & set(stored)), len(set(stored) - set(links)))
                ] += 1
                for key in sorted(set(links) | set(stored)):
                    link = links.get(key, {})
                    writer.writerow(
                        (
                            o,
                            r["occurrence_id"],
                            r["row_sha256"],
                            len(links),
                            key,
                            link.get("field_reference_paths", 0),
                            link.get("status", ""),
                            int(key in stored),
                            stored.get(key, ""),
                        )
                    )
        os.link(staged, output)
    return [
        {"structured_keys": s, "keys_in_both": b, "lookup_only_keys": k, "originals": n}
        for (s, b, k), n in sorted(counts.items())
    ]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--database", type=Path, required=True)
    p.add_argument("--database-sha256", required=True)
    p.add_argument("--ordinal", type=int)
    p.add_argument("--output", type=Path, required=True)
    print(json.dumps(compare(**vars(p.parse_args())), indent=2))
