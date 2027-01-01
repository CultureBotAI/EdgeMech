"""Independently audit a physical field-DOI cover for #321 (2026-12-12).

Inputs are the pinned map, supplement, census, holdings, cover report, release and
eligibility bitmaps. Output is a private JSON receipt. Use --doi on a pilot first.
"""

import argparse
import csv
import gzip
import hashlib
import json
import sqlite3
import zlib
from bisect import bisect_left
from contextlib import closing
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rows(path, *, header=True):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="") as stream:
        reader = csv.DictReader if header else csv.reader
        yield from reader(stream, delimiter="\t")


def populate(db, root, pins, doi):
    paths = {name: root / spec["file"] for name, spec in pins.items()}
    for name, path in paths.items():
        require(digest(path) == pins[name]["sha256"], f"Source hash mismatch for {name}")
    db.execute("ATTACH DATABASE ? AS src", (paths["map"].resolve().as_uri() + "?mode=ro",))
    db.executescript("""
        CREATE TABLE census(n INTEGER PRIMARY KEY, urn TEXT, sha TEXT, role TEXT);
        CREATE TABLE roster(k TEXT PRIMARY KEY, fixed TEXT, either_body INT, m5_body INT);
        CREATE TABLE pairs(n INT, k TEXT, urn TEXT, sha TEXT, family TEXT, qual TEXT,
                           sufficient INT, PRIMARY KEY(n,k)) WITHOUT ROWID;
        CREATE INDEX by_key ON pairs(k, sufficient, n);
    """)
    db.executemany("INSERT INTO census VALUES (?,?,?,?)", rows(paths["census"], header=False))
    db.executemany("INSERT INTO roster VALUES (?,?,?,?)", (
        (r["doi"], r["field_coverage"], "1" in (r["m1_body"], r["m5_body"]), r["m5_body"] == "1")
        for r in rows(paths["holdings"]) if doi is None or r["doi"] == doi
    ))
    db.execute("""
        INSERT INTO pairs
        SELECT p.ordinal, p.doi, o.occurrence_id, o.row_sha256, s.family, q.qualification,
               q.sole_or_all FROM src.pairs p
        JOIN src.originals o USING(ordinal) JOIN src.qualities q USING(quality_id)
        JOIN src.sources s USING(family_id) WHERE (? IS NULL OR p.doi=?)
    """, (doi, doi))
    for r in rows(paths["supplement"]):
        if doi is None or r["doi"] == doi:
            require(r["attribution"] in {"unique_source_field",
                    "alternative_fields_different_numbered_sources"}, "Unexpected field class")
            db.execute("INSERT INTO pairs VALUES (?,?,?,?,?,?,?)", (
                r["ordinal"], r["doi"], r["occurrence_id"], r["row_sha256"], "catalogue level one",
                r["attribution"], r["attribution"] == "unique_source_field",
            ))
    require(not db.execute("SELECT k FROM pairs EXCEPT SELECT k FROM roster").fetchone(),
            "Pair outside the roster")
    require(not db.execute("""
        SELECT 1 FROM pairs JOIN census USING(n)
        WHERE pairs.urn != census.urn OR pairs.sha != census.sha LIMIT 1
    """).fetchone(), "Conflicting pair and census identities")
    db.executescript("""
        CREATE VIEW counts AS SELECT r.k, count(p.n) pair_count,
          coalesce(sum(p.sufficient),0) strong,
          count(c.n) FILTER (WHERE p.sufficient=1) enrolled
          FROM roster r LEFT JOIN pairs p ON r.k=p.k LEFT JOIN census c USING(n) GROUP BY r.k;
        CREATE TEMP TABLE count_cache AS SELECT * FROM counts;
        CREATE UNIQUE INDEX count_key ON count_cache(k);
    """)


