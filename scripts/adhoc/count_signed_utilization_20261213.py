"""Measure opposing BacDive utilization observations in one frozen release (2026-12-13).

Inputs are the September release and scope manifests, physical member, METPO
dictionary, a qualified field-map SQLite database, and dated four-column case
ledgers. The pilot accepts an exact subject and object. Only aggregates leave
the in-memory database. No source acquisition or scientific decisions.
"""

import argparse
import bisect
import csv
import hashlib
import json
import re
import sqlite3
import zlib
from collections import Counter
from contextlib import closing
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def scope_bits(path, manifest_sha, member):
    scope = json.loads(path.read_bytes())
    checked(scope["format"] == "edgemech-release-eligibility/v1" and
            scope["rule"] == "exclude_all_exact_admitted_ontology_tuples" and
            scope["rule_fields"] == ["subject", "predicate", "object", "primary_knowledge_source"]
            and scope["phase"] == "full" and scope["release_manifest_sha256"] == manifest_sha
            and scope["edge_member_sha256"] == member["sha256"], "unrelated scope")
    ends, shards, eligible = [], [], 0
    for part in scope["partitions"]:
        start, end = part["first"], part["last"]
        checked(start == (ends[-1] if ends else 0) + 1 and end >= start, "scope interval")
        compressed = (path.parent / part["file"]).read_bytes()
        checked(sha(compressed) == part["sha256"], "compressed bitmap")
        bits = zlib.decompress(compressed)
        size = end - start + 1
        count = sum(b.bit_count() for b in bits)
        checked(sha(bits) == part["bitmap_sha256"] and len(bits) == (size + 7) // 8
                and (size % 8 == 0 or bits[-1] >> (size % 8) == 0)
                and count == part["eligible"] and size-count == part["excluded"], "bitmap")
        eligible += count
        ends.append(end)
        shards.append(bits)
    checked(ends[-1] == member["rows"] == scope["occurrences"] and eligible == scope["eligible"]
            and ends[-1] - eligible == scope["excluded"],
            "scope totals")
    return ends, shards


def dictionary(path):
    mapping = {}
    signs = Counter()
    with path.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            predicate = row["ID"]
            if not re.fullmatch(r"METPO:20000(?:0[2-9]|[1-4][0-9]|5[01])", predicate):
                continue
            assay = tuple(re.findall(r"'([^']+)'", row["synonym property and value TUPLES"]))
            sign = row["assay outcome"]
            checked(assay and sign in ("+", "-") and predicate not in mapping, "predicate")
            checked(row["synonym source"] == "https://bacdive.dsmz.de/" and
                    row["parent property"] == "organism interacts with chemical", "assay domain")
            mapping[predicate] = ("|".join(assay), sign)
            signs[assay, sign] += 1
    checked(len(mapping) == 50 and all(signs[a, "+"] == signs[a, "-"] == 1 for a, _ in signs),
            "expected 25 paired utilization predicates")
    return mapping


def occurrence(manifest_sha, member_sha, ordinal, row_sha):
    return occurrence_id(manifest_sha256=manifest_sha, member="merged-kg_edges.tsv",
                         member_sha256=member_sha, row_number=ordinal, row_sha256=row_sha)


AUTHORED = {"authored", "authored_and_historical", "m1_only_six_axis"}


def literal_doi(token):
    match = re.fullmatch(r"(doi:|https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/\S+)", token, re.I)
    if match:
        prefix = (match[1] or "").lower()
        return match[2], ("typed" if prefix == "doi:" else "resolver" if prefix else "bare")
    checked(not token.lower().startswith(("doi:", "https://doi.org/", "http://doi.org/",
                                          "https://dx.doi.org/", "http://dx.doi.org/")),
            "invalid DOI token in publications")
    return None


