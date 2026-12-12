"""Index dated BacDive field and LPSN taxon-work evidence for EdgeMech, 2026-12-12.

Inputs: the private strain-to-LPSN family lookup, reviewer index, exact census,
saved M1 catalogue and local library. Output: a private SQLite supplement with
each original, its numbered field witness, endpoint bibliography and typed DOI
availability. The selected original exercises the same joins as the full run.
"""

import argparse
import gzip
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from build_bacdive_reviewer_work_index_20261212 import CENSUS, PINS, read_census
from index_release_field_citation_evidence_20261212 import identity
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FAMILY = "bacdive-lpsn-strain-sources-20261211"
PARENT = "bacdive-reviewer-work-availability-776-20261212/verified/full.sqlite"
CATALOG = "resident-offcohort-primary-xml-delta-next-20261212/catalog.json"
INPUTS = {
    PARENT: "c3a28e199b40d22d3c76f38f3f22498ede5f85a52c96b6ea252ba1af5c2c8e00",
    CATALOG: "e9f438830569a7791f894bc6ee4fff2883e51a6e8016049ce6967597f593b961",
    FAMILY + "/full.json.gz": "222aa11ba2c4330f31c390e169cd8df73a18c9fe7aa015aeacd517f564616bb4",
    FAMILY + "/pilot.json.gz": "32daf1ba41d97e119dd9b8392df71616d1d7a3f933928de15d9e178505470a29",
    CENSUS: PINS[CENSUS],
}
DATABASE_WORK = "10.1099/ijsem.0.004332"
CONTROL_RECORD = "f665f101c78e24dc539ac612103524ed46ad10572fed7e1d60166ab7662938cb"
CONTROL_OBJECT = "c32760ab6eae2a79b4e65a28565f5aacca4d4d9b8379dd888854b94fdd71149d"
CANARY = 3059059
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE inputs(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE originals(ordinal INTEGER PRIMARY KEY, occurrence_id TEXT UNIQUE NOT NULL,
    row_sha256 TEXT NOT NULL, producer_row_sha256 TEXT NOT NULL, bacdive_id INTEGER NOT NULL,
    target TEXT NOT NULL, route TEXT NOT NULL, census_role TEXT, in_parent INTEGER NOT NULL,
    field_doi_in_parent INTEGER NOT NULL, field_witnesses TEXT NOT NULL);
CREATE TABLE roles(ordinal INTEGER NOT NULL REFERENCES originals, role TEXT NOT NULL, item INTEGER NOT NULL,
    doi TEXT NOT NULL, spelling TEXT NOT NULL, source_pointer TEXT NOT NULL, source_sha256 TEXT NOT NULL,
    PRIMARY KEY(ordinal,role,item)) WITHOUT ROWID;
CREATE TABLE works(doi TEXT PRIMARY KEY, v10_lookup_row INTEGER, literal_native INTEGER NOT NULL,
    m5_lookup_scope TEXT NOT NULL, m5_verified_body INTEGER) WITHOUT ROWID;
CREATE TABLE m1_records(doi TEXT NOT NULL REFERENCES works, record_sha256 TEXT NOT NULL, kind TEXT NOT NULL,
    object_sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, verified_bytes INTEGER NOT NULL,
    PRIMARY KEY(doi,record_sha256)) WITHOUT ROWID;
CREATE VIEW with_body AS SELECT w.*, EXISTS (SELECT 1 FROM m1_records r WHERE r.doi=w.doi
    AND r.verified_bytes=1 AND r.kind IN ('pdf','fulltext')) AS m1_verified_body FROM works w;
"""


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def field_witnesses(row):
    require(row["unique_field_owner_doi_keys"] == [DATABASE_WORK] and row["raw_records"], "Unexpected field work")
    witnesses = []
    for raw in row["raw_records"]:
        refs = raw["field_references"]
        require(len(refs) == 1 and len(refs[0]["candidates"]) == 1, "Ambiguous numbered reference")
        owner = refs[0]
        item = owner["candidates"][0]
        require(item["doi_keys"] == [DATABASE_WORK] and item["raw_id"] == owner["raw_id"],
                "Field and numbered reference disagree")
        require(owner["pointer"] == raw["name_parent"] + "/@ref" and
                raw["name_field"].startswith(raw["name_parent"] + "/"), "Name field pointer differs")
        matches = [v for v in raw["record_doi_occurrences"] if v["key"] == DATABASE_WORK
                   and v["role"] == "reference_doi" and v["item"] == item["pointer"]]
        require(len(matches) == 1 and matches[0]["pointer"] == item["pointer"] + "/doi~1url",
                "Missing immediate DOI field")
        hits = raw["gss_matches"]
        require(len(hits) == 1, "Ambiguous name resolution")
        hit = hits[0]
        route = row["source_disposition"]
        require(hit["route"] == raw["disposition"] == route and hit["resolved"] == row["target"]
                and hit["chain"] and hit["source"] == hit["chain"][0], "Name resolution misses original target")
        if route == "retained_noncurrent":
            require(hit["source"] == row["target"], "Retained name differs from original target")
        else:
            require(route in {"direct_correct", "redirected_correct"} and hit["chain"][-1] == row["target"],
                    "Resolved chain differs from original target")
        witnesses.append({"name_field": raw["name_field"], "ref_pointer": owner["pointer"],
                          "ref_id": owner["raw_id"], "doi_pointer": matches[0]["pointer"],
                          "doi_spelling": matches[0]["literal"], "gss_matches": raw["gss_matches"]})
    return witnesses


def target_roles(source):
    for field, role in (("publication_doi", "taxon_publication"), ("ijsem_list_doi", "nomenclatural_list")):
        if source.get(field):
            yield role, 0, source[field], f"/{field}"
    for position, item in enumerate(source.get("emendations", [])):
        for field, role in (("publication_doi", "emendation"), ("ijsem_list_doi", "emendation_list")):
            if item.get(field):
                require(item["index"] == position, "Emendation position differs")
                yield role, position, item[field], f"/emendations/{position}/{field}"


def add_original(db, parent, census, row, source):
    n = row["ordinal"]
    urn, sha = row["occurrence_id"], row["row_sha256"]
    require(identity(n, row) == urn, "Invalid occurrence identity")
    saved = census.get(n)
    require(saved is None or saved[:2] == (urn, sha), "Census identity differs")
    prior = parent.execute("SELECT occurrence_id,row_sha256 FROM originals WHERE ordinal=?", (n,)).fetchone()
    require(prior is None or prior == (urn, sha), "Reviewer index identity differs")
    in_parent = parent.execute("SELECT 1 FROM field_citations WHERE ordinal=? AND doi=?", (n, DATABASE_WORK)).fetchone()
    witnesses = field_witnesses(row)
    db.execute("INSERT INTO originals VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
        n, urn, sha, row["producer_row_sha256"], row["bacdive_id"], row["target"], row["source_disposition"],
        saved[2] if saved else None, int(prior is not None), int(in_parent is not None),
        json.dumps(witnesses, sort_keys=True)))
    db.execute("INSERT INTO roles VALUES(?,?,?,?,?,?,?)", (n, "bacdive_name_field", 0, DATABASE_WORK,
               witnesses[0]["doi_spelling"], witnesses[0]["doi_pointer"], source["raw_digest"]))
    for role, position, spelling, pointer in target_roles(source["lpsn"]):
        db.execute("INSERT INTO roles VALUES(?,?,?,?,?,?,?)", (n, role, position, spelling.lower(),
                   spelling, pointer, source["lpsn"]["sha256"]))


def add_works(db, parent, catalogue, library):
    by_key = {}
    for pin, record in catalogue.items():
        for key in {i[4:].lower() for i in record["identifiers"] if i.startswith("doi:")}:
            by_key.setdefault(key, []).append((pin, record))
    for (doi,) in db.execute("SELECT DISTINCT doi FROM roles ORDER BY doi"):
        work = parent.execute("SELECT lookup_row,numbered_mentions+bibliography_mentions FROM works WHERE doi=?",
                              (doi,)).fetchone()
        native = bool(work and work[1])
        body = parent.execute("SELECT m5 FROM body_keys WHERE doi=?", (doi,)).fetchone()
        external = parent.execute("SELECT doi_matched FROM external_lookup WHERE host='m5' AND doi=?",
                                  (doi,)).fetchall()
        scope = "native_08_utc" if native else ("external_05_utc" if external else "unmeasured")
        require(not any(v[0] for v in external), "Recheck positive external observation")
        db.execute("INSERT INTO works VALUES(?,?,?,?,?)", (doi, work[0] if work else None, int(native), scope,
                   int(bool(body and body[0])) if scope != "unmeasured" else None))
        for pin, record in by_key.get(doi, []):
            require(json.loads(checked_file(library / "records" / (pin + ".json"), pin)) == record,
                    "Catalogue entry differs from retained canonical")
            sha = record["object_sha256"]
            path = library / "objects" / "sha256" / sha[:2] / sha
            present = path.is_file()
            if present:
                require(path.stat().st_size == record["size_bytes"] and file_hash(path) == sha, "Payload differs")
            db.execute("INSERT INTO m1_records VALUES(?,?,?,?,?,?)", (doi, pin, record["kind"], sha,
                       record["size_bytes"], int(present)))


def verify_m1_body_control(db):
    control = db.execute(
        "SELECT kind,object_sha256,size_bytes,verified_bytes FROM m1_records WHERE doi=? AND record_sha256=?",
        (DATABASE_WORK, CONTROL_RECORD),
    ).fetchone()
    require(control == ("fulltext", CONTROL_OBJECT, 34642, 1), "M1 database-paper body control failed")


def projection(db):
    output = {}
    for table, sql in {
        "original": "SELECT * FROM originals WHERE ordinal=?",
        "roles": "SELECT * FROM roles WHERE ordinal=? ORDER BY role,item",
        "works": "SELECT * FROM works WHERE doi IN (SELECT doi FROM roles WHERE ordinal=?) ORDER BY doi",
        "m1": "SELECT * FROM m1_records WHERE doi IN (SELECT doi FROM roles WHERE ordinal=?) ORDER BY doi,record_sha256",
    }.items():
        output[table] = db.execute(sql, (CANARY,)).fetchall()
    return encode(output)


def build(root, library, out, pilot_sha=None):
    full = pilot_sha is not None
    out.mkdir(parents=True, mode=0o700, exist_ok=True)
    if full:
        previous = protected(out / "pilot.json")
        require(digest(previous) == pilot_sha, "Private pilot differs")
    name = "full" if full else "pilot"
    path = FAMILY + "/" + name + ".json.gz"
    report = json.loads(gzip.decompress(checked_file(root / path, INPUTS[path])))
    catalogue = json.loads(checked_file(root / CATALOG, INPUTS[CATALOG]))
    census = read_census(checked_file(root / CENSUS, INPUTS[CENSUS]))
    parent_path = root / PARENT
    require(file_hash(parent_path) == INPUTS[PARENT], "Reviewer database differs")
    with closing(sqlite3.connect(parent_path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as parent, \
            closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO inputs VALUES(?,?)", sorted((k, INPUTS[k]) for k in (CENSUS, CATALOG, path, PARENT)))
        for row in report["originals"]:
            add_original(db, parent, census, row, {"raw_digest": report["inputs"]["raw"],
                         "lpsn": report["lpsn_sources"][row["target"]]})
        add_works(db, parent, catalogue, library)
        verify_m1_body_control(db)
        db.execute("CREATE INDEX roles_by_doi ON roles(doi,ordinal)")
        db.commit()
        sample = projection(db)
        require(len(json.loads(sample)["roles"]) == 4 and len(json.loads(sample)["original"]) == 1,
                "Missing or incorrect reference pilot")
        if full:
            require(previous == sample, "Full projection differs from saved pilot")
        counts = dict(db.execute("SELECT role,count(DISTINCT ordinal) FROM roles GROUP BY role"))
        require(counts.get("bacdive_name_field") == (62096 if full else 1), "Unexpected field count")
        if full:
            require(counts["taxon_publication"] == 45316 and counts["nomenclatural_list"] == 57979
                    and counts["emendation"] == 12993, "Taxon and list coverage differs")
        require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                and db.execute("PRAGMA foreign_key_check").fetchone() is None, "Integrity check failed")
        require(file_hash(parent_path) == INPUTS[PARENT], "Reviewer database changed")
        publish(out / (name + ".sqlite"), db.serialize(), allow_identical=True)
        if not full:
            publish(out / "pilot.json", sample, allow_identical=True)
        print(json.dumps({"counts": counts, "pilot_sha256": digest(sample)}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--full-from-pilot-sha256")
    args = parser.parse_args()
    build(args.root, args.library, args.output, args.full_from_pilot_sha256)
