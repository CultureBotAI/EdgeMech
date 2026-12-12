"""Build a private, offline original/DOI/source/holdings index (EdgeMech coverage, 2026-12-12).

Inputs are the frozen DOI lookup, dated census and coverage, two field-source
indexes, one diagnostic and two hosts' saved library measurements. The pilot
projects one ordinal. The full build reopens its pinned projection. Both use
the same tables and readers. No external sources or scheduler are accessed.
"""

import argparse
import csv
import gzip
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_reviewer_fields_20261212 import populate_fields
from bacdive_reviewer_holdings_20261212 import CONTROL, CONTROL_OBJECT, ROSTER, V10, load_holdings
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

RELEASE = "release-field-citation-evidence-20261212/full.sqlite"
DIAGNOSTIC = "release-field-citation-evidence-20261212/diagnostic-5990711.json"
INVERSE = "bacdive-field-dois-outside-release-cell-20261212/position-extent/full.sqlite"
LOOKUP = "portable-journal-issue-v10-20261212/doi-lookup-v10.tsv.gz"
COVERAGE = "doi-census-coverage-776-journal-v10-20261212/verified/doi-case-coverage.tsv.gz"
CENSUS = "task173-census-285-20261212/handoff/exact-776.tsv"
PINS = {
    RELEASE: "92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030",
    DIAGNOSTIC: "7722d2c1e04de11999ebbe85bbbce58dedf8f597a6fefbf1139ee2a0f7f4a31e",
    INVERSE: "a667c2d78427cd005f4ff153f79494b19c0ad85b1e4e367e23e3c71a11a5b4d5",
    LOOKUP: V10,
    COVERAGE: "e699b807492b5b06050375f9d88efcf9181dd23d842720b984e93c18fff45ad3",
    CENSUS: "680b5dda2f48b3a95c1a044a441a630e781c2779e13846da8562512a042b4a92",
}
PILOT = 3195990
ROLE_COUNTS = ["authored_any_saved_link", "historical_only_any_saved_link", "reported_only_any_saved_link"]
COVERAGE_COLUMNS = [f"{role}_{route}" for role in ("authored", "historical_only", "reported_only")
                    for route in ("any_saved_link", "numbered", "bibliography", "release_publications",
                                  "record_pmid_only_reference", "record_pmid_only_bibliography",
                                  "record_numbered_title", "release_publications_attributed_pmid")]
