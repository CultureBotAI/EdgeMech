"""Verify collection-catalogue links in signed BacDive observations with no direct DOI.

December 10, 2026. Reuse the frozen signed-field inventory and independently
verified accession index. Write private pointer-level provenance and structural
counts. Source URLs, organism names and accessions stay in the original inputs.
"""

import argparse
import gzip
import json
import os
import re
import sqlite3
import stat
from collections import Counter
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import RAW, checked, digest
from verify_bacdive_citation_sidecars_20261208 import (
    accession_slug,
    raw_accessions,
)

FIELD = "4a8f0943df2f24d299084edf1977b6012ad1b8c47388b54ff58d991a45693686"
INDEX = "eed7c10103e5c81929520d6d0e06d75294d6505e32376bc94eca7f8fd1c8c4bc"
READBACK = "98ad1d47a0dea8fc40109adb8e5e36c18319200ca49528fd0a4c6c056d031c4b"
SOURCE_HOST = "catalogue-crbip.pasteur.fr"
GENERIC = "https://kctc.kribb.re.kr/En/Kctc"
LABEL = re.compile(r"Collection of Institut Pasteur \(([^()]+)\)")
ACCESSION = re.compile(r"(?:CIP |CRBIP ?)[A-Za-z0-9][A-Za-z0-9._-]*")
PILOT = 7171041
PILOT_SHA = "93576221f0f230e83cf6f648d88f9aa2039555b4e2d56e41e20ec4d185903d4b"


def citation(url, label):
    if not url:
        return "no_source_url", None
    if url == GENERIC:
        return "generic_kctc_url", None
    link = urlsplit(url)
    if link.scheme != "https" or link.netloc != SOURCE_HOST or link.path != "/fiche_catalogue.xhtml":
        return "other_source_url", None
    params = parse_qsl(link.query, keep_blank_values=True)
    if link.fragment or len(params) != 1 or params[0][0] != "crbip":
        return "unsupported_catalogue_url", None
    name = params[0][1].strip()
    if ACCESSION.fullmatch(name) is None:
        return "unsupported_catalogue_accession", None
    heading = LABEL.fullmatch(label or "")
    if heading is None:
        return "missing_or_unrecognized_catalogue_label", None
    if name != heading[1].strip():
        return "citation_url_label_disagree", None
    return "accession_in_url_and_label", name


def literal_deposits(db, index, token):
    """The lossy SQL key only selects candidates; the raw comma-delimited token decides."""
    row = db.execute("SELECT projection FROM records WHERE record_index=?", (index,)).fetchone()
    if row is None:
        return None, []
    record = json.loads(row[0])
    positions = []
    for path, raw, _ in raw_accessions(record, index):
        for n, field_token in enumerate(raw.split(",")):
            if field_token.strip() == token:
                positions.append([path, n])
    return record["General"]["BacDive-ID"], positions


def compare_deposit(db, index, owner_id, token):
    reported_id, positions = literal_deposits(db, index, token)
    if reported_id is not None and reported_id != owner_id:
        raise ValueError("Raw record index belongs to a different BacDive identity")
    possible = [r[0] for r in db.execute("SELECT record_index FROM tokens WHERE encoded=? ORDER BY record_index",
                                         (accession_slug(token),))]
    if positions and index not in possible:
        raise ValueError("Verified accession index omitted a matching source token")
    other = sum(bool(literal_deposits(db, i, token)[1]) for i in possible if i != index)
    if positions:
        status = "same_record_shared_accession" if other else "same_record_unique_accession"
    elif other:
        status = "accession_only_on_other_record"
    else:
        status = "accession_not_found"
    return dict(status=status, matching_deposit_fields=positions, other_literal_records=other,
                same_record_projection_available=reported_id is not None)