def compare(db, report, doi):
    published = json.loads((report / "summary.json").read_bytes())
    db.executescript("""
        CREATE TABLE witnesses(scope TEXT, k TEXT, n INTEGER, PRIMARY KEY(scope,k));
        CREATE TABLE selected(n INTEGER PRIMARY KEY, urn TEXT, sha TEXT);
        INSERT INTO selected SELECT n,urn,sha FROM census;
    """)
    for r in rows(report / "work-witnesses.tsv.gz"):
        k, scope = r["doi"], r["scope"]
        if doi is not None and k != doi:
            continue
        counts = db.execute("SELECT pair_count,strong,enrolled FROM count_cache WHERE k=?", (k,)).fetchone()
        require(counts == tuple(int(r[f]) for f in (
            "indexed_pairs", "sole_or_all_pairs", "already_enrolled_pairs")), f"Field counts for {k}")
        flags = db.execute("SELECT fixed,either_body,m5_body FROM roster WHERE k=?", (k,)).fetchone()
        require(flags[0] == r["fixed_field_coverage"], f"Fixed-plan status for {k}")
        require({"all_keys": True, "either_host_body": flags[1], "m5_body": flags[2]}[scope],
                f"Unexpected scope membership at {k}")
        n = int(r["witness_ordinal"]) if r["witness_ordinal"] else None
        require(bool(n) == bool(counts[1]), f"Missing or extra physical witness for {k}")
        db.execute("INSERT INTO witnesses VALUES (?,?,?)", (scope, k, n))
        if n is None:
            require(not any(r[field] for field in ("occurrence_id", "row_sha256", "selected_family",
                        "selected_qualification", "witness_in_census")), f"Partial witness for {k}")
        if n:
            expected = db.execute("""
                SELECT p.urn,p.sha,p.family,p.qual, c.n IS NOT NULL FROM pairs p
                LEFT JOIN census c USING(n) WHERE p.n=? AND p.k=? AND p.sufficient=1
            """, (n, k)).fetchone()
            require(expected == (r["occurrence_id"], r["row_sha256"], r["selected_family"],
                    r["selected_qualification"], int(r["witness_in_census"])), f"Identity at {n}")
            require(bool(counts[2]) == bool(expected[4]), "An enrolled witness was available")
            db.execute("INSERT OR IGNORE INTO selected VALUES (?,?,?)", (n, *expected[:2]))
            require(db.execute("SELECT urn,sha FROM selected WHERE n=?", (n,)).fetchone()
                    == expected[:2], "Selected ordinal has conflicting identities")

    comparison = {}
    for scope, condition in (("all_keys", "1"), ("either_host_body", "either_body"),
                             ("m5_body", "m5_body")):
        # The actual data admit a direct proof: all candidate ordinal sets for uncovered
        # keys are pairwise disjoint. Fail explicitly if another input needs a different proof.
        total, mapped, strong, existing, fixed = db.execute(f"""
            SELECT count(*), count(*) FILTER (WHERE pair_count>0), count(*) FILTER (WHERE strong>0),
              count(*) FILTER (WHERE enrolled>0), count(*) FILTER (WHERE fixed IN ('gained','retained'))
            FROM roster JOIN count_cache USING(k) WHERE {condition}
        """).fetchone()
        require(total == db.execute("SELECT count(*) FROM witnesses WHERE scope=?",
                                    (scope,)).fetchone()[0], f"Incomplete work roster for {scope}")
        degrees = db.execute(f"""
            SELECT count(*), coalesce(max(degree),0) FROM (
                SELECT n,count(*) degree FROM pairs JOIN count_cache USING(k) JOIN roster USING(k)
                WHERE sufficient=1 AND enrolled=0 AND {condition} GROUP BY n)
        """).fetchone()
        outside = db.execute("""
            SELECT count(DISTINCT w.n) FROM witnesses w LEFT JOIN census c USING(n)
            WHERE w.scope=? AND c.n IS NULL
        """, (scope,)).fetchone()[0]
        require(degrees[1] <= 1 and outside == strong-existing, f"Disjoint lower bound for {scope}")
        checked = dict(keys=total, mapped_keys=mapped, strong_keys=strong, existing_keys=existing,
                       outside_only_keys=strong-existing, additional_originals=outside,
                       lower_bound=strong-existing, candidate_originals=degrees[0], fixed_keys=fixed)
        require(all(published[scope][name] == value for name, value in checked.items()),
                f"Summary disagreement for {scope}")
        comparison[scope] = dict(**checked, alternative_only=mapped-strong, no_map=total-mapped,
                                 max_outside_keys_per_candidate=degrees[1])
    return comparison


