"""Count record-local field links for the September BacDive DOI roster (#321, 2026-12-10).

Inputs are the verified raw-derived SQLite catalogue, its audit and the frozen
typed DOI roster. Output is a private JSON table of mention counts by DOI.
"""

import argparse
import gzip
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import CATALOG, CATALOG_READBACK, RAW, checked
from prepare_bacdive_citation_20261208 import digest

ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
CLASSES = ("unique_field_link", "ambiguous_field_link", "unlinked_reference", "bibliography")


def classify(db, only_doi=None):
    # EXISTS counts a DOI mention once even if several fields cite the same item.
    # The catalogue retains all same-ID sibling items, including those without DOIs.
    where = "AND o.normalized_doi = ?" if only_doi is not None else ""
    query = f"""
        WITH classified AS (
            SELECT o.normalized_doi AS doi,
                CASE
                    WHEN o.role = 'bibliography_doi' THEN 'bibliography'
                    WHEN NOT EXISTS (
                        SELECT 1 FROM field_reference_links AS f
                        WHERE f.record_index = o.record_index AND f.reference_id = o.reference_id
                    ) THEN 'unlinked_reference'
                    WHEN EXISTS (
                        SELECT 1 FROM reference_entries AS e
                        WHERE e.record_index = o.record_index AND e.reference_id = o.reference_id
                          AND e.pointer != o.reference_pointer
                    ) THEN 'ambiguous_field_link'
                    ELSE 'unique_field_link'
                END AS link_class
            FROM doi_occurrences AS o
            WHERE o.role IN ('reference_doi', 'bibliography_doi') {where}
        )
        SELECT doi, link_class, COUNT(*) FROM classified
        GROUP BY doi, link_class ORDER BY doi, link_class
    """
    keys = {}
    for doi, link_class, count in db.execute(query, () if only_doi is None else (only_doi,)):
        keys.setdefault(doi, {})[link_class] = count
    return keys


def summarize(keys):
    mentions = Counter(dict.fromkeys(CLASSES, 0))
    keys_with_class = mentions.copy()
    strongest = mentions.copy()
    for counts in keys.values():
        mentions.update(counts)
        keys_with_class.update(counts.keys())
        strongest[next(link_class for link_class in CLASSES if link_class in counts)] += 1
    return {
        "typed_doi_keys": len(keys),
        "typed_mentions": mentions.total(),
        "mentions_by_class": dict(mentions),
        "keys_with_each_class": dict(keys_with_class),
        "keys_by_strongest_link_class": dict(strongest),
    }


def run(args):
    proof = json.loads(checked(args.catalog_readback, CATALOG_READBACK))
    if (proof["verification"], proof["phase"], proof["catalog_sha256"], proof["raw_sha256"]) != (
        "passed", "full", CATALOG, RAW
    ):
        raise ValueError("Catalogue verification does not match this frozen raw source")
    roster = set(gzip.decompress(checked(args.roster, ROSTER)).decode().splitlines())
    if args.doi is not None and args.doi not in roster:
        raise ValueError("Selected normalized DOI is absent from the typed roster")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        db.execute("PRAGMA query_only = ON")
        keys = classify(db, args.doi)
    if keys.keys() != (roster if args.doi is None else {args.doi}):
        raise ValueError("Attribution key set differs from the selected roster")
    summary = summarize(keys)
    if args.doi is None:
        bibliography = summary["mentions_by_class"]["bibliography"]
        if (bibliography, summary["typed_mentions"] - bibliography) != (
            proof["roles"]["bibliography_doi"], proof["roles"]["reference_doi"]
        ):
            raise ValueError("Typed DOI occurrence counts differ from the raw-source readback")
    report = {
        "raw_sha256": RAW, "catalog_sha256": CATALOG, "catalog_readback_sha256": CATALOG_READBACK,
        "typed_roster_sha256": ROSTER, "selected_doi": args.doi, "summary": summary,
        "doi_mention_counts": keys,
    }
    data = (json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()
    args.out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    publish(args.out, data, allow_identical=True)
    print(digest(data), json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "catalog-readback", "roster", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--doi", help="One exact normalized roster key for a same-path pilot")
    run(parser.parse_args())
