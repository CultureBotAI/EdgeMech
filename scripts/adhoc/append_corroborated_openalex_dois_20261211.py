"""Build the private portable DOI successor from reviewed work and item identities.

EdgeMech #321, 2026-12-11. Preserve the complete previous table, append only
independently corroborated journal identifiers, and retain other candidates in
a separate item-level accounting. No network calls or article access.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

from append_numbered_title_doi_attributions_20261211 import HEADER as PREVIOUS_HEADER
from append_pubmed_doi_spellings_20261211 import CATALOG, as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREVIOUS = ("portable-native-title-doi-attribution-20261211/doi-lookup-v3.tsv.gz",
            "90372f167b950a42e37ea4d75b8e275137e16532c15ec21eb7e256a7d3cd6116")
CANDIDATES = ("residual-openalex-esummary-comparison-20261211/doi-candidates.tsv",
              "9da384ade4acf979a336956a14c494b74c92163c0b2b3e12aa19518a7246bb5e")
ITEMS = ("portable-bacdive-openalex-doi-20261211/openalex-citation-items.tsv.gz",
         "39d0b697a65342e0d5bec4ae328d6dfac8b49cb27a7acabb741a52f80bc7c93c")
HEADER = (*PREVIOUS_HEADER, "v4_source_routes", "confirmed_openalex_pubmed_pmids",
          "confirmed_openalex_numbered_items", "confirmed_openalex_bibliography_items")
ROLES = {"primary_article_verified": "primary_article", "alternate_version_or_deposit": "alternate_version",
         "unresolved_bibliographic_discrepancy": "unconfirmed", "registry_record_role_unconfirmed": "unconfirmed",
         "outside_checked_registry": "unconfirmed"}


def rows_of(data):
    return list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))


def checked_candidates(data, items, control=None):
    registry_rows = rows_of(data)
    source = {r["pmid"]: r for r in registry_rows if control is None or r["pmid"] == control}
    require(len(registry_rows) == len({r["pmid"] for r in registry_rows}) == 87,
            "Compared candidates must be distinct PMIDs")
    found = defaultdict(list)
    for row in items:
        if row["openalex_candidate_doi"] and (control is None or row["pmid"] == control):
            pmid = row["pmid"]
            candidate = source[pmid]
            require(candidate["independent_primary_doi_evidence"] == "unverified_in_compared_sources"
                    and row["openalex_status"] == "same_work_doi"
                    and candidate["openalex_doi"] == row["openalex_candidate_doi"]
                    and candidate["openalex_work"] == row["openalex_work"]
                    and candidate["bibliographic_status"] == row["bibliographic_status"]
                    and candidate["source_response_sha256"] == row["openalex_page_sha256"]
                    and candidate["result_index"] == row["result_index"],
                    "OpenAlex candidate and native item point to different evidence")
            found[pmid].append(row)
    require(set(source) == set(found), "Native candidate item owners differ")
    if control is None:
        require(len({r["item_pointer"] for rows in found.values() for r in rows}) == 113,
                "Candidate or native item population differs")
    return source, found


def previous_table(packed):
    original = gzip.decompress(packed)
    rows = list(csv.reader(io.StringIO(original.decode()), delimiter="\t"))
    require(tuple(rows[0]) == PREVIOUS_HEADER, "Previous table schema differs")
    keys = [r[0] for r in rows[1:]]
    require(len(keys) == 85062 and keys == sorted(set(keys))
            and all(len(r) == len(PREVIOUS_HEADER) for r in rows),
            "Previous DOI rows differ")
    return original, dict(zip(keys, rows[1:], strict=True))


def portable_row(doi, prior, pmids, item_rows, catalog_ids):
    """Previous columns retain their dated roles. New off-roster host scopes are explicit."""
    pmids = sorted(pmids, key=int)
    matched = [row for pmid in pmids for row in item_rows[pmid]]
    require(all(row["openalex_candidate_doi"] == doi and row["native_role"] in {"reference", "bibliography"}
                for row in matched)
            and len(matched) == len({r["item_pointer"] for r in matched}), "Mismatched confirmed work")
    if prior is None:
        require(pmids, "Unassigned work outside the predecessor")
        # A catalogue hit would need its own byte-level readback.
        matched_id = "doi:" + doi in catalog_ids or any("pmid:" + uid in catalog_ids for uid in pmids)
        m1_flags = ["NA"] * 3 if matched_id else ["0"] * 3
        prior = [doi, "outside_v3", "0", "0", "0", "0", "", "", "", "", *m1_flags,
                 "NA", "NA", "NA", "", "", "outside_v3", "0", "", "", "", ""]
        routes = []
    else:
        require(prior[0] == doi, "Previous DOI differs")
        routes = prior[18].split("+")
    if pmids:
        routes.append("registry_corroborated_openalex_pmid")
    require(len(prior) == len(PREVIOUS_HEADER), "Incomplete previous row")
    return [*prior, "+".join(routes), "|".join(pmids),
            str(sum(r["native_role"] == "reference" for r in matched)),
            str(sum(r["native_role"] == "bibliography" for r in matched))]


def validate_projection(original, previous, output):
    reconstructed = as_tsv(PREVIOUS_HEADER, [row[:len(PREVIOUS_HEADER)] for row in output if row[0] in previous])
    require(reconstructed == original, "Removing new keys and columns does not restore V3")
    require([sum(int(r[i]) for r in output) for i in (2, 3, 4, 5, 19)] == [173899, 57456, 1, 505, 3],
            "Previous source-role marginals differ")


def disposition(candidate, reviewed, registry):
    doi = candidate["openalex_doi"]
    fine, coarse = reviewed["disposition"], reviewed["v4_role"]
    require(reviewed["pmid"] == candidate["pmid"] and reviewed["openalex_doi"] == doi
            and fine in ROLES and ROLES[fine] == coarse
            and reviewed["reason"].strip(), "Independent work classification differs")
    if coarse == "primary_article":
        source = registry.get(doi)
        require(source is not None and source["type"] == "journal-article"
                and source["doi"] == doi and reviewed["evidence_sha256"] in source["page_hashes"]
                and reviewed["evidence_source"].strip(),
                "Primary disposition lacks an exact registered journal article and source page")
    return coarse


def read_registry(inputs, selected):
    registry = {}
    for path, sha, zip_path, zip_sha in inputs:
        report = json.loads(checked_file(Path(path), sha))
        with ZipFile(io.BytesIO(checked_file(Path(zip_path), zip_sha))) as archive:
            require(len(archive.namelist()) == len(set(archive.namelist())), "Repeated registry archive member")
            for doi in selected & report["by_doi"].keys():
                obj = report["by_doi"][doi]
                if obj["state"] != "crossref_registered":
                    continue
                page = obj["page"]
                require(type(page) is int and 0 <= page < len(report["pages"]), "Invalid registry page")
                receipt = report["pages"][page]
                require(doi in receipt["requested"] and re.fullmatch(r"[a-f0-9]{64}", receipt["sha256"]),
                        "Wrong DOI on registration page")
                raw = archive.read("responses/" + receipt["sha256"] + ".json")
                require(digest(raw) == receipt["sha256"], "Registry response bytes differ")
                position = obj["result_index"]
                records = json.loads(raw)["message"]["items"]
                require(type(position) is int and 0 <= position < len(records), "Invalid registry result position")
                record = records[position]
                require(record["DOI"].lower() == doi and record == obj["record"],
                        "Registry work differs from archived result")
                record_hash = digest(json.dumps(record, sort_keys=True, separators=(",", ":")).encode())
                item = registry.setdefault(doi, {"doi": doi, "type": record["type"],
                                                  "record_hash": record_hash, "page_hashes": set()})
                require(item["record_hash"] == record_hash, "Conflicting registered work")
                item["page_hashes"].add(receipt["sha256"])
    return registry


def control_receipt(uid, control, disposition_hash, inputs):
    payload = dict(control_pmid=uid, control_table_sha256=digest(control), dispositions_sha256=disposition_hash,
                   registry_inputs=[{"report_sha256": sha, "archive_sha256": zip_sha}
                                    for _, sha, _, zip_sha in inputs],
                   v3_sha256=PREVIOUS[1], candidate_comparison_sha256=CANDIDATES[1],
                   native_item_table_sha256=ITEMS[1], dated_catalogue_sha256=CATALOG[1])
    return (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode()


def run(args):
    original, previous = previous_table(checked(args.root, PREVIOUS))
    items = rows_of(gzip.decompress(checked(args.root, ITEMS)))
    candidate_bytes = checked(args.root, CANDIDATES)
    uid = args.control_pmid
    control_candidates, control_items = checked_candidates(candidate_bytes, items, uid)
    classifications = rows_of(checked_file(args.dispositions, args.dispositions_sha256))
    reviewed = {r["pmid"]: r for r in classifications}
    require(len(reviewed) == len(classifications) == 87,
            "Registry review must account for every candidate once")
    catalog = json.loads(checked(args.root, CATALOG))
    catalog_ids = {s.casefold() for r in catalog.values() for s in r["identifiers"]}
    require(len(catalog) == 647, "Different dated M1 catalogue")
    first = control_candidates[uid]
    registry = read_registry(args.registry, {first["openalex_doi"]})
    require(disposition(first, reviewed[uid], registry) == "primary_article",
            "The table control needs an independently confirmed journal DOI")
    doi = first["openalex_doi"]
    require(sum(r["openalex_doi"] == doi for r in classifications) == 1, "Pick a single-PMID DOI control")
    pilot = portable_row(doi, previous.get(doi), [uid], control_items, catalog_ids)
    control = gzip_bytes(as_tsv(HEADER, [pilot]))
    receipt = control_receipt(uid, control, args.dispositions_sha256, args.registry)
    pilot_path = args.out / "pilot-v4.tsv.gz"
    receipt_path = args.out / "pilot-v4-receipt.json"
    if args.phase == "pilot":
        publish(pilot_path, control, allow_identical=True)
        publish(receipt_path, receipt, allow_identical=True)
        return
    require(pilot_path.read_bytes() == control and receipt_path.read_bytes() == receipt,
            "Wrong persisted primary-work control or source bundle")
    candidates, found = checked_candidates(candidate_bytes, items)
    require(set(reviewed) == set(candidates), "Classification cohort differs")
    registry = read_registry(args.registry, {r["openalex_doi"] for r in candidates.values()})
    primary = defaultdict(list)
    for pmid in candidates:
        if disposition(candidates[pmid], reviewed[pmid], registry) == "primary_article":
            primary[candidates[pmid]["openalex_doi"]].append(pmid)
    keys = sorted(previous.keys() | primary.keys())
    output = [portable_row(key, previous.get(key), primary.get(key, []), found, catalog_ids) for key in keys]
    validate_projection(original, previous, output)
    require(output[keys.index(doi)] == pilot, "Final table and positive control differ")
    evidence_cols = ("disposition", "v4_role", "evidence_source", "evidence_sha256", "reason")
    row_header = [*items[0], *evidence_cols, "v4_confirmed_doi"]
    attribution = []
    for item in items:
        r = reviewed.get(item["pmid"])
        status = item["openalex_status"]
        require((r is not None) == (status == "same_work_doi"), "Candidate/source status mismatch")
        additional = [r[k] for k in evidence_cols] if r else [status, "no_candidate", "", "", ""]
        assigned = item["openalex_candidate_doi"] if r and r["v4_role"] == "primary_article" else ""
        attribution.append([*item.values(), *additional, assigned])
    require(sum(int(r[-2]) + int(r[-1]) for r in output) == sum(bool(r[-1]) for r in attribution),
            "Confirmed native items and portable DOI counts differ")
    publish(args.out / "doi-lookup-v4.tsv.gz", gzip_bytes(as_tsv(HEADER, output)), allow_identical=True)
    publish(args.out / "item-attributions-v4.tsv.gz",
            gzip_bytes(as_tsv(row_header, attribution)), allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["pilot", "full"])
    for key in ("root", "out", "dispositions"):
        cli.add_argument("--" + key, type=Path, required=True)
    cli.add_argument("--dispositions-sha256", required=True)
    cli.add_argument("--registry", nargs=4, action="append", required=True,
                     metavar=("REPORT", "REPORT_SHA256", "ZIP", "ZIP_SHA256"))
    cli.add_argument("--control-pmid", required=True)
    run(cli.parse_args())
