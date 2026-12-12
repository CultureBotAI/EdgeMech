"""Append individually approved Annales article decisions to the two V8 tables.

EdgeMech #321, 2026-12-12. Run the single-PMID pilot, inspect the saved work
and bibliography rows, then supply the frozen receipt(s) to the full phase.
"""

import argparse
import gzip
import json
import re
from pathlib import Path

from append_cnki_journal_attributions_20261211 import restore
from append_corroborated_openalex_dois_20261211 import rows_of
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from append_serial_corroborated_article_20261211 import WORK as V8_WORK
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

V8 = "portable-pubmed-journal-doi-v8-20261211/"
PRIOR = {
    "works": (V8 + "doi-lookup-v8.tsv.gz", "6dee0d8e48c9834df81c764481c7295b648e03556b0ccda51e0e38071ea74693"),
    "items": (V8 + "item-attributions-v8.tsv.gz", "aaf6ce611ebba0ae5be6d4b5b86781f5ddaf438cd8f5a40c9e902a0d890b5268"),
    "summary": (V8 + "readback.json", "f1b160a25d83fc1f1bf3bbde3d49166d087f41f65c47b1e25bade91b486b5d74"),
}
PILOT = "6508078"
REVIEWED = {
    "6508070": "3400131e80a9ef2fcbb74f8a7447146aa900c1e31a6505876c0a503aba3de53f",
    "6651128": "c12909ad4d8ca7f48503b716d313da11041b48685a2a33d0f21c6c22643e9d5e",
    "6508078": "8533f66d48171367291f26b6bea6a58ae91a0b1b596b53307e2991cbda03cec9",
}
ROLE = "externally_attributed_journal_article_doi"
ROUTE = "annales_publisher_pubmed_crossref"
WORK = (*V8_WORK, "v9_source_routes", "annales_pmid", "annales_bibliography_items", "annales_decision_sha256")
ITEM = ("annales_role", "annales_registered_doi", "annales_publisher_evidence_sha256",
        "annales_crossref_sha256", "annales_decision_sha256", "v9_confirmed_doi")


def bind_item(item, decision, receipt_sha):
    """Only append a confirmed DOI to the exact previously unresolved native row."""
    pmid = decision["pmid"]
    doi = decision["doi"]
    require(REVIEWED.get(pmid) == receipt_sha and decision["schema"] == "annales-work-identity/v1"
            and decision["source_role"] == ROLE and type(doi) is str
            and re.fullmatch(r"10\.[0-9]{4,9}/[^\s]+", doi) and decision["registered_doi"].casefold() == doi,
            "Unapproved article role or DOI")
    record = item["record_pointer"]
    require(decision["native_pointer"] == item["item_pointer"] and decision["record_pointer"] == record
            and re.fullmatch(r"/(?:0|[1-9]\d*)", record)
            and re.fullmatch(re.escape(record) + r"/External links/literature(?:/(?:0|[1-9]\d*))?", item["item_pointer"])
            and item["pmid"] == pmid and item["native_role"] == "bibliography", "Different native citation owner")
    require(item["pubmed_status"] == "no_typed_doi" and item["med_status"] == "med_without_reported_doi"
            and not item["v8_confirmed_doi"] and item["openalex_status"] == "same_work_doi"
            and item["openalex_candidate_doi"] == doi and item["disposition"] == "unresolved_bibliographic_discrepancy"
            and item["pubmed_response_sha256"] == decision["pubmed_sha256"] and item["evidence_source"] == "Crossref"
            and item["evidence_sha256"] == decision["crossref_sha256"]
            and re.fullmatch(r"[a-f0-9]{64}", decision["publisher_evidence_sha256"]),
            "Different predecessor decision or source member")
    return [*item.values(), ROLE, decision["registered_doi"], decision["publisher_evidence_sha256"],
            decision["crossref_sha256"], receipt_sha, doi]


def work_row(decision, receipt_sha):
    values = dict.fromkeys(V8_WORK, "")
    for field in V8_WORK:
        if field.endswith(("_items", "_mentions")):
            values[field] = "0"
        if field.endswith("source_routes"):
            values[field] = "outside_v8"
    values.update(doi=decision["doi"], membership="outside_v8", m1_held="NA", m1_body="NA", m1_abstract="NA",
                  m5_held="NA", m5_body="NA", m5_abstract="NA")
    return [*values.values(), ROUTE, decision["pmid"], "1", receipt_sha]


