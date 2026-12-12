"""Compare collection-field DOIs with the released taxon's bibliography, 2026-12-12.

Inputs are the archived September collection/TaxID attribution, reviewer DOI library
snapshot and dated census. Output is a private ordinal-indexed SQLite comparison.
The comparison serves the EdgeMech BacDive citation review.
"""

import argparse
import csv
import gzip
import io
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals
from index_bacdive_lpsn_reviewer_sources_20261212 import PARENT, file_hash
from index_release_field_citation_evidence_20261212 import identity, json_text
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FAMILY = "bacdive-collection-taxid-citations-20261211/verified-872"
CENSUS = "task177-census-286-20261212/handoff/exact-777.tsv"
PINS = {
    CENSUS: "eae67ff713999e98f24d5a38433c3b1e85d1da8799d0ab2c62a0a7484034787b",
    PARENT: "c3a28e199b40d22d3c76f38f3f22498ede5f85a52c96b6ea252ba1af5c2c8e00",
    FAMILY + "/pilot.json.gz": "389f5366c0ca28b9818654953525397c2203934d670754f1b825fb4dc0b0cc37",
    FAMILY + "/full.json.gz": "70140d82dd4ab1d552ae4470d420fce113f9feba040c5578cb6b63e3593a4edb",
}
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE inputs(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE originals(ordinal INTEGER PRIMARY KEY, occurrence_id TEXT UNIQUE NOT NULL, row_sha256 TEXT NOT NULL,
    subject TEXT NOT NULL, taxid TEXT NOT NULL, producer TEXT NOT NULL, census_role TEXT, qualified_owner INTEGER NOT NULL);
CREATE TABLE citations(cid TEXT PRIMARY KEY, line INTEGER NOT NULL, row_sha256 TEXT NOT NULL,
    pubmed TEXT NOT NULL, medline TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE membership(taxid TEXT NOT NULL, cid TEXT NOT NULL REFERENCES citations, position INTEGER NOT NULL,
    PRIMARY KEY(taxid,cid,position)) WITHOUT ROWID;
CREATE TABLE citation_dois(cid TEXT NOT NULL REFERENCES citations, doi TEXT NOT NULL, source_column TEXT NOT NULL,
    start INTEGER NOT NULL, stop INTEGER NOT NULL, literal TEXT NOT NULL, PRIMARY KEY(cid,source_column,start)) WITHOUT ROWID;
CREATE TABLE deposit_fields(ordinal INTEGER NOT NULL REFERENCES originals, doi TEXT NOT NULL, qualified INTEGER NOT NULL,
    witnesses TEXT NOT NULL, PRIMARY KEY(ordinal,doi)) WITHOUT ROWID;
CREATE TABLE library(doi TEXT PRIMARY KEY, lookup_row INTEGER NOT NULL, m1_body INTEGER NOT NULL,
    m5_body INTEGER NOT NULL) WITHOUT ROWID;
CREATE VIEW literal_matches AS SELECT d.ordinal,d.doi,d.qualified,m.cid,m.position,c.source_column,c.start
    FROM deposit_fields d JOIN originals o USING(ordinal) JOIN membership m USING(taxid)
    JOIN citation_dois c ON c.cid=m.cid AND c.doi=d.doi;
"""


def insert_taxa(db, report):
    for cid, citation in report["citations"].items():
        db.execute(
            "INSERT INTO citations VALUES(?,?,?,?,?)",
            (
                cid,
                citation["line"],
                citation["sha256"],
                citation["pubmed_id"],
                citation["medline_id"],
            ),
        )
        for entry in citation["doi_literals"]:
            col = entry["column"]
            require(col in ("url", "text"), "Unexpected native citation column")
            value = citation["url" if col == "url" else "citation_text"]
            start, stop = entry["span"]
            require(
                (entry["literal"], start, stop, entry["key"]) in doi_literals(value),
                "Native DOI literal does not match its source span",
            )
            db.execute(
                "INSERT INTO citation_dois VALUES(?,?,?,?,?,?)",
                (cid, entry["key"], col, start, stop, entry["literal"]),
            )
    for taxid, taxon in report["taxa"].items():
        for member in taxon["citations"]:
            cid, position = member["cit_id"], member["taxid_list_index"]
            require(
                0 <= position < report["citations"][cid]["native_taxid_list_length"],
                "Invalid taxon position",
            )
            db.execute("INSERT INTO membership VALUES(?,?,?)", (taxid, cid, position))


def deposit_works(row, records):
    works = {}
    for owner in row["deposit_citation_owners"]:
        record = records[str(owner["index"])]
        require(record["bacdive_id"] == owner["bacdive_id"], "Collection claimant identity differs")
        if not owner["possible_doi"]:
            continue
        mentions = defaultdict(list)
        for m in record["record_doi_mentions"]:
            if m["role"] == "reference_doi":
                k = (
                    m["normalized_doi"],
                    m["pointer"],
                    m["reference_pointer"],
                    str(m["reference_id"]),
                )
                mentions[k].append([m["raw_token"], m["start_char"], m["end_char"]])
        strict = set(owner["strict_doi"])
        require(
            not strict or (owner["resolution"] == "complete" and row["qualified_single_owner"]),
            "Unqualified collection claimant carries a strict DOI",
        )
        seen = set()
        for match in owner["matches"]:
            for binding in match["items"]:
                for item in binding["candidates"]:
                    for pointer, doi in item["typed_doi"]:
                        spans = mentions.get((doi, pointer, item["item"], str(binding["id"])))
                        require(
                            bool(spans),
                            "Numbered DOI is missing from the same record's typed occurrences",
                        )
                        witness = dict(
                            bacdive_id=owner["bacdive_id"],
                            field=match["field"],
                            token=match["token"],
                            ref_pointer=match["ref_pointer"],
                            ref_id=binding["id"],
                            item=item["item"],
                            doi_pointer=pointer,
                            literal_spans=spans,
                            status=match["status"],
                        )
                        qualified = doi in strict
                        if qualified:
                            require(
                                len(owner["matches"]) == len(binding["candidates"]) == 1
                                and match["status"] == "unique_reference_items",
                                "Ambiguous strict deposit",
                            )
                        witnesses = works.setdefault(doi, [])
                        witnesses.append(dict(qualified=qualified, **witness))
                        seen.add(doi)
        require(
            seen == set(owner["possible_doi"]) and strict <= seen, "Deposit DOI witnesses differ"
        )
    return works


def pilot_view(db, ordinal):
    queries = {
        "original": "SELECT * FROM originals WHERE ordinal=?",
        "deposit": "SELECT * FROM deposit_fields WHERE ordinal=? ORDER BY doi",
        "native": """SELECT m.*,c.line,c.row_sha256,c.pubmed,c.medline FROM originals o JOIN membership m
                    USING(taxid) JOIN citations c USING(cid) WHERE ordinal=? ORDER BY c.line,m.position""",
        "matches": "SELECT * FROM literal_matches WHERE ordinal=? ORDER BY doi,cid,position,source_column,start",
        "library": "SELECT l.* FROM library l JOIN deposit_fields d USING(doi) WHERE d.ordinal=? ORDER BY doi",
    }
    return encode({key: db.execute(query, (ordinal,)).fetchall() for key, query in queries.items()})


def build(root, out, saved_pilot):
    full = saved_pilot is not None
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous = protected(out / "pilot.json") if full else None
    if full:
        require(digest(previous) == saved_pilot, "Pilot digest differs")
    name = "full" if full else "pilot"
    source = FAMILY + "/" + name + ".json.gz"
    report = json.loads(gzip.decompress(checked_file(root / source, PINS[source])))
    rows = csv.reader(
        io.StringIO(checked_file(root / CENSUS, PINS[CENSUS]).decode()), delimiter="\t"
    )
    census = {int(n): (urn, sha, role) for n, urn, sha, role in rows}
    require(len(census) == 777, "Census count differs")
    parent_path = root / PARENT
    require(file_hash(parent_path) == PINS[PARENT], "Reviewer index differs")
    with (
        closing(
            sqlite3.connect(parent_path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as parent,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO inputs VALUES(?,?)",
            sorted((path, PINS[path]) for path in (source, CENSUS, PARENT)),
        )
        insert_taxa(db, report)
        for row in report["originals"]:
            n, urn, sha = row["ordinal"], row["occurrence_id"], row["row_sha256"]
            taxid = row["target"].removeprefix("NCBITaxon:")
            require(
                row["source"] == "infores:bacdive"
                and row["target"] == "NCBITaxon:" + taxid
                and taxid in report["taxa"]
                and identity(n, row) == urn,
                "Taxon or release identity differs",
            )
            saved = census.get(n)
            require(saved is None or saved[:2] == (urn, sha), "Census original differs")
            db.execute(
                "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?)",
                (
                    n,
                    urn,
                    sha,
                    row["subject"],
                    taxid,
                    json_text(row["producer"]),
                    saved[2] if saved else None,
                    int(row["qualified_single_owner"]),
                ),
            )
            for doi, witnesses in deposit_works(row, report["raw_records"]).items():
                db.execute(
                    "INSERT INTO deposit_fields VALUES(?,?,?,?)",
                    (n, doi, int(any(w["qualified"] for w in witnesses)), json_text(witnesses)),
                )
        db.execute("CREATE INDEX membership_cid ON membership(cid,taxid)")
        db.execute("CREATE INDEX citation_doi_key ON citation_dois(doi,cid)")
        db.execute("CREATE INDEX deposit_key ON deposit_fields(doi,ordinal)")
        for (doi,) in db.execute("SELECT DISTINCT doi FROM deposit_fields ORDER BY doi"):
            held = parent.execute(
                """SELECT w.lookup_row,COALESCE(b.m1,0),COALESCE(b.m5,0) FROM works w
                LEFT JOIN body_keys b USING(doi) WHERE w.doi=? AND w.numbered_mentions+w.bibliography_mentions>0""",
                (doi,),
            ).fetchone()
            require(held is not None, "Deposit DOI outside measured native roster")
            db.execute("INSERT INTO library VALUES(?,?,?,?)", (doi, *held))
        control_ordinal = (
            json.loads(previous)["original"][0][0] if full else report["originals"][0]["ordinal"]
        )
        pilot = pilot_view(db, control_ordinal)
        sample = json.loads(pilot)
        require(
            len(sample["original"]) == len(sample["deposit"]) == 1
            and len(sample["native"]) == 2
            and not sample["matches"]
            and sample["library"][0][2:] == [1, 1],
            "Pilot sources or bodies differ",
        )
        if full:
            require(previous == pilot, "Full build changed the saved pilot")
            counts = db.execute("""SELECT count(DISTINCT ordinal),
                count(DISTINCT CASE WHEN qualified THEN ordinal END) FROM deposit_fields""").fetchone()
            require(
                len(report["originals"]) == 151558 and counts == (16550, 16535),
                "Family scope differs",
            )
        require(
            db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "SQLite integrity failed"
        )
        require(
            db.execute("PRAGMA foreign_key_check").fetchone() is None, "Missing source relation"
        )
        require(file_hash(parent_path) == PINS[PARENT], "Reviewer index changed")
        db.commit()
        publish(out / (name + ".sqlite"), db.serialize(), allow_identical=True)
        if not full:
            publish(out / "pilot.json", pilot, allow_identical=True)
        print(name, len(report["originals"]), digest(pilot))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verified-pilot-sha256")
    args = parser.parse_args()
    build(args.root, args.out, args.verified_pilot_sha256)