COVERAGE_COLUMNS.extend(("direct_field_literal", "direct_field_work"))
SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE sources(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE works(
    doi TEXT PRIMARY KEY, lookup_row INTEGER UNIQUE NOT NULL, numbered_mentions INTEGER NOT NULL,
    bibliography_mentions INTEGER NOT NULL, source_routes TEXT NOT NULL,
    authored_link_count INTEGER NOT NULL, historical_link_count INTEGER NOT NULL, reported_link_count INTEGER NOT NULL,
    coverage_json TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE originals(
    ordinal INTEGER PRIMARY KEY, occurrence_id TEXT NOT NULL, row_sha256 TEXT NOT NULL,
    predicate TEXT NOT NULL, release_doi TEXT, census_role TEXT
);
CREATE TABLE field_citations(
    ordinal INTEGER NOT NULL REFERENCES originals, doi TEXT NOT NULL REFERENCES works DEFERRABLE INITIALLY DEFERRED,
    origin TEXT NOT NULL CHECK(origin IN ('release','inverse')),
    support TEXT NOT NULL CHECK(support IN ('sole','all','some','later_raw','held')),
    source_class TEXT, source_sha256 TEXT, record_pointer TEXT, evidence_json TEXT NOT NULL,
    PRIMARY KEY(ordinal,doi)
) WITHOUT ROWID;
CREATE TABLE holdings(
    host TEXT NOT NULL, doi TEXT NOT NULL REFERENCES works, state TEXT NOT NULL, kind TEXT NOT NULL,
    record_sha256 TEXT NOT NULL, object_sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, observed_utc TEXT NOT NULL,
    PRIMARY KEY(host,doi,record_sha256)
) WITHOUT ROWID;
CREATE TABLE external_lookup(
    host TEXT NOT NULL, doi TEXT NOT NULL REFERENCES works, pmid TEXT NOT NULL,
    doi_matched INTEGER NOT NULL, pmid_matched INTEGER NOT NULL, observed_utc TEXT NOT NULL,
    PRIMARY KEY(host,doi,pmid)
) WITHOUT ROWID;
CREATE VIEW body_keys AS
    SELECT doi, MAX(host='m1') AS m1, MAX(host='m5') AS m5 FROM holdings
    WHERE state='verified_local_bytes' AND kind IN ('pdf','fulltext') GROUP BY doi;
"""


def read_census(data):
    census = {}
    for line in data.decode().splitlines():
        ordinal, occurrence, sha, role = line.split("\t")
        number = int(ordinal)
        require(number not in census, "Duplicate census ordinal")
        census[number] = occurrence, sha, role
    require(len(census) == 776 and sum(row[2] in {"authored","authored_and_historical"}
                                      for row in census.values()) == 285,
            "Wrong dated census")
    return census


def tsv(data):
    return csv.DictReader(io.StringIO(gzip.decompress(data).decode()), delimiter="\t")


def insert_works(db, lookup, coverage, selected=None, *, native_roster=None):
    seen, literal = set(), set()
    for row_number, (row, covered) in enumerate(zip(lookup, coverage, strict=True), 1):
        doi = row["doi"]
        require(doi == covered["doi"], "Coverage/lookup DOI order differs")
        require(doi and doi not in seen, "Empty or duplicate DOI")
        seen.add(doi)
        require(list(covered) == ["doi", *COVERAGE_COLUMNS], "Unexpected coverage columns")
        numbered, bibliography = int(row["literal_numbered_reference_mentions"]), int(row["literal_bibliography_mentions"])
        require(numbered >= 0 and bibliography >= 0, "Negative native mention count")
        if numbered or bibliography:
            literal.add(doi)
        if selected is not None and doi not in selected:
            continue
        counts = {key: int(value) for key, value in covered.items() if key != "doi"}
        require(len(counts) == 26 and all(n >= 0 for n in counts.values()), "Invalid coverage columns")
        db.execute("INSERT INTO works VALUES(?,?,?,?,?,?,?,?,?)",
                   (doi, row_number, numbered, bibliography, row["v10_source_routes"],
                    *(counts[key] for key in ROLE_COUNTS), json.dumps(counts, sort_keys=True)))
    require(selected is None or selected <= seen, "Selected DOI absent from work lookup")
    require(native_roster is None or native_roster == literal, "Native literal DOI roster differs")


def insert_observations(db, table, rows, selected):
    require(table in {"holdings", "external_lookup"}, "Unknown observations table")
    placeholders = ",".join("?" for _ in rows[0])
    db.executemany(f"INSERT INTO {table} VALUES({placeholders})",
                   (row for row in rows if selected is None or row[1] in selected))


def pilot_projection(db):
    def read(sql):
        return [dict(r) for r in db.execute(sql, (PILOT,))]

    keys = "SELECT doi FROM field_citations WHERE ordinal=?"
    return {
        "original": read("SELECT * FROM originals WHERE ordinal=?"),
        "fields": read("SELECT * FROM field_citations WHERE ordinal=? ORDER BY doi"),
        "works": read(f"SELECT * FROM works WHERE doi IN ({keys}) ORDER BY doi"),
        "holdings": read(f"SELECT * FROM holdings WHERE doi IN ({keys}) ORDER BY host,doi,record_sha256"),
        "external": read(f"SELECT * FROM external_lookup WHERE doi IN ({keys}) ORDER BY host,doi,pmid"),
    }


def validate_pilot(projection):
    fields = projection["fields"]
    require([(r["doi"], r["origin"], r["support"], r["record_pointer"]) for r in fields] == [
        ("10.1099/ijs.0.65499-0", "release", "some", "/11480"),
        (CONTROL[0], "inverse", "some", "/11480"),
    ], "Two-route pilot field identities differ")
    body_hosts = {r["host"] for r in projection["holdings"]
                  if r["doi"] == CONTROL[0] and r["state"] == "verified_local_bytes"
                  and r["kind"] == "fulltext" and r["object_sha256"] == CONTROL_OBJECT and r["size_bytes"] == 141076}
    require(body_hosts == {"m1", "m5"}, "Two-host control payload differs")
    require(len(projection["original"]) == 1 and len(projection["works"]) == 2,
            "Wrong original or DOI cardinality in pilot")


def summary(db):
    def read(sql):
        return [dict(r) for r in db.execute(sql)]

    def scope(group):
        return read(f"""SELECT {group} AS scope, count(*) AS pairs, count(DISTINCT f.ordinal) AS originals,
            count(DISTINCT f.doi) AS doi_keys, count(b.doi) AS pairs_with_body_either_host,
            coalesce(sum(b.m5),0) AS pairs_with_m5_body FROM field_citations f JOIN originals USING(ordinal)
            LEFT JOIN body_keys b ON b.doi=f.doi GROUP BY 1 ORDER BY 1""")

    return {
        "work_table": read("""SELECT count(*) AS doi_keys,
            sum(numbered_mentions+bibliography_mentions>0) AS literal_keys, sum(numbered_mentions) AS numbered_mentions,
            sum(bibliography_mentions) AS bibliography_mentions, sum(authored_link_count+historical_link_count+
            reported_link_count>0) AS keys_with_saved_case_link FROM works""")[0],
        "field_index": read("""SELECT count(*) AS pairs, count(DISTINCT ordinal) AS originals,
            count(DISTINCT doi) AS doi_keys FROM field_citations""")[0],
        "field_support": scope("f.support"), "census_role": scope("coalesce(census_role,'outside')"),
        "library": read("""SELECT host, count(DISTINCT doi) AS catalogued,
            count(DISTINCT CASE WHEN state='verified_local_bytes' THEN doi END) AS verified_keys,
            count(DISTINCT CASE WHEN state='verified_local_bytes' AND kind IN ('pdf','fulltext') THEN doi END)
            AS body_keys FROM holdings GROUP BY host ORDER BY host"""),
        "external": read("""SELECT host,count(*) AS pairs,sum(doi_matched) AS doi_matches,
            sum(pmid_matched) AS pmid_matches FROM external_lookup GROUP BY host ORDER BY host"""),
    }


def validate_full(db, report):
    require(tuple(report["work_table"].values()) == (85133, 84671, 173899, 57456, 1251), "Work roster differs")
    require(tuple(report["field_index"].values()) == (289905, 289094, 3390), "Field pair total differs")
    require({r["scope"]: r["pairs"] for r in report["field_support"]} ==
            {"sole": 270478, "all": 191, "some": 18874, "later_raw": 361, "held": 1}, "Field strata differ")
    require(not db.execute("""SELECT 1 FROM field_citations f JOIN works w USING(doi)
            WHERE w.numbered_mentions+w.bibliography_mentions=0 LIMIT 1""").fetchone(),
            "Field DOI outside literal roster")
    require([(r["pairs"], r["doi_matches"], r["pmid_matches"]) for r in report["external"]]
            == [(469, 0, 0), (469, 0, 0)], "Dated external inventory differs")


def build(root, output, pilot_sha=None):
    expanded = pilot_sha is not None
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    pilot_path = output / "pilot.json"
    previous = protected(pilot_path) if expanded else None
    if expanded:
        require(digest(previous) == pilot_sha, "Prior pilot digest differs")
    release_image = checked_file(root / RELEASE, PINS[RELEASE])
    inverse_image = checked_file(root / INVERSE, PINS[INVERSE])
    census = read_census(checked_file(root / CENSUS, PINS[CENSUS]))
    diagnostic = json.loads(checked_file(root / DIAGNOSTIC, PINS[DIAGNOSTIC]))
    with (closing(sqlite3.connect(":memory:")) as released, closing(sqlite3.connect(":memory:")) as inverse,
          closing(sqlite3.connect(":memory:")) as db):
        released.deserialize(release_image)
        inverse.deserialize(inverse_image)
        del release_image, inverse_image
        for connection in (db, released, inverse):
            connection.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        populate_fields(db, released, inverse, diagnostic, census, None if expanded else PILOT)
        # Parent DOI inserts check the deferred child references by DOI.
        db.execute("CREATE INDEX by_doi ON field_citations(doi,ordinal)")
        selected = None if expanded else {r[0] for r in db.execute("SELECT doi FROM field_citations")}
        native, external, input_pins = load_holdings(root)
        roster = set(gzip.decompress(checked_file(root / ROSTER, input_pins[ROSTER])).decode().splitlines())
        insert_works(db, tsv(checked_file(root / LOOKUP, PINS[LOOKUP])),
                     tsv(checked_file(root / COVERAGE, PINS[COVERAGE])), selected, native_roster=roster)
        db.executemany("INSERT INTO sources VALUES(?,?)", sorted((PINS | input_pins).items()))
        insert_observations(db, "holdings", native, selected)
        insert_observations(db, "external_lookup", external, selected)
        db.commit()
        projection = pilot_projection(db)
        validate_pilot(projection)
        sample = encode(projection)
        if expanded:
            require(previous == sample, "Full index disagrees with persisted pilot")
        require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite integrity check failed")
        require(db.execute("PRAGMA foreign_key_check").fetchone() is None, "Unresolved foreign key")
        report = summary(db)
        if expanded:
            validate_full(db, report)
        name = "full" if expanded else "pilot"
        data = db.serialize()
        publish(output / (name + ".sqlite"), data, allow_identical=True)
        if not expanded:
            publish(pilot_path, sample, allow_identical=True)
        report.update(database_sha256=digest(data), pilot_sha256=digest(sample))
        publish(output / (name + "-summary.json"), encode(report), allow_identical=True)
        print(json.dumps(report, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--full-from-pilot-sha256", dest="pilot_sha")
    args = parser.parse_args()
    build(args.evidence_root, args.output, args.pilot_sha)


if __name__ == "__main__":
    main()