def project(root, out, phase, receipts):
    require(phase in {"pilot", "full"}, "Invalid phase")
    paths = dict(receipts)
    allowed = set(REVIEWED.values())
    expected = {REVIEWED[PILOT]} if phase == "pilot" else allowed
    require(len(paths) == len(receipts) and paths.keys() == expected,
            "Expected the approved single control or all reviewed decisions")
    prior_work = gzip.decompress(checked(root, PRIOR["works"]))
    prior_items = gzip.decompress(checked(root, PRIOR["items"]))
    summary = json.loads(checked(root, PRIOR["summary"]))
    works = rows_of(prior_work)
    items = rows_of(prior_items)
    originals = {w["doi"]: w for w in works}
    require(list(originals) == sorted(originals) and len(works) == len(originals) == summary["distinct_doi_keys"]
            and tuple(works[0]) == V8_WORK and len(items) == len({r["item_pointer"] for r in items}),
            "Predecessor table identity differs")
    old_item_header = list(items[0])
    item_header = (*old_item_header, *ITEM)

    def approved(pmid):
        sha = REVIEWED[pmid]
        decision = json.loads(checked_file(Path(paths[sha]), sha))
        matches = [r for r in items if r["pmid"] == pmid]
        require(len(matches) == 1 and decision["pmid"] == pmid and decision["doi"] not in originals,
                "Expected one new work and a single native citation")
        return (decision, work_row(decision, sha), bind_item(matches[0], decision, sha))

    pilot = approved(PILOT)
    controls = {"pilot-work.tsv.gz": gzip_bytes(as_tsv(WORK, [pilot[1]])),
                "pilot-item.tsv.gz": gzip_bytes(as_tsv(item_header, [pilot[2]]))}
    if phase == "pilot":
        for name, data in controls.items():
            publish(out / name, data, allow_identical=True)
        return
    require(all((out / name).read_bytes() == data for name, data in controls.items()), "Different persisted pilot")
    accepted = [pilot] + [approved(pmid) for pmid in sorted(REVIEWED) if pmid != PILOT]
    added_works = {d["doi"]: w for d, w, _ in accepted}
    changed_items = {d["native_pointer"]: i for d, _, i in accepted}
    require(len(added_works) == len(changed_items) == len(receipts), "Repeated confirmed registration or citation")

    work_table = as_tsv(WORK, (
        added_works[k] if k in added_works else [*originals[k].values(), originals[k]["v8_source_routes"], "", "0", ""]
        for k in sorted(originals.keys() | added_works.keys())))
    item_table = as_tsv(item_header, (
        changed_items[r["item_pointer"]] if r["item_pointer"] in changed_items else
        [*r.values(), *([""] * (len(ITEM) - 1)), r["v8_confirmed_doi"]] for r in items))
    require(restore(work_table, V8_WORK, originals) == prior_work and restore(item_table, old_item_header) == prior_items,
            "V8 stream reconstruction differs")
    increment = len(accepted)
    result = {
        "source_route": ROUTE, "control_pmid": PILOT, "v8_inputs": PRIOR,
        "decision_sha256_by_pmid": {d["pmid"]: REVIEWED[d["pmid"]] for d, _, _ in accepted},
        "assigned_bibliography": [{"pmid": d["pmid"], "doi": d["doi"], "native_pointer": d["native_pointer"],
                                   "record_pointer": d["record_pointer"]} for d, _, _ in accepted],
        "v8_work_stream_sha256": digest(prior_work), "v8_item_stream_sha256": digest(prior_items),
        "literal_keys": summary["literal_keys"], "native_pmid_only_items": summary["native_pmid_only_items"],
        "distinct_doi_keys": len(originals) + increment, "added_work_keys": increment, "added_native_items": increment,
        "attributed_pmid_only_items": summary["attributed_pmid_only_items"] + increment,
        "unresolved_pmid_only_items": summary["unresolved_pmid_only_items"] - increment,
        "external_only_keys": summary["external_only_keys"] + increment,
        "external_keys_including_literal_overlap": summary["external_keys_including_literal_overlap"] + increment,
        "added_work_m1_holdings": "unmeasured", "added_work_m5_holdings": "unmeasured",
    }
    for name, data in {"doi-lookup-v9.tsv.gz": gzip_bytes(work_table),
                       "item-attributions-v9.tsv.gz": gzip_bytes(item_table),
                       "readback.json": (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()}.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--decision", nargs=2, metavar=("SHA256", "PATH"), action="append", required=True)
    options = cli.parse_args()
    project(options.root, options.out, options.phase, options.decision)