def load_ledgers(db, paths, manifest_sha, member):
    identities = {}
    previous = {}
    for path in paths:
        current = {}
        for ordinal, key, row_sha, role in csv.reader(path.read_text().splitlines(), delimiter="\t"):
            ordinal = int(ordinal)
            checked(1 <= ordinal <= member["rows"] and ordinal not in current, "duplicate/outside ordinal")
            checked(role in AUTHORED | {"historical_only", "reported_only"}, "unknown census role")
            checked(key == occurrence(manifest_sha, member["sha256"], ordinal, row_sha), "ledger identity")
            checked(identities.setdefault(ordinal, row_sha) == row_sha, "inconsistent case identity")
            db.execute("INSERT INTO ledger VALUES(?,?,?,?)", (path.name, ordinal, role, role in AUTHORED))
            current[ordinal] = role
        checked(previous.items() <= current.items(), "ledger lost or relabeled a predecessor")
        previous = current
    return identities


def read_release(db, args, manifest_sha, member, identities):
    ends, shards = scope_bits(args.scope, manifest_sha, member)
    mapping = dictionary(args.dictionary)
    digest = hashlib.sha256()
    seen = set()
    with args.member.open("rb") as stream:
        header = stream.readline()
        digest.update(header)
        fields = header.rstrip(b"\n").decode().split("\t")
        cols = [fields.index(f) for f in ("subject", "predicate", "object", "primary_knowledge_source",
                                          "publications")]
        for ordinal, raw in enumerate(stream, 1):
            digest.update(raw)
            case = ordinal in identities
            relevant = b"\tinfores:bacdive\t" in raw and b"\tMETPO:20000" in raw
            if not case and not relevant:
                continue
            part = bisect.bisect_left(ends, ordinal)
            checked(part < len(ends), "original outside frozen bitmap")
            offset = ordinal-1 - (ends[part-1] if part else 0)
            eligible = bool(shards[part][offset // 8] & (1 << (offset % 8)))
            if case:
                checked(sha(raw) == identities[ordinal], "case physical row changed")
                checked(eligible, "census contains an excluded original")
                seen.add(ordinal)
            if not eligible or not relevant:
                continue
            row = raw.removesuffix(b"\n").decode().split("\t")
            s, p, o, src, pubs = (row[i] for i in cols)
            if src != "infores:bacdive" or p not in mapping:
                continue
            if args.pilot and (s, o) != tuple(args.pilot):
                continue
            checked(s.startswith("kgmicrobe.strain:bacdive_") and o, "unexpected endpoint")
            assay, sign = mapping[p]
            db.execute("INSERT INTO signed VALUES(?,?,?,?,?,?)", (ordinal, sha(raw), s, o, assay, sign))
            for token in pubs.split("|"):
                parsed = literal_doi(token)
                if parsed:
                    literal, form = parsed
                    db.execute("INSERT INTO cites VALUES(?,?,?,?)", (ordinal, literal, literal.lower(), form))
    checked(ordinal == member["rows"] and digest.hexdigest() == member["sha256"]
            and seen == identities.keys(), "release/ledger mismatch")


def read_supplement(db, path, manifest_sha, member_sha):
    pairs = set()
    for row in csv.DictReader(path.read_text().splitlines(), delimiter="\t"):
        ordinal, doi = int(row["ordinal"]), row["doi"]
        key = ordinal, doi
        checked(key not in pairs and not db.execute(
            "SELECT 1 FROM field.pairs WHERE ordinal=? AND doi=?", key).fetchone(),
            "repeated supplemental pair")
        pairs.add(key)
        checked(row["attribution"] in {"unique_source_field", "alternative_fields_different_numbered_sources"},
                "unrecognized supplemental attribution")
        checked(row["occurrence_id"] == occurrence(manifest_sha, member_sha, ordinal, row["row_sha256"]),
                "supplement occurrence mismatch")
        selected = db.execute("SELECT h FROM opposed WHERE o=?", (ordinal,)).fetchone()
        if selected:
            checked(selected[0] == row["row_sha256"], "supplement physical mismatch")
            db.execute("INSERT INTO field_pair VALUES(?,?,?,?)",
                       (ordinal, doi, row["attribution"] == "unique_source_field", row["attribution"]))


# Qualification contract used in the seven-map roster and catalogue supplement.
QUALIFIED = {
    "all_matching_bactotraits_fields", "all_matching_fields", "common_to_all_matching_fields",
    "matched_all_alternative_positions", "matched_unique_position", "own_name_reference",
    "qualified_owner", "reconstructed_single_generating_field", "single_matching_bactotraits_field",
    "single_matching_field", "unique_source_field",
}
NONQUALIFYING = {
    "matched_some_alternative_positions", "outside_physically_mapped_population", "possible_owner_only",
    "some_matching_bactotraits_fields", "some_matching_fields", "some_matching_fields_only",
    "unresolved_source_position", "alternative_fields_different_numbered_sources",
}


def run(args):
    manifest_bytes = args.manifest.read_bytes()
    manifest_sha = sha(manifest_bytes)
    member = json.loads(manifest_bytes)["members"]["merged-kg_edges.tsv"]
    checked(len({p.name for p in args.ledger}) == len(args.ledger), "ambiguous ledger names")
    small_paths = [args.scope, args.dictionary, *args.ledger, args.supplement]
    before = {p: file_sha(p) for p in small_paths}
    checked(before[args.scope] == args.scope_sha, "selected scope pin")
    checked(before[args.dictionary] == args.dictionary_sha, "assay dictionary pin")
    checked(file_sha(args.lookup) == args.lookup_sha, "field lookup pin")
    checked(file_sha(args.supplement) == args.supplement_sha, "field supplement pin")
    with closing(sqlite3.connect(":memory:", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE ledger(cutoff TEXT,o INTEGER,role TEXT,authored INTEGER,PRIMARY KEY(cutoff,o));
            CREATE TABLE signed(o INTEGER PRIMARY KEY,h TEXT,s TEXT,c TEXT,a TEXT,sign TEXT);
            CREATE TABLE cites(o INTEGER,literal TEXT,doi TEXT,form TEXT);
        """)
        identities = load_ledgers(db, args.ledger, manifest_sha, member)
        read_release(db, args, manifest_sha, member, identities)
        db.execute("ATTACH DATABASE ? AS field", (args.lookup.resolve().as_uri()+"?mode=ro&immutable=1",))
        sql = Path(__file__).with_suffix(".sql")
        db.executescript(sql.read_text())
        read_supplement(db, args.supplement, manifest_sha, member["sha256"])
        for label, flag in db.execute("SELECT DISTINCT qualification,qualified FROM field_pair"):
            checked((flag == 1 and label in QUALIFIED) or (flag == 0 and label in NONQUALIFYING),
                    "field qualification label/flag mismatch")
        for ordinal, h, fid, fh in db.execute(
                "SELECT o,h,f.occurrence_id,f.row_sha256 FROM opposed JOIN field.originals f ON o=f.ordinal"):
            checked(h == fh and fid == occurrence(manifest_sha, member["sha256"], ordinal, h),
                    "field identity mismatch")
        checked(all(file_sha(p) == digest for p, digest in before.items()) and
                file_sha(args.lookup) == args.lookup_sha, "input changed during comparison")
        return {"pilot": args.pilot, "release": member["sha256"], "manifest": manifest_sha,
                "scope_sha256": before[args.scope], "dictionary_sha256": before[args.dictionary],
                "lookup_sha256": args.lookup_sha, "supplement_sha256": args.supplement_sha,
                "sql_sha256": file_sha(sql),
                "ledgers": {p.name: before[p] for p in args.ledger},
                **{name: [dict(r) for r in db.execute("SELECT * FROM " + name)]
                   for name in ["population", "citation", "field_role", "qualifications",
                                "review", "assay_counts"]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ["manifest", "member", "scope", "dictionary", "lookup", "supplement", "output"]:
        parser.add_argument("--"+opt, required=True, type=Path)
    parser.add_argument("--lookup-sha", required=True)
    parser.add_argument("--supplement-sha", required=True)
    parser.add_argument("--scope-sha", required=True)
    parser.add_argument("--dictionary-sha", required=True)
    parser.add_argument("--ledger", nargs="+", required=True, type=Path)
    parser.add_argument("--pilot", nargs=2, metavar=("SUBJECT", "OBJECT"))
    options = parser.parse_args()
    result = run(options)
    with options.output.open("x") as out:
        json.dump(result, out, indent=2, sort_keys=True)
        out.write("\n")