def inspect(db, row, records):
    (record,) = records[str(row["bacdive_id"])]
    idx = record["raw_index"]
    fields = record["observations"][row["sign"]]
    if row["fields"] != [f["field_pointer"] for f in fields] or row["direct_doi_keys"]:
        raise ValueError("Signed field binding or direct DOI eligibility differs")
    pins = []
    for field in fields:
        for link in field["bindings"]:
            status = link["resolution"]
            item = None
            detail = {}
            if status == "unique":
                (item,) = link["items"]
                if any(m["role"] == "reference_doi" for m in item["doi_mentions"]):
                    raise ValueError("Direct source item unexpectedly has a typed DOI")
                status, accession = citation(item["doi_or_url"], item["catalogue"])
                if accession is not None:
                    detail = compare_deposit(db, idx, row["bacdive_id"], accession)
                    status = detail.pop("status")
            pins.append(dict(field_pointer=field["field_pointer"], field_reference_pointer=field["reference_field"],
                             raw_reference_id=link["raw_id"], reference_item=item["pointer"] if item else None,
                             status=status, **detail))
    return dict(ordinal=row["ordinal"], occurrence_id=row["occurrence_id"], row_sha256=row["row_sha256"],
                sign=row["sign"], raw_index=idx, links=pins)


def summarize(rows):
    links, occurrences, signs = Counter(), Counter(), Counter()
    for row in rows:
        statuses = {link["status"] for link in row["links"]}
        links.update(link["status"] for link in row["links"])
        has_owner = bool(statuses & {"same_record_unique_accession", "same_record_shared_accession"})
        counts = "with_literal_same_record_link" if has_owner else "without_literal_same_record_link"
        occurrences[counts] += 1
        signs[(row["sign"], counts)] += 1
    return dict(reference_bindings=dict(links), distinct_occurrences=dict(occurrences),
                by_sign={s: {c: n for (k, c), n in sorted(signs.items()) if k == s} for s in ("positive", "negative")})


def run(args):
    source = json.loads(gzip.decompress(checked(args.fields, FIELD)))
    proof = json.loads(checked(args.accession_index / "index-readback.json", READBACK))
    if (proof["verification"], proof["index_sha256"], proof["raw_sha256"]) != ("passed", INDEX, RAW):
        raise ValueError("Accession index and raw-source readback differ")
    candidates = [r for r in source["occurrences"] if r["status"] == "matching_field_record_dois_only"]
    if len(candidates) != 8296 or len({r["ordinal"] for r in candidates}) != len(candidates):
        raise ValueError("Signed field cohort changed")
    if args.ordinal is not None:
        candidates = [r for r in candidates if r["ordinal"] == args.ordinal]
        if len(candidates) != 1:
            raise ValueError("Requested original is outside the enrolled no-direct-DOI cohort")
    else:
        pilot = json.loads(gzip.decompress(checked(args.pilot, PILOT_SHA)))
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.accession_index / "accessions.sqlite", INDEX))
        db.execute("PRAGMA query_only=ON")
        rows = [inspect(db, r, source["records_by_bacdive_id"]) for r in candidates]
    if args.ordinal is None and [r for r in rows if r["ordinal"] == PILOT] != pilot["rows"]:
        raise ValueError("Full lookup did not reproduce the verified pilot")
    report = dict(field_inventory_sha256=FIELD, accession_index_sha256=INDEX, index_verifier_sha256=READBACK,
                  raw_sha256=RAW, selected=len(rows), no_direct_doi_cohort=8296, signed_population=15615,
                  rows=rows, summary=summarize(rows), acquisitions=0, scientific_review_credit=0)
    data = gzip.compress((json.dumps(report, sort_keys=True, separators=(",", ":"))+"\n").encode(), mtime=0)
    args.out.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    info = args.out.parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.geteuid():
        raise ValueError("Expected a private output directory")
    publish(args.out, data, allow_identical=True)
    print(digest(data), len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("fields", "accession-index", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--ordinal", type=int)
    phase.add_argument("--pilot", type=Path, help="The completed, verified single-original gzip")
    run(parser.parse_args())
