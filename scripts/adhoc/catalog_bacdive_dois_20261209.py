"""Catalogue bibliographic DOI locators in the pinned BacDive JSON (EdgeMech, 2026-12-09).

Read the same frozen download for the one-strain canary and full run. Publish a
private SQLite file containing bibliographic identifiers, JSON Pointers and
reference-owner links. No scientific observations or publication text are copied.
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import string
import tempfile
from contextlib import closing
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

CANARY_ID = 9045
# Keep legacy DOI suffixes such as SICI identifiers, including angle brackets.
DOI = re.compile(r"(?<![0-9])10\.[0-9]{4,9}/[^\s\x00-\x1f\x7f\"|]+", re.IGNORECASE)
ASCII_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
TABLES = ("records", "doi_occurrences", "reference_entries", "field_reference_links")
SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE records(record_index INTEGER PRIMARY KEY, bacdive_id INTEGER NOT NULL);
CREATE TABLE doi_occurrences(
    record_index INTEGER NOT NULL REFERENCES records, pointer TEXT NOT NULL,
    role TEXT NOT NULL, raw_token TEXT NOT NULL, start_char INTEGER NOT NULL,
    end_char INTEGER NOT NULL, normalized_doi TEXT NOT NULL,
    reference_pointer TEXT, reference_id TEXT);
CREATE TABLE reference_entries(
    record_index INTEGER NOT NULL REFERENCES records, pointer TEXT NOT NULL,
    reference_id TEXT, raw_reference_id TEXT, has_doi INTEGER NOT NULL);
CREATE TABLE field_reference_links(
    record_index INTEGER NOT NULL REFERENCES records, owner_pointer TEXT NOT NULL,
    ref_pointer TEXT NOT NULL, reference_id TEXT NOT NULL, raw_reference_id TEXT NOT NULL);
"""


def pointer(index, path):
    escaped = (str(part).replace("~", "~0").replace("/", "~1") for part in (index, *path))
    return "/" + "/".join(escaped)


def walk(value, path=()):
    if isinstance(value, dict):
        if "@ref" in value:
            yield path, value
        for key, child in value.items():
            yield from walk(child, (*path, key))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from walk(child, (*path, i))
    elif isinstance(value, str) and "10." in value:
        yield path, value


def ref_key(raw):
    if type(raw) in (str, int):
        text = str(raw).strip()
        if text.isascii() and text.isdigit():
            return str(int(text))
    return None


def references(record):
    raw = record.get("Reference")
    if isinstance(raw, dict):
        return {("Reference",): raw}
    if isinstance(raw, list):
        return {("Reference", i): ref for i, ref in enumerate(raw) if isinstance(ref, dict)}
    return {}


def containing_reference(path, entries):
    if path[:2] in entries:
        return path[:2]
    if path[:1] in entries:
        return path[:1]
    return None


def role_for(path, entry):
    if path == ("General", "doi"):
        return "record_doi"
    if entry and path == (*entry, "doi/url"):
        return "reference_doi"
    if path[-1:] in (("DOI",), ("doi",)):
        return "bibliography_doi"
    return "text_candidate"


def doi_literals(text):
    for match in DOI.finditer(text):
        token = match.group()
        # Punctuation and escape sequences can be part of the registered DOI.
        # Preserve them even for text leads where the token boundary is uncertain.
        yield token, match.start(), match.end(), token.translate(ASCII_LOWER)


