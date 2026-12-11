"""Select portable v4's external bibliographic identifiers and verify local holdings.

EdgeMech #321, 2026-12-11. Read the pinned DOI table or its exact portable
selection, stock status/list files and selected canonical records and payloads.
Write a selectors TSV, a verified control or a complete holdings report to stdout.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from find_cached_bacdive_publications_20261209 import PUBLICATION_KINDS, SHA256, object_state

V4 = "b0bdcefc8efd25a7a264204905bc07f091e402882d2c4efce67389445921fe77"
SELECTORS = "2f607d39349318600150572531f7449c59f53e51cfe6182eb44db6cb87490e58"
CONTROL_DOI = "10.1128/msphere.00237-17"
CONTROL_PMID = "28776041"
CONTROL_RECORD = "2edabccfcac07dd0e726822d05ab61bb50963421dd85c0800717620663aa9e3c"
CONTROL_OBJECT = "4c1b88c218fe1ea3853ea9eb66cac2f8593b26fa65c78a649ce0b54112dd1489"
MED_ARCHIVE = "source:europepmc:bacdive-pmid-only-1478-med-lite-20261211"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def json_matches(raw, expected):
    return json.dumps(json.loads(raw), sort_keys=True) == json.dumps(expected, sort_keys=True)


def selectors(path):
    raw = path.read_bytes()
    require(sha(raw) == V4, "Different v4 table")
    rows = csv.DictReader(io.StringIO(gzip.decompress(raw).decode()), delimiter="\t")
    out = io.StringIO()
    tsv = csv.writer(out, delimiter="\t", lineterminator="\n")
    tsv.writerow(["doi", "pmid", "route", "literal_overlap", "evidence"])
    seen_dois, seen_pmids = set(), set()
    overlap = 0
    for row in rows:
        route = row["v4_source_routes"].split("+")
        if route == ["literal"]:
            continue
        literal = "literal" in route
        if row["external_pmid"]:
            pmid, evidence = row["external_pmid"], row["external_doi_evidence"]
        elif row["numbered_title_attributed_pmid"]:
            pmid = row["numbered_title_attributed_pmid"]
            evidence = row["numbered_title_evidence"]
        else:
            pmid, evidence = row["confirmed_openalex_pubmed_pmids"], "registry_corroborated_openalex_pmid"
        doi = row["doi"]
        require(doi not in seen_dois and pmid.isascii() and pmid.isdecimal() and pmid not in seen_pmids,
                "Repeated or malformed identifier")
        seen_dois.add(doi)
        seen_pmids.add(pmid)
        overlap += literal
        tsv.writerow([doi, pmid, row["v4_source_routes"], int(literal), evidence])
    require(len(seen_dois) == 432 and overlap == 7, "Different external selection")
    return out.getvalue().encode()


def utc_marker(path):
    raw = path.read_text().strip()
    parsed = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ")
    require(parsed.strftime("%Y-%m-%dT%H:%M:%SZ") == raw, "Unexpected UTC marker")
    return raw


def record_matches(root, catalog, index, names):
    results = []
    pins = set().union(*(index.get(name, ()) for name in names))
    for pin in sorted(pins):
        entry = catalog[pin]
        matched = sorted(name for name in names if pin in index.get(name, ()))
        require(SHA256.fullmatch(pin), "Malformed canonical record pin")
        raw = (root / "records" / (pin + ".json")).read_bytes()
        require(sha(raw) == pin and json_matches(raw, entry), "Canonical record and catalog differ")
        results.append({"matched": matched, "record_sha256": pin, "object_sha256": entry["object_sha256"],
                        "size_bytes": entry["size_bytes"], "kind": entry["kind"],
                        "publication_kind": entry["kind"] in PUBLICATION_KINDS, "state": object_state(root, entry)})
    return results


def measurement(phase, selection, snapshot):
    raw = selection.read_bytes()
    require(sha(raw) == SELECTORS, "Different portable selectors")
    rows = list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))
    status_raw = (snapshot / "status.json").read_bytes()
    catalog_raw = (snapshot / "catalog.json").read_bytes()
    status, catalog = json.loads(status_raw), json.loads(catalog_raw)
    root = Path(status["root"])
    require(status["status"] == "ok" and status["network_used"] is False and
            type(status["catalog_records"]) is int and status["catalog_records"] == len(catalog),
            "Different or incomplete offline snapshot")
    started, finished = (utc_marker(snapshot / name) for name in ("started.utc", "finished.utc"))
    require(started <= finished, "Out-of-order snapshot markers")
    index = defaultdict(set)
    for pin, entry in catalog.items():
        for identifier in entry["identifiers"]:
            index[identifier.casefold()].add(pin)
    control = record_matches(root, catalog, index, {"doi:" + CONTROL_DOI, "pmid:" + CONTROL_PMID})
    require(any(r["matched"] == ["doi:" + CONTROL_DOI, "pmid:" + CONTROL_PMID]
                and r["record_sha256"] == CONTROL_RECORD and r["object_sha256"] == CONTROL_OBJECT
                and r["kind"] == "fulltext" and r["size_bytes"] == 141076 and r["state"] == "verified_local_bytes"
                for r in control), "Known positive publication unavailable")
    base = {"node": status["node"], "catalog_sha256": sha(catalog_raw), "status_sha256": sha(status_raw),
            "catalog_records": len(catalog), "catalog_started_utc": started, "catalog_finished_utc": finished,
            "selectors_sha256": SELECTORS, "v4_sha256": V4, "positive_control": control}
    if phase == "pilot":
        return base
    require(json_matches((snapshot / "pilot.json").read_bytes(), base), "Stored positive control differs")
    hits, totals = [], Counter()
    for row in rows:
        doi, pmid = "doi:" + row["doi"], "pmid:" + row["pmid"]
        records = record_matches(root, catalog, index, {doi, pmid})
        if records:
            hits.append({**row, "records": records})
            totals["doi"] += any(doi in r["matched"] for r in records)
            totals["pmid"] += any(pmid in r["matched"] for r in records)
            totals["same_record_both_identifiers"] += any({doi, pmid} == set(r["matched"]) for r in records)
            held = [r for r in records if r["state"] == "verified_local_bytes" and r["publication_kind"]]
            totals["publication"] += bool(held)
            totals["body"] += any(r["kind"] in {"pdf", "fulltext"} for r in held)
    zeroed = {key: totals[key] for key in ("doi", "pmid", "same_record_both_identifiers", "publication", "body")}
    return {**base, "pairs": len(rows), "literal_overlap": 7, "external_only": len(rows) - 7,
            "keys_with_catalog_matches": len(hits), "keys_without_catalog_matches": len(rows) - len(hits),
            "matched_keys": hits, "key_counts": zeroed,
            "separate_source_archive": record_matches(root, catalog, index, {MED_ARCHIVE}),
            "reopened_utc": datetime.now(timezone.utc).isoformat()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_subparsers(dest="phase", required=True)
    phases.add_parser("selectors").add_argument("--table", type=Path, required=True)
    for phase in ("pilot", "full"):
        command = phases.add_parser(phase)
        command.add_argument("--selectors", type=Path, required=True)
        command.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    if args.phase == "selectors":
        sys.stdout.buffer.write(selectors(args.table))
    else:
        print(json.dumps(measurement(args.phase, args.selectors, args.snapshot), indent=2, sort_keys=True))
