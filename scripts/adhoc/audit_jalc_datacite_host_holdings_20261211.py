"""Verify exact JaLC/DataCite DOI and PMID selectors in a retained offline catalog (#321, 2026-12-11).

Run positive control using audit_external_doi_holdings_v4_20261211.py first, then this
reader's first and full phases. Results go only to stdout for operator-controlled storage.
"""

import argparse
import csv
import io
import json
import sys
from collections import Counter, defaultdict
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

SOURCES = {
    "JaLC": ("jalc-5-registration-identities-20261211/canonical/roles.json",
             "a2d478432681f609da52659d34f991d0f844f48e97d4eb71461479312c6a3768",
             "source:jalc:bacdive-5-registration-identities-20261211"),
    "DataCite": ("datacite-7-registration-identities-20261211/roles.json",
                 "142d5ca4ac5a7e251114b93f0ce6278ba698b6f08f520cc0dc7022e071de1b25",
                 "source:datacite:bacdive-7-registration-identities-20261211"),
}
FIRST = ("10.18999/nagjms.57.1-2.69", "7898564")
COLUMNS = ("agency", "doi", "pmid", "registered_object_role", "work_identity", "primary_edition_doi", "bibliography_items")


def selectors(root):
    rows = []
    for agency, (path, pin, _) in SOURCES.items():
        raw = (root / path).read_bytes()
        require(sha(raw) == pin, "Different source role table")
        for row in json.loads(raw)["rows"]:
            if agency == "JaLC":
                role = row["role"]
                article = role == "indexed_article_version_of_record"
                identity = "same_indexed_article" if article else "distinct_degree_thesis_with_matching_title"
                primary = "indexed_article_version_of_record" if article else "distinct_thesis"
            else:
                role, identity, primary = row["registered_object_role"], row["work_identity"], row["primary_edition_doi"]
            rows.append(dict(zip(COLUMNS, (agency, row["doi"], row["pmid"], role, identity, primary, len(row["native_items"])),
                                 strict=True)))
    require((rows[0]["doi"], rows[0]["pmid"]) == FIRST and rows[0]["registered_object_role"] == "indexed_article_version_of_record"
            and Counter(r["agency"] for r in rows) == {"JaLC": 5, "DataCite": 7}
            and len({r["doi"] for r in rows}) == len({r["pmid"] for r in rows}) == 12, "Different source cohort")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return rows, stream.getvalue().encode()


def measure(row, library, catalog, index):
    doi, pmid = "doi:" + row["doi"], "pmid:" + row["pmid"]
    records = record_matches(library, catalog, index, {doi, pmid})
    matches = {k: {r["record_sha256"] for r in records if k in r["matched"]} for k in (doi, pmid)}
    publications = [r for r in records if r["publication_kind"] and r["state"] == "verified_local_bytes"]
    return {**row, "doi_match": bool(matches[doi]), "pmid_match": bool(matches[pmid]),
            "same_record_both": bool(matches[doi] & matches[pmid]), "verified_publication": bool(publications),
            "verified_body": any(r["kind"] in ("pdf", "fulltext") for r in publications), "records": records}


def report(phase, root, directory):
    rows, tsv = selectors(root)
    if phase == "selectors":
        return tsv
    require((directory / "selectors.tsv").read_bytes() == tsv, "Saved selectors differ")
    status_raw, catalog_raw = ((directory / name).read_bytes() for name in ("status.json", "catalog.json"))
    status, catalog = map(json.loads, (status_raw, catalog_raw))
    started, finished = (utc_marker(directory / name) for name in ("started.utc", "finished.utc"))
    require(status["status"] == "ok" and status["node"] == "m1" and status["network_used"] is False and
            type(status["catalog_records"]) is int and status["catalog_records"] == len(catalog)
            and started.startswith("2026-12-11T22:") and finished.startswith("2026-12-11T22:") and started <= finished,
            "Different local catalog boundary")
    library = Path(status["root"])
    index = defaultdict(set)
    for key, entry in catalog.items():
        for ident in entry["identifiers"]:
            index[ident.casefold()].add(key)
    positive = record_matches(library, catalog, index, {"doi:" + CONTROL_DOI, "pmid:" + CONTROL_PMID})
    require(any(r["record_sha256"] == CONTROL_RECORD and r["object_sha256"] == CONTROL_OBJECT and r["size_bytes"] == 141076
                and r["kind"] == "fulltext" and r["state"] == "verified_local_bytes"
                and r["matched"] == ["doi:" + CONTROL_DOI, "pmid:" + CONTROL_PMID] for r in positive), "Barberán control differs")
    prior = (directory / "positive.json").read_bytes()
    control = json.loads(prior)
    context = {"node": "m1", "catalog_started_utc": started, "catalog_finished_utc": finished,
               "status_sha256": sha(status_raw), "catalog_sha256": sha(catalog_raw), "catalog_records": len(catalog)}
    for k, v in {**context, "positive_control": positive}.items():
        require(json_matches(json.dumps(control[k]), v), "Stored positive control differs from retained catalog")
    context.update(positive_sha256=sha(prior), selectors_sha256=sha(tsv), network_used=False,
                   source_roles={agency: info[1] for agency, info in SOURCES.items()})
    first = {**context, "result": measure(rows[0], library, catalog, index)}
    if phase == "first":
        return encode(first)
    first_raw = (directory / "first.json").read_bytes()
    require(json_matches(first_raw, first), "Earlier actual JaLC work measurement differs")
    results = [first["result"], *(measure(row, library, catalog, index) for row in rows[1:])]
    summary = {k: sum(r[k] for r in results) for k in ("doi_match", "pmid_match", "same_record_both", "verified_publication", "verified_body")}
    archives = {agency: record_matches(library, catalog, index, {v[2]}) for agency, v in SOURCES.items()}
    return encode({**context, "first_sha256": sha(first_raw), "pairs": len(rows), "results": results, "summary": summary,
                   "separate_registration_archives": archives})


def encode(data):
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("phase", choices=("selectors", "first", "full"))
    cli.add_argument("root", type=Path)
    cli.add_argument("directory", type=Path)
    args = cli.parse_args()
    sys.stdout.buffer.write(report(args.phase, args.root, args.directory))
