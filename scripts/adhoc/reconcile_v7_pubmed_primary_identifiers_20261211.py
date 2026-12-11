"""Reconcile the private v7 citation worklist with the dated primary PubMed DOI projection.

EdgeMech #321, 2026-12-11. Compare the saved native record/item pointers, PMID
and source roles. Save the matched source-page locators and remaining v7 rows.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from append_corroborated_openalex_dois_20261211 import rows_of
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import require

V7 = "portable-cnki-journal-doi-20261211/"
REPORT = "pubmed-996-primary-article-identifiers-20261211/"
PLAN = "residual-996-pubmed-xml-plan-20261211/"
INPUTS = {
    "v7_items": (V7 + "item-attributions-v7.tsv.gz", "c11eabb08527e4c3b8e47e243cfd976f5ae4d81e24a122a1628673aa0c0b25b4"),
    "v7_summary": (V7 + "readback.json", "db75b1191fa6d9df52f5162a6800c308ee5f3e299d5b1c4440ae63f948150dd3"),
    "result": (REPORT + "full.json", "f406a9dbd147527832d6b7663b777006bd200928f94ce026ccc152ff71924244"),
    "pilot": (REPORT + "pilot.json", "74956c2fd39c3dab097c19ae52c7d8abdfae34b2f84775e9ccbef00965f6cb01"),
    "native": (PLAN + "native-items.tsv", "4ad9abee98fe2bd438fbfc2423e78f2805b016d51c390736f463f917f6370bef"),
    "pmids": (PLAN + "pmids.txt", "c2ee461b5f91e4b763bfa945eb25129391f98adc4010ff33f1fcb89db040b8c3"),
    "archive": (REPORT + "pubmed-996-efetch.zip", "e573924457d3f5365148c7522f7a575a649c8a3a8ecd27a101a496b215e609b1"),
}
IDENTITY = ("pmid", "record_pointer", "item_pointer", "native_role")
MATCH_COLUMNS = (*IDENTITY, "openalex_status", "v7_confirmed_doi", "efetch_status",
                 "response_sha256", "pubmed_article_index", "source_observed_utc")
CONTROL = "18652"
EMPTY = "no_primary_doi_in_either_field"


def join_one(native, item, record, page):
    uid = native["pmid"]
    require(all(native[k] == item[k] for k in IDENTITY)
            and native["native_role"] == "bibliography" and native["openalex_status"] == item["openalex_status"]
            and native["item_pointer"] in record["native_items"], "Native record, item, PMID, status or role differs")
    require(record["status"] == EMPTY and all(record[k] == [] for k in ("article_elocation", "article_id_list", "normalized_keys"))
            and record["response_sha256"] == page["sha256"] and uid in page["requested"]
            and type(record["article_index"]) is int and 0 <= record["article_index"] < len(page["requested"]),
            "Primary DOI projection or cited source page differs")
    return [*(item[k] for k in IDENTITY), item["openalex_status"], item["v7_confirmed_doi"], record["status"],
            record["response_sha256"], record["article_index"], page["observed_utc"]]


def disposition(row):
    if row["registered_object_role"]:
        return "/".join([row["registry_agency"], row["registered_object_role"], row["indexed_work_identity"]])
    if row["medra_disposition"]:
        return "medra/" + row["medra_disposition"]
    return "/".join([row["disposition"], row["v4_role"]])


def reconcile(root, out, phase):
    def blob(key):
        return checked(root, INPUTS[key])

    items = rows_of(gzip.decompress(blob("v7_items")))
    v7 = {r["item_pointer"]: r for r in items}
    native = rows_of(blob("native"))
    report = json.loads(blob("result"))
    sources = report["by_pmid"]
    source_pilot = json.loads(blob("pilot"))
    require(report["items_sha256"] == INPUTS["native"][1] and report["pmids_sha256"] == INPUTS["pmids"][1]
            and report["archive_sha256"] == INPUTS["archive"][1], "Unbound native input or source archive")
    pmids = blob("pmids").decode().splitlines()
    require(pmids[0] == source_pilot["pmid"] == native[0]["pmid"] == CONTROL
            and source_pilot["native_items"] == [native[0]["item_pointer"]] and report["pages"][0] == source_pilot["receipt"]
            and sources[CONTROL] == {**source_pilot["row"], "native_items": source_pilot["native_items"],
                                      "response_sha256": source_pilot["receipt"]["sha256"]}, "Original PubMed pilot differs")
    control = join_one(native[0], v7[native[0]["item_pointer"]], sources[CONTROL], source_pilot["receipt"])
    pilot = as_tsv(MATCH_COLUMNS, [control])
    if phase == "pilot":
        publish(out / "pilot.tsv", pilot, allow_identical=True)
        return
    require((out / "pilot.tsv").read_bytes() == pilot, "Earlier one-item comparison differs")
    blob("archive")
    by_uid, pages = defaultdict(list), {}
    for r in native:
        by_uid[r["pmid"]].append(r["item_pointer"])
    for page in report["pages"]:
        for uid in page["requested"]:
            require(uid not in pages, "Repeated PubMed page membership")
            pages[uid] = page
    planned = {r["item_pointer"] for r in native}
    require(len(planned) == len(native) == 1208 and len(v7) == len(items) == 1321 and
            len(pmids) == len(set(pmids)) == 996 and set(pmids) == by_uid.keys() == sources.keys() == pages.keys()
            and all(sorted(group) == sorted(sources[uid]["native_items"]) for uid, group in by_uid.items()),
            "Native pointer, source membership or cohort size differs")
    matched = [join_one(r, v7[r["item_pointer"]], sources[r["pmid"]], pages[r["pmid"]]) for r in native]
    assigned = [r for r in native if v7[r["item_pointer"]]["v7_confirmed_doi"]]
    unresolved = [r for r in items if not r["v7_confirmed_doi"]]
    residual = [r for r in unresolved if r["item_pointer"] not in planned]
    prior = json.loads(blob("v7_summary"))
    require(len(unresolved) == prior["unresolved_pmid_only_items"]
            and len(matched) - len(assigned) + len(residual) == len(unresolved)
            and control == matched[0], "Incorrect reconciliation totals")
    remaining_pmids = {r["pmid"] for r in residual}
    by_status = Counter(disposition(r) for r in residual)
    pmids_by_status = Counter(key for key, uid in {(disposition(r), r["pmid"]) for r in residual})
    counts = dict(inputs=INPUTS, unresolved_v7_items=len(unresolved), unresolved_v7_pmids=len({r["pmid"] for r in unresolved}),
                  checked_items=len(matched), checked_pmids=len(pages), checked_unresolved=len(matched) - len(assigned),
                  checked_assigned=[{**r, "confirmed_doi": v7[r["item_pointer"]]["v7_confirmed_doi"]} for r in assigned],
                  remaining_items=len(residual), remaining_pmids=len(remaining_pmids),
                  remaining_also_checked_pmids=sorted(remaining_pmids & pages.keys()), remaining_items_by_disposition=by_status,
                  remaining_pmids_by_disposition=pmids_by_status)
    worklist = as_tsv([*items[0], "residual_disposition"], ([*r.values(), disposition(r)] for r in residual))
    outputs = {"checked-items.tsv.gz": gzip_bytes(as_tsv(MATCH_COLUMNS, matched)), "remaining-items.tsv": worklist,
               "summary.json": (json.dumps(counts, indent=2, sort_keys=True) + "\n").encode()}
    for name, raw in outputs.items():
        publish(out / name, raw, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    reconcile(args.root, args.out, args.phase)
