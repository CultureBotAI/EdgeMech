"""Add verified registered work identifiers to the private DOI lookup for #321, 2026-12-11.

Reads the earlier table, PMID-only source positions, typed PubMed identifiers,
the dated local catalogue and registration evidence. Saves a one-work control,
a two-row attribution table and the extended lookup without any network access.
"""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path

from bacdive_private_report_20261210 import publish
from export_native_external_doi_union_20261211 import HEADER, read
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREVIOUS = (
    "portable-bacdive-doi-union-1600-20261211/doi-lookup.tsv.gz",
    "f40c5897524f0cb50d9638a967cb17dcb639794b935ab0d13f48c908600313b6",
)
SUMMARY = (
    "bacdive-med-1085-pubmed-esummary-20261211/full.json",
    "0588096f066f658e2a9c365bb2492b38e6b8c75179bc2c473262106adc2e1ed3",
)
CATALOG = (
    "pmid-only-393-m1-library-20261211/catalog.json",
    "8e28ce71e1e08866ea7f2cb587072c0415bc27424a43d814f7852f77ceef2d3d",
)
WORKS = {
    "30797225": ("10.29252/.23.3.209", "10.29252/ibj.23.3.209", "10.29252/ibj.23.3.209"),
    "31103023": ("10.29252/.23.5.344", "10.29252/ibj.23.5.344", "10.29252/ibj.23.5.6"),
}
AGENCY = "pubmed-two-journal-identifiers-20261211"
PRINTED_SOURCE = (
    AGENCY + "/READBACK.md",
    "479d3701654a4b68be41e9212380676d80ff8b030ba37cac3124955d1dce9dcc",
)
CROSSREF = {
    "30797225": "913d099257227485451ac0b40ac7f4ef01f3d59ad23c065fb1a0c3ed5afd1d38",
    "31103023": "f824dad4fb33d6642490b50004b231d8be61a18c0f70664c3c7ad2fa4b3b7f5a",
}
HANDLES = {
    "30797225": [
        (1, "1db33be46b6fdeb3f0b73d94ed90857631c1c7a3b21edccec4130d46f423d2e8"),
        (2, "84b2185ccbb3aa64d6997d3bd09da90b4afa6267274a1e90b928db319c5709bc"),
    ],
    "31103023": [
        (3, "5f17c0b55040f085a4f270258fc8552462bd8cbd7a3185ad83085d6587265e1a"),
        (4, "f4ec9801fd7b4d27dfa5ca2495632d52c23f892fed02fce166d5da8fa5bb8c89"),
        (5, "980b9baa15a2dbde6e4657cffa4a8d5375e7210096977da4f9245f6912ab0173"),
    ],
}
PAGE = (
    "bacdive-med-1085-pubmed-esummary-20261211/responses/"
    "517e466d0a4d18ed23a319b6539cb3390cbd99985fd1995fba8bb302e1f2bc51.json",
    "2349421b5a6a91f6e124fcc1524403798b296eff089413cc1b5a9354936fafbd",
)
PILOT = "30797225"
TABLE_HEADER = (*HEADER, "pubmed_esummary_doi_as_reported", "printed_doi_as_reported")
DETAIL_HEADER = (
    "pmid",
    "registered_doi",
    "pubmed_esummary_doi_as_reported",
    "printed_doi_as_reported",
    "record_pointer",
    "item_pointer",
    "numbered_reference_items",
    "bibliography_items",
    "med_status",
    "esummary_response_sha256",
    "crossref_record_sha256",
    "esummary_pages",
    "crossref_pages",
    "registered_handle_target",
)


def checked(root, entry):
    return checked_file(root / entry[0], entry[1])