def physical(db, release, scope_dir, pilot):
    selected = dict((n, (urn, sha)) for n, urn, sha in db.execute(
        "SELECT n,urn,sha FROM selected " + (
            "WHERE n IN (SELECT n FROM witnesses WHERE n IS NOT NULL)" if pilot else "")))
    if pilot:
        require(bool(selected), "The physical pilot needs a DOI with a qualifying witness")
    manifest_path = release / "manifest.json"
    release_sha = digest(manifest_path)
    member = "merged-kg_edges.tsv"
    info = json.loads(manifest_path.read_bytes())["members"][member]
    scope_file = scope_dir / "selected-scope-manifest.json"
    scope = json.loads(scope_file.read_bytes())
    require(scope["release_manifest_sha256"] == release_sha and
            scope["edge_member_sha256"] == info["sha256"], "Release and eligibility pins differ")
    ends = [p["last"] for p in scope["partitions"]]
    shards = {}
    hasher = hashlib.sha256()
    confirmed = 0
    with (release / member).open("rb") as stream:
        hasher.update(stream.readline())
        for n, raw in enumerate(stream, 1):
            hasher.update(raw)
            if n not in selected:
                continue
            shard = scope["partitions"][bisect_left(ends, n)]
            first = shard["first"]
            if first not in shards:
                compressed = (scope_dir / shard["file"]).read_bytes()
                require(hashlib.sha256(compressed).hexdigest() == shard["sha256"], "Shard hash")
                bits = zlib.decompress(compressed)
                require(hashlib.sha256(bits).hexdigest() == shard["bitmap_sha256"], "Bitmap hash")
                shards[first] = bits
            offset = n - first
            require(offset >= 0 and shards[first][offset//8] & (1 << (offset%8)), f"Eligibility {n}")
            row_sha = hashlib.sha256(raw).hexdigest()
            ident = occurrence_id(manifest_sha256=release_sha, member=member,
                                  member_sha256=info["sha256"], row_number=n, row_sha256=row_sha)
            require((ident, row_sha) == selected[n], f"Release occurrence {n}")
            confirmed += 1
    require(hasher.hexdigest() == info["sha256"] and n == info["rows"], "Release member mismatch")
    require(confirmed == len(selected), "Incomplete physical scan")
    return dict(physical_identities_and_eligibility=confirmed, release_member_sha256=info["sha256"],
                release_manifest_sha256=release_sha, eligibility_manifest_sha256=digest(scope_file),
                source_rows_hashed=n, eligibility_shards_read=len(shards))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "inputs", "report", "release", "scope", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--doi")
    args = p.parse_args()
    pins = json.loads(args.inputs.read_bytes())
    with closing(sqlite3.connect(":memory:", uri=True)) as db:
        populate(db, args.root, pins, args.doi)
        counts = compare(db, args.report, args.doi)
        checks = physical(db, args.release, args.scope, bool(args.doi))
        census = db.execute("SELECT count(*) FROM census").fetchone()[0]
    receipt = dict(inputs_sha256=digest(args.inputs), summary_sha256=digest(args.report/"summary.json"),
                   witness_sha256=digest(args.report/"work-witnesses.tsv.gz"), pilot_doi=args.doi,
                   census=census, scopes=counts, physical_check=checks)
    with args.output.open("x") as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    main()
