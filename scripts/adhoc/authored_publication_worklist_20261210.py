"""Find outstanding source reads for the 191 reviewed September originals.

Join the #726 acquisition keys, #729 observation bindings, #748 archived MED
pairs and the 17:06 two-host byte audit. Save private DOI-specific provenance
and retrieval candidates, without fetching articles or changing review status.
2026-12-10.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INPUTS = {
    "citations": ("authored-191-paper-availability-20261210/full.json",
                  "fbf2ba17897552317d7180ed1381374936441c9b6d9ce6e3c8ea8b88ea3e2523"),
    "fields": ("authored-191-source-comparison-20261210/field-results.json",
               "370ac93655b73728f822c27c28897777a7dfc4973e656c68e39b8eb2282b3c75"),
    "med": ("med-reported-access-20261210/full-local.json.gz",
            "edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01"),
    "library": ("library-bacdive-availability-1700-20261210/bound-full.json",
                "f0671cdb5853393fd93023cd9d541917d1f2817efbe57f2f35119e2deb77bb73"),
}
PILOT = "10.1099/00207713-45-2-297"
BODY = {"pdf", "fulltext"}


def read_inputs(root):
    reports = {}
    for name, (relpath, expected) in INPUTS.items():
        raw = checked_file(root / relpath, expected)
        reports[name] = json.loads(gzip.decompress(raw) if relpath.endswith(".gz") else raw)
    require(reports["fields"]["case_index"] == reports["citations"]["case_index_sha256"],
            "Field and citation comparisons used different case indexes")
    return reports


def field_bindings(rows):
    result = defaultdict(list)
    for row in rows:
        for binding in row["bindings"]:
            for mention in binding["mentions"]:
                result[mention["acquisition_doi"]].append({
                    "ordinal": row["ordinal"], "occurrence_id": row["occurrence_id"],
                    "source_row_sha256": row["row_sha256"], "field": binding["field"],
                    "field_owner": binding["owner"], "reference_id": binding["reference_id"],
                    "family": binding["family"],
                    **{key: binding[key] for key in ("route", "stock_citation_original")
                       if key in binding},
                    "raw_item": binding["item"], "literal": mention["literal"],
                    "mention_pointer": mention["pointer"], "identity_basis": mention["basis"],
                })
    return result


def source_status(hosts, earlier_best, pairs):
    if any(record["kind"] in BODY for host in ("m1", "m5") for record in hosts[host]):
        return "body_verified_1706"
    if earlier_best in BODY:
        return "earlier_body_evidence"
    if any(pair["hasPDF"] == "Y" and pair["isOpenAccess"] == "Y" for pair in pairs):
        return "open_pdf_reported"
    if any(pair["hasPDF"] == "Y" for pair in pairs):
        return "pdf_reported"
    if any(pair["full_text_ids"] for pair in pairs):
        return "repository_id_reported"
    return "other_source_lookup"


def worklist(reports, dois):
    fields = field_bindings(reports["fields"]["rows"])
    records = reports["citations"]["keys"]
    require(fields.keys() <= records.keys(), "Field DOI outside the case citation cohort")
    pairs = defaultdict(list)
    for pair in reports["med"]["pairs"]:
        if pair["doi"] in dois:
            pairs[pair["doi"]].append(pair)
    rows = {}
    counts = defaultdict(Counter)
    for doi in sorted(dois):
        case = records[doi]
        hosts = reports["library"]["resources"].get(doi, {"m1": [], "m5": []})
        stock = {host: hosts[host] for host in ("m1", "m5")}
        status = source_status(stock, case["m1_highest"], pairs[doi])
        scope = "verified_matching_field" if fields[doi] else "record_context_only_in_this_comparison"
        counts[scope][status] += 1
        rows[doi] = {"source_status": status, "citation_scope": scope,
                     "record_citations": case["citations"], "field_bindings": fields[doi],
                     "m1_earlier_best": case["m1_highest"], "m1_earlier_records": case["m1_records"],
                     "verified_1706": stock, "archived_med_pairs": pairs[doi]}
    return {"source_sha256": {name: sha for name, (_, sha) in INPUTS.items()},
            "case_index_sha256": reports["citations"]["case_index_sha256"],
            "counts_by_citation_scope": counts, "dois": rows, "scientific_reviews_added": 0}


def encoded(report):
    return (json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--verified-pilot", type=Path, help="Use the complete cohort after matching the pilot")
    args = parser.parse_args()
    reports = read_inputs(args.root)
    pilot = worklist(reports, {PILOT})
    report = pilot
    if args.verified_pilot is not None:
        require(args.verified_pilot.read_bytes() == encoded(pilot), "Saved pilot differs")
        report = worklist(reports, reports["citations"]["keys"].keys())
        require(report["dois"][PILOT] == pilot["dois"][PILOT], "Pilot differs in the full cohort")
    data = encoded(report)
    publish(args.out, data, allow_identical=True)
    print(digest(data), len(report["dois"]))


if __name__ == "__main__":
    main()
