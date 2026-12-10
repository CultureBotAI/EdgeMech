"""Compare the verified PR 388 accession lookup with the September deposit-to-taxon source cohort.

Use pinned private products and per-partition accession receipts. Count collection source flags
and current taxonomy citations separately on the same physical original, 2026-12-10.
"""

import argparse
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import ijson
from audit_bacdive_deposit_references_20261210 import ID, STRAIN, accession_slug, encoded
from bacdive_private_report_20261210 import publish
from compare_deposit_prior_accessions_20261210 import PART_SIZE, ROSTER
from lookup_release_bacdive_citations_20261209 import checked, digest
from verify_bacdive_citation_sidecars_20261208 import require

PILOT = 2918065
ONE = "6e12e4363a066be17d87b50450ad46de94d02294d3150bee1a7a6f87686cec2c"
FULL = "d586980eb4c98c318675ca5e4aff14e486b957c378b3736a65158e3afd8fcf76"
PILOT_REPORT = "39c623c6303fdab7b91779ced589998723027b25569dd251a6188510096ecf7c"


def accession_context(row, old, nodes, measured):
    result = {k: row[k] for k in ID}
    result.update(
        accession_status="no_supported_row" if measured else "outside_prior_partitions",
        prior_collection_publication=None,
        prior_record_bibliography=None,
        current_taxon_name_dois=row["strict_name_doi"],
        current_numeric_taxon_dois=row["strict_numeric_doi"],
        current_taxon_name_pmids=row["strict_name_pmid"],
    )
    if old is None:
        return result
    require(all(old[k] == row[k] for k in ID), "Physical source identity differs")
    routes = [
        r
        for r in old["accession_routes"]
        if "subject" in r["endpoint_roles"]
        and STRAIN + accession_slug(r["collection_token"]) == row["subject"]
    ]
    if not routes:
        result["accession_status"] = "no_matching_subject_route"
        return result
    require(len(routes) == 1, "Multiple matching historical accession routes")
    r = routes[0]
    resolution = nodes[r["route_ref"]]
    require(resolution["node_kind"] == "accession_route", "Wrong accession payload")
    route = resolution["value"]
    result["accession_status"] = route["resolution"]
    if route["resolution"] != "unique_exact_accession":
        return result
    (candidate_ref,) = route["candidate_record_refs"]
    candidate = nodes[candidate_ref]
    require(candidate["node_kind"] == "candidate_record", "Wrong selected candidate payload")
    rec = candidate["value"]
    require(
        route["selected_record_pointer"] == rec["record_pointer"] == f"/{rec['record_index']}",
        "Selected prior accession record is inconsistent",
    )
    same = [
        o
        for o in row["owners"]
        if (o["index"], o["bacdive_id"]) == (rec["record_index"], rec["bacdive_id"])
    ]
    if len(row["owners"]) != 1 or len(same) != 1:
        result["accession_status"] = "earlier_unique_current_owner_set_differs"
        return result
    old_fields = {f["collection_field_pointer"] for f in rec["matched_collection_fields"]}
    current_fields = {
        field for field, token in same[0]["matches"] if token == r["collection_token"]
    }
    if not current_fields or current_fields != old_fields:
        result["accession_status"] = "same_owner_different_collection_fields"
        return result
    result.update(
        accession_status="same_owner_deposit_and_field",
        prior_collection_publication=r["bibliographic_flags"]["field_linked_publication"],
        prior_record_bibliography=r["bibliographic_flags"]["record_context_bibliography"],
    )
    return result


def audit(source, roster, directory):
    parts = defaultdict(dict)
    for row in source:
        n = row["ordinal"]
        wanted = parts[(n - 1) // PART_SIZE]
        require(n > 0 and n not in wanted, "Duplicate or invalid current original")
        wanted[n] = row
    rows, used = [], []
    for part, wanted in sorted(parts.items()):
        old = {}
        nodes = {}
        if part in roster:
            report_hash, receipt_hash = roster[part]
            receipt = json.loads(
                checked(directory / f"partition-{part}-readback.json", receipt_hash)
            )
            require(
                receipt["verification"] == "passed"
                and receipt["partition"] == part
                and receipt["report_sha256"] == report_hash,
                "Earlier accession receipt differs",
            )
            report = json.loads(checked(directory / f"partition-{part}.json", report_hash))
            require(
                report["partition"] == part
                and report["first_row"] == part * PART_SIZE + 1
                and report["last_row"] >= max(wanted),
                "Earlier accession partition bounds differ",
            )
            for previous in report["bibliographic_provenance"]:
                n = previous["ordinal"]
                if n in wanted:
                    require(n not in old, "Duplicate previous original")
                    old[n] = previous
            nodes = report["payloads"]
            used.append(part)
        rows.extend(
            accession_context(row, old.get(n), nodes, part in roster) for n, row in wanted.items()
        )
    return sorted(rows, key=lambda r: r["ordinal"]), used


def summarize(rows):
    results = Counter(r["accession_status"] for r in rows)
    name = [r for r in rows if r["current_taxon_name_dois"]]
    numeric = [r for r in rows if r["current_numeric_taxon_dois"]]
    old = [r for r in rows if r["prior_collection_publication"] is True]
    return dict(
        originals=len(rows),
        prior_subject_accession_dispositions=dict(results),
        prior_collection_publication_originals=len(old),
        prior_record_bibliography_originals=sum(
            r["prior_record_bibliography"] is True for r in rows
        ),
        current_name_doi_originals=len(name),
        current_numeric_taxon_doi_originals=len(numeric),
        prior_collection_publication_and_current_name_doi=sum(
            bool(r["current_taxon_name_dois"]) for r in old
        ),
        prior_collection_publication_and_current_numeric_taxon_doi=sum(
            bool(r["current_numeric_taxon_dois"]) for r in old
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "current", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--one", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    expected = ONE if args.one else FULL
    source = checked(args.current, expected)
    inventory = checked(args.root / "accession-partition-actuals/all-roster.tsv", ROSTER)
    roster = {
        int(n): (a, b) for n, a, b in (line.split() for line in inventory.decode().splitlines())
    }
    with gzip.open(io.BytesIO(source), "rb") as stream:
        rows, used = audit(
            ijson.items(stream, "rows.item"),
            roster,
            args.root / "accession-factored-m1/partition150-guarded",
        )
    (pilot,) = (r for r in rows if r["ordinal"] == PILOT)
    require(len(rows) == (1 if args.one else 151_616), "Taxonomy cohort differs")
    if not args.one:
        first = json.loads(gzip.decompress(checked(args.verified_pilot, PILOT_REPORT)))
        require(first["rows"] == [pilot], "Earlier-lookup pilot does not match the full product")
    out = encoded(
        dict(
            current_sha256=expected,
            prior_roster_sha256=ROSTER,
            summary=summarize(rows),
            earlier_partitions=used,
            rows=rows,
            new_individual_assessments=0,
        )
    )
    publish(args.out, out)
    print(digest(out))


if __name__ == "__main__":
    main()