def insert_record(db, index, record):
    strain = record["General"]["BacDive-ID"]
    if type(strain) is not int or strain <= 0:
        raise ValueError(f"Invalid BacDive strain ID at /{index}")
    db.execute("INSERT INTO records VALUES (?,?)", (index, strain))
    entries = references(record)
    doi_entries = set()
    observations = []
    anchors = []
    for path, value in walk(record):
        if isinstance(value, dict):
            raw = value["@ref"]
            if isinstance(raw, list):
                anchors.extend((path, (*path, "@ref", i), token) for i, token in enumerate(raw))
            else:
                anchors.append((path, (*path, "@ref"), raw))
            continue
        entry = containing_reference(path, entries)
        role = role_for(path, entry)
        for literal, start, end, key in doi_literals(value):
            ref_pointer = ref_id = None
            if entry is not None:
                doi_entries.add(entry)
                ref_pointer = pointer(index, entry)
                ref_id = ref_key(entries[entry].get("@id"))
            observations.append((index, pointer(index, path), role, literal, start, end, key,
                                 ref_pointer, ref_id))
    db.executemany("INSERT INTO doi_occurrences VALUES (?,?,?,?,?,?,?,?,?)", observations)

    # Include every reference entry for a DOI-bearing ID so duplicate IDs that
    # identify different references stay visible to consumers of the link table.
    doi_ids = {ref_key(entries[path].get("@id")) for path in doi_entries} - {None}
    entry_rows = []
    for path, entry in entries.items():
        raw_id = entry.get("@id")
        key = ref_key(raw_id)
        if path in doi_entries or key in doi_ids:
            entry_rows.append((index, pointer(index, path), key, json.dumps(raw_id), int(path in doi_entries)))
    db.executemany("INSERT INTO reference_entries VALUES (?,?,?,?,?)", entry_rows)
    db.executemany("INSERT INTO field_reference_links VALUES (?,?,?,?,?)", (
        (index, pointer(index, owner), pointer(index, locator), key, json.dumps(token))
        for owner, locator, token in anchors if (key := ref_key(token)) in doi_ids
    ))


def populate(db, stream, phase, raw_sha):
    db.executescript(SCHEMA)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("BEGIN")
    source_count = 0
    for index, record in stream:
        source_count += 1
        if phase == "full" or record["General"]["BacDive-ID"] == CANARY_ID:
            insert_record(db, index, record)
    counts = {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in TABLES}
    if not counts["records"] or (phase == "canary" and counts["records"] != 1):
        raise ValueError("Empty input or nonunique BacDive 9045 canary")
    if not counts["doi_occurrences"]:
        raise ValueError("Catalogue has no DOI occurrences")
    meta = {"schema_version": "1", "phase": phase, "raw_sha256": raw_sha,
            "input_record_count": source_count,
            "record_count": counts["records"], "doi_occurrence_count": counts["doi_occurrences"],
            "reference_entry_count": counts["reference_entries"],
            "field_reference_link_count": counts["field_reference_links"], "scientific_review_credit": 0}
    db.executemany("INSERT INTO metadata VALUES (?,?)", [(key, str(val)) for key, val in meta.items()])
    db.executescript("""
        CREATE INDEX records_by_strain ON records(bacdive_id);
        CREATE INDEX occurrences_by_record ON doi_occurrences(record_index);
        CREATE INDEX occurrences_by_doi ON doi_occurrences(normalized_doi);
        CREATE INDEX references_by_record ON reference_entries(record_index, reference_id);
        CREATE INDEX links_by_record ON field_reference_links(record_index, reference_id);
    """)
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Catalogue failed SQLite integrity check")
    return meta


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def publish(raw, output, phase):
    output.parent.mkdir(parents=True, exist_ok=True)
    # mkstemp supplies mode 0600 and keeps publication on the target filesystem.
    fd, name = tempfile.mkstemp(prefix=".bacdive-dois-", suffix=".sqlite", dir=output.parent)
    os.close(fd)
    candidate = Path(name)
    try:
        with closing(sqlite3.connect(candidate)) as db:
            # The candidate has no readers. A crash cannot expose it through the output path.
            db.execute("PRAGMA journal_mode=MEMORY")
            meta = populate(db, iter_records(raw), phase, RAW_SHA)
        with candidate.open("rb") as stream:
            os.fsync(stream.fileno())
        try:
            os.link(candidate, output)
        except FileExistsError:
            if (output.is_symlink() or not output.is_file()
                    or output.stat().st_mode & 0o077 or file_digest(output) != file_digest(candidate)):
                raise ValueError(f"Existing catalogue differs: {output}") from None
        return meta
    finally:
        candidate.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    print(json.dumps(publish(args.raw, args.output, args.phase), sort_keys=True))


if __name__ == "__main__":
    main()
