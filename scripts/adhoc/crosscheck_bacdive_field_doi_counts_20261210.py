"""Independently count catalogued field links for typed DOI mentions, 2026-12-10.

Input is the frozen BacDive SQLite catalog. Output is a private per-DOI count
table for one known pilot or the complete roster; no strain data are exported.
"""

import argparse
import hashlib
import json
from pathlib import Path

from bacdive_private_report_20261210 import publish
from bind_bacdive_doi_leads_20261209 import verified_catalog

PILOT = "10.1099/ijsem.0.003782"
ROSTER_SHA = "7d897fe8105aec48345c8914241f2feb990e5a34e8af5d0ab6c30a40989ee082"
COLUMNS = ("bibliography", "unlinked_reference", "ambiguous_reference", "unique_linked_reference")

# Keep one row per DOI token through classification. An EXISTS probe is a
# yes/no test regardless of how many fields use the same reference identifier.
QUERY = """
WITH mentions AS MATERIALIZED (
    SELECT normalized_doi, role, record_index, reference_id, reference_pointer
    FROM doi_occurrences
    WHERE role IN ('reference_doi', 'bibliography_doi')
      AND (:pilot IS NULL OR normalized_doi = :pilot)
), classified AS MATERIALIZED (
    SELECT normalized_doi,
           CASE
             WHEN role = 'bibliography_doi' THEN 'bibliography'
             WHEN NOT EXISTS (
                 SELECT 1 FROM reference_entries item
                 WHERE item.record_index = m.record_index
                   AND item.reference_id IS m.reference_id
                   AND item.pointer = m.reference_pointer
             ) THEN 'invalid_item'
             WHEN NOT EXISTS (
                 SELECT 1 FROM field_reference_links link
                 WHERE link.record_index = m.record_index
                   AND link.reference_id = m.reference_id
             ) THEN 'unlinked_reference'
             WHEN EXISTS (
                 SELECT 1 FROM reference_entries alternate
                 WHERE alternate.record_index = m.record_index
                   AND alternate.reference_id = m.reference_id
                   AND alternate.pointer <> m.reference_pointer
             ) THEN 'ambiguous_reference'
             ELSE 'unique_linked_reference'
           END AS category
    FROM mentions m
)
SELECT normalized_doi, category, COUNT(*)
FROM classified
GROUP BY normalized_doi, category
ORDER BY normalized_doi COLLATE BINARY, category
"""


def grouped_counts(db, pilot):
    by_doi = {}
    for doi, category, count in db.execute(QUERY, {"pilot": pilot}):
        if category not in COLUMNS:
            raise ValueError("Reference mention lacks its exact catalogued item")
        counts = by_doi.setdefault(doi, dict.fromkeys(COLUMNS, 0))
        counts[category] = count
    return by_doi


def run(catalog, phase, output):
    with verified_catalog(catalog, "full") as (db, catalog_sha, _):
        rows = grouped_counts(db, PILOT if phase == "pilot" else None)
    roster = b"".join(doi.encode("utf-8") + b"\n" for doi in rows)
    roster_sha = hashlib.sha256(roster).hexdigest()
    if phase == "pilot":
        if list(rows) != [PILOT]:
            raise ValueError("Expected the enrolled pilot DOI")
    elif roster_sha != ROSTER_SHA:
        raise ValueError("DOI population differs from the verified complete roster")
    totals = {name: sum(row[name] for row in rows.values()) for name in COLUMNS}
    summary = {
        "catalog_sha256": catalog_sha,
        "phase": phase,
        "roster_sha256": roster_sha,
        "doi_keys": len(rows),
        "mentions_by_class": totals,
        "keys_with_class": {name: sum(row[name] > 0 for row in rows.values()) for name in COLUMNS},
        "typed_mentions": sum(totals.values()),
        "scientific_review_credit": 0,
    }
    content = json.dumps({"summary": summary, "rows": rows}, separators=(",", ":")).encode() + b"\n"
    publish(output, content, allow_identical=True)
    print(json.dumps({**summary, "output_sha256": hashlib.sha256(content).hexdigest()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("pilot", "full"), required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    run(options.catalog, options.phase, options.output)
