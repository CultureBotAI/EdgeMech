"""Count exact Zotero DOI-field matches to the frozen BacDive DOI roster, 2026-12-10.

Inputs are the complete compressed roster and a quiescent local Zotero SQLite database.
The private metadata report contains matched roster DOIs and counts only. No attachment is opened.
"""

import argparse
import gzip
import hashlib
import json
import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from bacdive_private_report_20261210 import publish

ROSTER_GZIP = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
ROSTER_TEXT = "7d897fe8105aec48345c8914241f2feb990e5a34e8af5d0ab6c30a40989ee082"
PILOT = "10.1099/ijsem.0.000893"

# Normalise only a complete DOI field. Empty, embedded, unrelated and non-DOI
# fields never enter the result. Attachments are counted from matching parents.
LOOKUP = """
WITH doi_fields AS (
    SELECT d.itemID, lower(trim(v.value, char(9,10,13,32))) AS literal
    FROM main.itemData d
    JOIN main.fields f ON f.fieldID = d.fieldID AND f.fieldName = 'DOI'
    JOIN main.itemDataValues v ON v.valueID = d.valueID
    JOIN main.items i ON i.itemID = d.itemID
    WHERE typeof(v.value) = 'text'
      AND NOT EXISTS (SELECT 1 FROM main.deletedItems x WHERE x.itemID = i.itemID)
), normalized AS (
    SELECT itemID, CASE
        WHEN literal LIKE 'https://doi.org/%' THEN substr(literal, length('https://doi.org/') + 1)
        WHEN literal LIKE 'http://doi.org/%' THEN substr(literal, length('http://doi.org/') + 1)
        WHEN literal LIKE 'https://dx.doi.org/%' THEN substr(literal, length('https://dx.doi.org/') + 1)
        WHEN literal LIKE 'http://dx.doi.org/%' THEN substr(literal, length('http://dx.doi.org/') + 1)
        WHEN literal LIKE 'doi:%' THEN ltrim(substr(literal, 5), char(9,10,13,32))
        ELSE literal END AS doi
    FROM doi_fields
), matched AS MATERIALIZED (
    SELECT DISTINCT requested.doi, n.itemID
    FROM normalized n JOIN temp.requested ON requested.doi = n.doi
), stored_pdf_metadata AS (
    SELECT a.itemID, a.parentItemID
    FROM matched parent JOIN main.itemAttachments a ON a.parentItemID = parent.itemID
    WHERE a.linkMode IN (0, 1) AND a.path LIKE 'storage:%'
      AND (lower(a.contentType) = 'application/pdf' OR lower(a.path) LIKE '%.pdf')
      AND NOT EXISTS (SELECT 1 FROM main.deletedItems x WHERE x.itemID = a.itemID)
)
SELECT m.doi, count(DISTINCT m.itemID), count(DISTINCT a.itemID)
FROM matched m LEFT JOIN stored_pdf_metadata a ON a.parentItemID = m.itemID
GROUP BY m.doi ORDER BY m.doi
"""


def roster_keys(path):
    compressed = path.read_bytes()
    if hashlib.sha256(compressed).hexdigest() != ROSTER_GZIP:
        raise ValueError("Unexpected roster gzip")
    plain = gzip.decompress(compressed)
    if hashlib.sha256(plain).hexdigest() != ROSTER_TEXT:
        raise ValueError("Unexpected DOI roster")
    return plain.decode("utf-8").splitlines()


def check_snapshot(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular Zotero database")
    # Immutable mode avoids creating a SQLite sidecar in the Zotero directory.
    # An active WAL or rollback journal could contain changes absent from main.
    if any(path.with_name(path.name + ext).exists() for ext in ("-journal", "-wal")):
        raise ValueError("A quiescent Zotero database without a journal or WAL is required")
    return info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns, info.st_mtime_ns


def lookup(path, keys):
    stamp = check_snapshot(path)
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("CREATE TEMP TABLE requested(doi TEXT PRIMARY KEY) WITHOUT ROWID")
        db.executemany("INSERT INTO temp.requested VALUES (?)", ((doi,) for doi in keys))
        db.execute("PRAGMA query_only=ON")
        matches = {
            doi: {"active_items": items, "stored_pdf_attachment_candidates": attachments}
            for doi, items, attachments in db.execute(LOOKUP)
        }
    if stamp != check_snapshot(path):
        raise ValueError("Zotero database changed during the measurement")
    return matches, datetime.fromtimestamp(stamp[-1] / 1e9, UTC).isoformat()


def run(roster, database, phase, output):
    keys = roster_keys(roster)
    if phase == "pilot":
        if PILOT not in keys:
            raise ValueError("Expected pilot not found in the frozen roster")
        keys = [PILOT]
    rows, modified = lookup(database, keys)
    report = {
        "phase": phase,
        "roster_gzip_sha256": ROSTER_GZIP,
        "roster_text_sha256": ROSTER_TEXT,
        "database_modified_utc": modified,
        "roster_dois_tested": len(keys),
        "roster_dois_matching_active_zotero_items": len(rows),
        "matching_active_items": sum(row["active_items"] for row in rows.values()),
        "stored_pdf_attachment_candidates": sum(
            row["stored_pdf_attachment_candidates"] for row in rows.values()
        ),
        "physical_pdfs_opened": 0,
        "matches": rows,
    }
    data = (json.dumps(report, sort_keys=True) + "\n").encode()
    publish(output, data, allow_identical=True)
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("pilot", "full"), required=True)
    for option in ("roster", "database", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    run(args.roster, args.database, args.phase, args.output)
