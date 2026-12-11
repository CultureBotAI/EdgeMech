"""Append one adjudicated primary article identification to frozen portable DOI tables.

EdgeMech citation accounting, 2026-12-11. Inputs are a pinned private source
decision, predecessor work/item tables and dated catalogue. Reopen a single
real citation first, then attach its source identity to each reviewed native item.
"""
import argparse
import gzip
import json
import re
from pathlib import Path

from append_cnki_journal_attributions_20261211 import INPUTS as V7_INPUTS
from append_cnki_journal_attributions_20261211 import WORK as V7_WORK
from append_cnki_journal_attributions_20261211 import restore
from append_corroborated_openalex_dois_20261211 import rows_of
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREFIX = "portable-cnki-journal-doi-20261211/"
PRIOR = {
    "works": (PREFIX + "doi-lookup-v7.tsv.gz", "1614d8bd32dad27d38ecb3d788df305a0912cc3675cd8334b5f53853d78f03f2"),
    "items": (PREFIX + "item-attributions-v7.tsv.gz", "c11eabb08527e4c3b8e47e243cfd976f5ae4d81e24a122a1628673aa0c0b25b4"),
    "summary": (PREFIX + "readback.json", "db75b1191fa6d9df52f5162a6800c308ee5f3e299d5b1c4440ae63f948150dd3"),
}
ROUTE = "crossref_pubmed_serial_identity"
REVIEWED_DECISION_SHA = "b12b37d9080e0aff27f2c638e955b852d1ff4f26fa02e773920e77968997f781"
WORK = (*V7_WORK, "v8_source_routes", "serial_corroborated_pmid", "serial_corroborated_bibliography_items")
ITEM = ("serial_corroborated_role", "registered_doi_spelling", "journal_nlm_id", "serial_source_receipt_sha256",
        "v8_confirmed_doi")


def source_decision(payload):
    """Consume the source owner's frozen article decision and separate same-journal control."""
    require(digest(payload) == REVIEWED_DECISION_SHA, "Unreviewed serial identity decision")
    role = json.loads(payload)
    pmid, doi = role["pmid"], role["confirmed_doi"]
    evidence = {e["source"]: e for e in role["evidence"]}
    pubmed, med = evidence["NCBI PubMed ESummary"], evidence["Europe PMC MED"]
    oa, cr = evidence["OpenAlex"], evidence["Crossref"]
    serial = evidence["Europe PMC CORE, same-journal control"]
    native = role["native_item_inventory"]
    require(role["schema"] == "bacdive-bibliography-article-identity/v1"
            and role["source_role"] == "externally_attributed_journal_article_doi"
            and role["native_source_role"] == "bibliography" and role["native_field"] == "Pubmed-ID"
            and native["v7_item_table_sha256"] == PRIOR["items"][1] and native["native_literal_dois"] == []
            and med["pmid"] == oa["pmid"] == pmid and cr["doi"].casefold() == oa["doi"].casefold() == doi
            and cr["type"] == "journal-article" and pubmed["pointer"] == "/result/" + pmid
            and pubmed["typed_doi"] is None and med["reported_doi"] is None,
            "Different primary source, native identifier or article role")
    require(serial["control_pmid"] != pmid and serial["applies_to"] == "journal identity only"
            and serial["nlm_journal_id"] == pubmed["nlm_journal_id"] and serial["print_issn"] == pubmed["print_issn"]
            and serial["electronic_issn"] in cr["issn"], "Serial control differs from the adjudicated article")
    return dict(pmid=pmid, doi=doi, spelling=cr["doi"], nlm_id=pubmed["nlm_journal_id"], role=role["source_role"],
                pubmed_sha256=pubmed["member_sha256"], crossref_sha256=cr["member_sha256"],
                openalex_sha256=oa["member_sha256"], openalex_work="https://openalex.org/" + oa["work_id"],
                positions={p["pointer"]: p for p in role["native_items"]},
                native_file=(native["filename"], native["sha256"]))


def check_native(inventory, decision, pointer):
    position = decision["positions"][pointer]
    n = position["frozen_inventory_row"]
    require(type(n) is int and 0 <= n < len(inventory), "Invalid frozen native citation index")
    source = inventory[n]
    require(source["item"] == pointer and source["pmids"] == [decision["pmid"]]
            and source["pmid_fields"] == {"Pubmed-ID": decision["pmid"]}
            and source["source_role"] == "bibliography" and source["bacdive_id"] == position["bacdive_id"]
            and source["doi_tokens_elsewhere_on_this_item"] == [], "Different native source item")


def extend_item(row, decision, pointer, receipt_sha):
    base = row["record_pointer"]
    require(row["item_pointer"] == pointer and re.fullmatch(r"/(?:0|[1-9][0-9]*)", base)
            and re.fullmatch(base + r"/External links/literature(?:/(?:0|[1-9][0-9]*))?", pointer)
            and row["native_role"] == "bibliography" and row["pmid"] == decision["pmid"],
            "Native item or PMID owner differs")
    require(row["med_status"] == "med_without_reported_doi" and row["pubmed_status"] == "no_typed_doi"
            and row["pubmed_response_sha256"] == decision["pubmed_sha256"]
            and row["evidence_sha256"] == decision["crossref_sha256"]
            and row["openalex_page_sha256"] == decision["openalex_sha256"]
            and row["openalex_work"] == decision["openalex_work"]
            and row["openalex_status"] == "same_work_doi" and row["openalex_candidate_doi"] == decision["doi"]
            and row["disposition"] == "unresolved_bibliographic_discrepancy" and not row["v7_confirmed_doi"],
            "Source response, prior candidate or prior disposition differs")
    return [*row.values(), decision["role"], decision["spelling"], decision["nlm_id"], receipt_sha, decision["doi"]]


