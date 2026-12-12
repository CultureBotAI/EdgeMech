"""Measure the exact external work identifiers in portable v8 (#321, 2026-12-11).

Read the frozen TSV.gz and an offline literature status/catalog snapshot. Save
positive.json, then first.json before running the full report. JSON on stdout.
"""
import argparse
import csv
import gzip
import io
import json
from collections import defaultdict
from pathlib import Path

from audit_external_doi_holdings_v4_20261211 import (
    CONTROL_DOI,
    CONTROL_OBJECT,
    CONTROL_PMID,
    CONTROL_RECORD,
    json_matches,
    require,
    sha,
    utc_marker,
)
from audit_jalc_datacite_host_holdings_20261211 import measure

WORK_TABLE = "6dee0d8e48c9834df81c764481c7295b648e03556b0ccda51e0e38071ea74693"
PMID_COLUMNS = {
    "pmid_only_item": "external_pmid",
    "numbered_title": "numbered_title_attributed_pmid",
    "registry_corroborated_openalex_pmid": "confirmed_openalex_pubmed_pmids",
    "medra_pubmed_registration": "confirmed_medra_pmids",
    "jalc_pubmed_version_of_record": "confirmed_jalc_pmids",
    "cnki_publisher_pubmed": "confirmed_cnki_pmids",
    "crossref_pubmed_serial_identity": "serial_corroborated_pmid",
}
FLAGS = ("doi_match", "pmid_match", "same_record_both", "verified_publication", "verified_body")


def external_work(row):
    routes = row["v8_source_routes"].split("+")
    if routes == ["literal"]:
        return None
    external = [route for route in routes if route != "literal"]
    require(len(external) == 1 and external[0] in PMID_COLUMNS, "Unexpected external route")
    pmid = row[PMID_COLUMNS[external[0]]]
    require(pmid.isascii() and pmid.isdecimal(), "Missing single external PMID")
    return {"doi": row["doi"], "pmid": pmid, "route": external[0], "literal_overlap": "literal" in routes}


def selection(table):
    raw = table.read_bytes()
    require(sha(raw) == WORK_TABLE, "Portable work table seal differs")
    rows = []
    with io.StringIO(gzip.decompress(raw).decode("utf-8"), newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            work = external_work(row)
            if work is not None:
                rows.append(work)
    require(len(rows) == len({row["doi"] for row in rows}) == 465, "Different external DOI cohort")
    require(sum(row["literal_overlap"] for row in rows) == 7, "Different literal overlap")
    return rows


def saved_report(path, expected):
    raw = path.read_bytes()
    require(json_matches(raw, expected), f"Saved {path.name} differs")
    return sha(raw)


def authenticated_index(catalog):
    index = defaultdict(set)
    for pin, entry in catalog.items():
        canonical = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        require(sha((canonical + "\n").encode("utf-8")) == pin, "Catalog entry and canonical key differ")
        for identifier in entry["identifiers"]:
            index[identifier.casefold()].add(pin)
    return index


def report(phase, table, directory):
    status_raw = (directory / "status.json").read_bytes()
    catalog_raw = (directory / "catalog.json").read_bytes()
    status, catalog = json.loads(status_raw), json.loads(catalog_raw)
    started, finished = [utc_marker(directory / name) for name in ("started.utc", "finished.utc")]
    require(started <= finished and status["status"] == "ok" and status["network_used"] is False
            and type(status["catalog_records"]) is int and status["catalog_records"] == len(catalog),
            "Incomplete offline catalog snapshot")
    index = authenticated_index(catalog)
    library = Path(status["root"])
    control = measure({"doi": CONTROL_DOI, "pmid": CONTROL_PMID}, library, catalog, index)
    require(any(record["record_sha256"] == CONTROL_RECORD and record["object_sha256"] == CONTROL_OBJECT
                and record["matched"] == ["doi:" + CONTROL_DOI, "pmid:" + CONTROL_PMID]
                and record["size_bytes"] == 141076 and record["kind"] == "fulltext"
                and record["state"] == "verified_local_bytes" for record in control["records"]),
            "Expected local Barberán XML under both identifiers")
    context = {"node": status["node"], "catalog_started_utc": started, "catalog_finished_utc": finished,
               "catalog_sha256": sha(catalog_raw), "status_sha256": sha(status_raw), "catalog_records": len(catalog)}
    positive = {**context, "result": control}
    if phase == "positive":
        return positive
    context.update(positive_sha256=saved_report(directory / "positive.json", positive), table_sha256=WORK_TABLE)
    rows = selection(table)
    first = {**context, "result": measure(rows[0], library, catalog, index)}
    if phase == "first":
        return first
    first_pin = saved_report(directory / "first.json", first)
    results = [first["result"], *(measure(row, library, catalog, index) for row in rows[1:])]
    return {**context, "first_sha256": first_pin, "external_works": len(rows),
            "literal_overlap": sum(row["literal_overlap"] for row in rows),
            "counts": {flag: sum(row[flag] for row in results) for flag in FLAGS}, "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("positive", "first", "full"))
    parser.add_argument("table", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.phase, args.table, args.snapshot), indent=2, sort_keys=True))
