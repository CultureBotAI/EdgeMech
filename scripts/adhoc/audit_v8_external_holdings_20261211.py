"""Measure external work identifiers from a frozen portable DOI roster (#321, 2026-12-12).

Read the frozen TSV.gz and an offline literature status/catalog snapshot. Save
positive.json, then first.json before running the full report. JSON on stdout.
"""
import argparse
import csv
import gzip
import io
import json
import re
from collections import defaultdict
from pathlib import Path

from audit_external_doi_holdings_v4_20261211 import (
    CONTROL_DOI,
    CONTROL_OBJECT,
    CONTROL_PMID,
    CONTROL_RECORD,
    json_matches,
    record_matches,
    require,
    sha,
    utc_marker,
)
from audit_jalc_datacite_host_holdings_20261211 import measure

WORK_TABLE = "6dee0d8e48c9834df81c764481c7295b648e03556b0ccda51e0e38071ea74693"
V10_TABLE = "e48896764b568d279ef463f1a1327894d3f54e175c5b0d6d3de189a6ff4bde64"
TABLE_PINS = {
    "v8": WORK_TABLE,
    "v10": V10_TABLE,
    "v11": "4def0234055c54ffef795c494872ca7cfe9f5438f2639229e53c88017e745eec",
}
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
ISSUE_ROUTE = "publisher_issue_archived_citation_pubmed"
CORRECTION_ROUTE = "publisher_doi_correction"
FIRST_ROUTE = {"v10": ISSUE_ROUTE, "v11": CORRECTION_ROUTE}
V10_PMIDS = {**PMID_COLUMNS, "annales_publisher_pubmed_crossref": "annales_pmid",
             ISSUE_ROUTE: "journal_issue_pmid"}
SPELLING_COLUMNS = ("med_doi_as_reported", "pubmed_esummary_doi_as_reported", "printed_doi_as_reported")


def external_work(row, version="v8"):
    routes = row[f"{version}_source_routes"].split("+")
    if routes == ["literal"]:
        return None
    external = [route for route in routes if route != "literal"]
    columns = PMID_COLUMNS if version == "v8" else V10_PMIDS
    if version == "v11":
        columns = {**columns, CORRECTION_ROUTE: "v11_external_pmid"}
    require(len(external) == 1 and external[0] in columns, "Unexpected external route")
    pmid = row[columns[external[0]]]
    require(pmid.isascii() and pmid.isdecimal(), "Missing single external PMID")
    if version == "v11":
        require(pmid == row["v11_external_pmid"], "Effective PMID differs from the source route")
    work = {"doi": row["doi"], "pmid": pmid, "route": external[0], "literal_overlap": "literal" in routes}
    if version != "v8":
        work["source_spellings"] = {col: row[col] for col in SPELLING_COLUMNS if row[col]}
        work["external_doi_evidence"] = row["external_doi_evidence"]
        work["numbered_title_evidence"] = row["numbered_title_evidence"]
    return work


def selection(table, version="v8"):
    raw = table.read_bytes()
    require(sha(raw) == TABLE_PINS[version], "Portable work table seal differs")
    rows = []
    with io.StringIO(gzip.decompress(raw).decode("utf-8"), newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            work = external_work(row, version)
            if work is not None:
                rows.append(work)
    expected = 465 if version == "v8" else 469
    require(len(rows) == len({row["doi"] for row in rows}) == expected, "Different external DOI cohort")
    if version != "v8":
        require(len({row["pmid"] for row in rows}) == expected, "Different external PMID cohort")
    require(sum(row["literal_overlap"] for row in rows) == (6 if version == "v11" else 7), "Different literal overlap")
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


def measure_work(row, library, catalog, index):
    result = measure(row, library, catalog, index)
    if "source_spellings" in row:
        alternatives = {}
        for value in sorted(set(row["source_spellings"].values())):
            if value.casefold() == row["doi"].casefold():
                continue
            selector = ("doi:" + value.casefold()) if re.fullmatch(r"10\.[0-9]{4,9}/\S+", value) else None
            alternatives[value] = {
                "selector": selector,
                "records": record_matches(library, catalog, index, {selector}) if selector else [],
            }
        result["alternate_spelling_lookups"] = alternatives
    return result


def report(phase, table, directory, version="v8"):
    status_raw = (directory / "status.json").read_bytes()
    catalog_raw = (directory / "catalog.json").read_bytes()
    status, catalog = json.loads(status_raw), json.loads(catalog_raw)
    started, finished = [utc_marker(directory / name) for name in ("started.utc", "finished.utc")]
    require(started <= finished and status["status"] == "ok" and status["network_used"] is False
            and type(status["catalog_records"]) is int and status["catalog_records"] == len(catalog),
            "Incomplete offline catalog snapshot")
    index = authenticated_index(catalog)
    if version == "v10":
        require(status["node"] == "m1", "Expected offline M1 catalogue")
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
    table_pin = TABLE_PINS[version]
    context.update(positive_sha256=saved_report(directory / "positive.json", positive), table_sha256=table_pin)
    rows = selection(table, version)
    if version in FIRST_ROUTE:
        controls = [r for r in rows if r["route"] == FIRST_ROUTE[version]]
        require(len(controls) == 1, "Expected one first work for this roster")
        first_work = controls[0]
    else:
        first_work = rows[0]
    first = {**context, "result": measure_work(first_work, library, catalog, index)}
    if phase == "first":
        return first
    first_pin = saved_report(directory / "first.json", first)
    results = [first["result"] if row is first_work else measure_work(row, library, catalog, index) for row in rows]
    return {**context, "first_sha256": first_pin, "external_works": len(rows),
            "literal_overlap": sum(row["literal_overlap"] for row in rows),
            "counts": {flag: sum(row[flag] for row in results) for flag in FLAGS}, "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("positive", "first", "full"))
    parser.add_argument("table", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--version", choices=tuple(TABLE_PINS), default="v8")
    args = parser.parse_args()
    print(json.dumps(report(args.phase, args.table, args.snapshot, args.version), indent=2, sort_keys=True))