def new_work(decision, count, catalog):
    doi, uid = decision["doi"], decision["pmid"]
    require(catalog.isdisjoint({"doi:" + doi, "pmid:" + uid}), "A catalogue match requires a payload check")
    values = dict.fromkeys(V7_WORK, "")
    values.update(doi=doi, membership="outside_v7", m1_held="0", m1_body="0", m1_abstract="0",
                  m5_held="NA", m5_body="NA", m5_abstract="NA")
    for col in V7_WORK:
        if col.endswith(("_items", "_mentions")):
            values[col] = "0"
        if col.endswith("source_routes"):
            values[col] = "outside_v7"
    return [*values.values(), ROUTE, uid, str(count)]


def project(root, out, phase, receipt, receipt_sha):
    decision = source_decision(checked_file(receipt, receipt_sha))
    old_w = gzip.decompress(checked(root, PRIOR["works"]))
    old_i = gzip.decompress(checked(root, PRIOR["items"]))
    summary = json.loads(checked(root, PRIOR["summary"]))
    prior = {r["doi"]: r for r in rows_of(old_w)}
    items = rows_of(old_i)
    require(tuple(next(iter(prior.values()))) == V7_WORK and len(prior) == summary["distinct_doi_keys"]
            and list(prior) == sorted(prior) and decision["doi"] not in prior
            and len({r["item_pointer"] for r in items}) == len(items) == summary["sidecar_items"], "v7 coverage differs")
    status, cat = (json.loads(checked(root, V7_INPUTS[k])) for k in ("m1_status", "m1_catalog"))
    require(status["node"] == "m1" and status["status"] == "ok" and status["network_used"] is False
            and status["catalog_records"] == len(cat), "Catalogue observation differs")
    catalog = {i.casefold() for r in cat.values() for i in r["identifiers"]}
    inventory = json.loads(gzip.decompress(checked(root, decision["native_file"])))["rows"]
    pointers = list(decision["positions"])
    hits = {r["item_pointer"]: r for r in items if r["pmid"] == decision["pmid"]}
    require(len(pointers) == len(hits) == 2 and set(pointers) == set(hits), "Reviewed item owners differ")

    first = pointers[0]
    check_native(inventory, decision, first)
    ih = [*items[0], *ITEM]
    control_item = extend_item(hits[first], decision, first, receipt_sha)
    control_work = new_work(decision, 1, catalog)
    controls = {"pilot-item.tsv.gz": gzip_bytes(as_tsv(ih, [control_item])),
                "pilot-work.tsv.gz": gzip_bytes(as_tsv(WORK, [control_work]))}
    if phase == "pilot":
        for name, data in controls.items():
            publish(out / name, data, allow_identical=True)
        return
    require(all((out / name).read_bytes() == data for name, data in controls.items()), "Persisted control differs")
    for pointer in pointers[1:]:
        check_native(inventory, decision, pointer)
    changes = {p: extend_item(hits[p], decision, p, receipt_sha) for p in pointers}
    irows = [changes[r["item_pointer"]] if r["item_pointer"] in changes else
             [*r.values(), *([""] * (len(ITEM) - 1)), r["v7_confirmed_doi"]] for r in items]
    new = new_work(decision, len(changes), catalog)
    keys = sorted(prior.keys() | {decision["doi"]})
    wrows = [new if k == decision["doi"] else [*prior[k].values(), prior[k]["v7_source_routes"], "", "0"] for k in keys]
    wt, it = as_tsv(WORK, wrows), as_tsv(ih, irows)
    require(restore(wt, V7_WORK, prior) == old_w and restore(it, list(items[0])) == old_i
            and changes[first] == control_item and control_work[:-1] == new[:-1],
            "Control or v7 table reconstruction differs")
    increment = sum(bool(r[-1]) for r in irows) - sum(bool(r["v7_confirmed_doi"]) for r in items)
    require(increment == len(changes), "Nonincremental change in confirmed items")
    total = summary["attributed_pmid_only_items"] + increment
    result = dict(doi=decision["doi"], pmid=decision["pmid"], control_item=first,
                  bibliography_items=pointers, source_receipt_sha256=receipt_sha, added_work_keys=1,
                  distinct_doi_keys=len(keys), attributed_pmid_only_items=total, added_native_items=increment,
                  unresolved_pmid_only_items=summary["native_pmid_only_items"] - total,
                  native_pmid_only_items=summary["native_pmid_only_items"], source_route=ROUTE,
                  literal_keys=summary["literal_keys"], external_only_keys=summary["external_only_keys"] + 1,
                  external_keys_including_literal_overlap=summary["external_keys_including_literal_overlap"] + 1,
                  m1_catalog_records=len(cat), m1_catalog_utc=[checked(root, V7_INPUTS[k]).decode().strip()
                                                            for k in ("m1_started", "m1_finished")],
                  m5_work_holdings="unmeasured", v7_work_stream_sha256=digest(old_w), v7_item_stream_sha256=digest(old_i),
                  v7_inputs=PRIOR)
    for name, data in {"doi-lookup-v8.tsv.gz": gzip_bytes(wt), "item-attributions-v8.tsv.gz": gzip_bytes(it),
                       "readback.json": (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()}.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--receipt", type=Path, required=True)
    cli.add_argument("--receipt-sha256", required=True)
    args = cli.parse_args()
    project(args.root, args.out, args.phase, args.receipt, args.receipt_sha256)