def as_tsv(header, rows):
    target = io.StringIO(newline="")
    writer = csv.writer(target, delimiter="\t", lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return target.getvalue().encode()


def native_evidence(pmid, items, summary, catalogue_ids, predecessor_keys):
    raw, printed, registered = WORKS[pmid]
    spellings = {raw, printed, registered}
    require(spellings.isdisjoint(predecessor_keys), "A spelling was already enrolled")
    source = [item for item in items if item["pmid"] == pmid]
    require(
        len(source) == 1
        and source[0]["source_role"] == "bibliography"
        and source[0]["med_status"] == "med_without_reported_doi"
        and source[0]["unambiguous_med_doi"] is None
        and not source[0]["prior_external"],
        "Unexpected native citation role or MED assignment",
    )
    result = summary["by_pmid"][pmid]
    require(
        result["pubmed_articleid"] == result["uid"] == pmid
        and result["status"] == "one_typed_doi"
        and result["doi_articleids"] == [raw]
        and result["normalized_dois"] == [raw],
        "Different typed PubMed DOI",
    )
    require(
        catalogue_ids.isdisjoint({f"pmid:{pmid}"} | {f"doi:{v}" for v in spellings}),
        "M1 catalogue contains a candidate work and requires a byte-level measurement",
    )
    require(result["response_sha256"] == PAGE[1], "Different source response")
    return source[0]


def load_prior(root):
    blob = gzip.decompress(checked(root, PREVIOUS))
    reader = csv.reader(io.StringIO(blob.decode()), delimiter="\t")
    require(tuple(next(reader)) == HEADER, "Previous header differs")
    rows = list(reader)
    keys = [row[0] for row in rows]
    require(keys == sorted(set(keys)) and len(keys) == 85059, "Prior membership differs")
    return blob, rows, set(keys)


def check_work_identity(pmid, pubmed, crossref, handles):
    raw, printed, registered = WORKS[pmid]
    require(
        pubmed["uid"] == pmid
        and [v["value"] for v in pubmed["articleids"] if v["idtype"] == "pubmed"] == [pmid]
        and [v["value"] for v in pubmed["articleids"] if v["idtype"] == "doi"] == [raw],
        "Typed PMID or reported DOI differs",
    )
    require(
        crossref["DOI"] == registered
        and len(crossref["title"]) == 1
        and pubmed["title"].rstrip(".").casefold() == crossref["title"][0].rstrip(".").casefold()
        and pubmed["fulljournalname"].casefold() == crossref["container-title"][0].casefold()
        and pubmed["volume"] == crossref["volume"]
        and pubmed["issue"] == crossref["issue"]
        and pubmed["pubdate"].split()[0] == str(crossref["issued"]["date-parts"][0][0])
        and pubmed["authors"][0]["name"].startswith(crossref["author"][0]["family"] + " "),
        "Registry and PubMed publication metadata differ",
    )
    forms = list(dict.fromkeys([raw, printed, registered]))
    require([h["handle"].lower() for h in handles] == forms, "Handle keys or order differ")
    for handle, form in zip(handles, forms, strict=True):
        expected = 1 if form == registered else 100
        require(
            type(handle["responseCode"]) is int and handle["responseCode"] == expected,
            "Handle lookup differs",
        )
    (url,) = [v["data"]["value"] for v in handles[-1]["values"] if v["type"] == "URL"]
    require(url == crossref["resource"]["primary"]["URL"], "Registry and handle targets differ")
    return url


def case_row(root, pmid, items, summary, catalogue, keys, provider):
    item = native_evidence(pmid, items, summary, catalogue, keys)
    pubmed = provider["result"][pmid]
    registration = json.loads(
        checked_file(root / AGENCY / f"crossref-record-{pmid}.json", CROSSREF[pmid])
    )
    require(
        registration["status"] == "ok" and registration["message-type"] == "work",
        "Unexpected registration source",
    )
    registry = registration["message"]
    handles = [
        json.loads(checked_file(root / AGENCY / f"handle-{number}.json", pin))
        for number, pin in HANDLES[pmid]
    ]
    url = check_work_identity(pmid, pubmed, registry, handles)
    raw, printed, registered = WORKS[pmid]
    printed_note = checked(root, PRINTED_SOURCE).decode()
    expected_row = f"| {pmid} | `{raw}` | `{printed}` | `{registered}` |"
    require(
        sum(line.startswith(expected_row) for line in printed_note.splitlines()) == 1,
        "Published first-page DOI attribution differs",
    )
    row = (
        registered,
        "external_only",
        0,
        0,
        0,
        1,
        pmid,
        "Crossref+DOI.org",
        item["med_status"],
        "",
        0,
        0,
        0,
        "NA",
        "NA",
        "NA",
        raw,
        printed,
    )
    detail = (
        pmid,
        registered,
        raw,
        printed,
        item["raw_record_pointer"],
        item["item_pointer"],
        0,
        1,
        item["med_status"],
        PAGE[1],
        CROSSREF[pmid],
        pubmed["pages"],
        registry["page"],
        url,
    )
    return row, detail


def table_bytes(rows):
    return gzip.compress(as_tsv(TABLE_HEADER, rows), mtime=0)


def run(root, out, pilot_sha):
    predecessor, prior_rows, keys = load_prior(root)
    items = json.loads(read(root, "items"))["rows"]
    report = json.loads(checked(root, SUMMARY))
    catalogue = json.loads(checked(root, CATALOG))
    require(len(catalogue) == 647, "Different 16 UTC catalogue")
    ids = {
        identifier.casefold() for entry in catalogue.values() for identifier in entry["identifiers"]
    }
    provider = json.loads(checked(root, PAGE))
    inputs = (items, report, ids, keys, provider)
    control, detail = case_row(root, PILOT, *inputs)
    pilot = as_tsv(DETAIL_HEADER, [detail])
    lookup_pilot = table_bytes([control])
    control_path = out / "pilot-lookup.tsv.gz"
    if pilot_sha is None:
        publish(out / "pilot.tsv", pilot, allow_identical=True)
        publish(control_path, lookup_pilot, allow_identical=True)
        return
    require(checked_file(out / "pilot.tsv", pilot_sha) == pilot, "Saved control differs")
    saved_lookup = checked_file(control_path, digest(lookup_pilot))
    other, other_detail = case_row(root, "31103023", *inputs)
    additions = {r[0] for r in (control, other)}
    require(len(additions) == 2, "Duplicate registered works")
    rows = [(*r, "", "") for r in prior_rows]
    rows.extend((control, other))
    rows.sort(key=lambda r: r[0])
    restored = as_tsv(HEADER, [r[: len(HEADER)] for r in rows if r[0] not in additions])
    require(restored == predecessor and len(rows) == 85061, "Earlier rows differ")
    require(
        table_bytes([r for r in rows if r[0] == control[0]]) == saved_lookup,
        "Full lookup control differs",
    )
    output = out / "doi-lookup-v2.tsv.gz"
    publish(output, table_bytes(rows), allow_identical=True)
    publish(
        out / "two-source-rows.tsv",
        as_tsv(DETAIL_HEADER, [detail, other_detail]),
        allow_identical=True,
    )
    print(digest(output.read_bytes()), output.name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--verified-pilot-sha256")
    args = cli.parse_args()
    run(args.root, args.out, args.verified_pilot_sha256)
