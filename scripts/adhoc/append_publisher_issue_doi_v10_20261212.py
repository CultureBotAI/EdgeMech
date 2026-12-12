"""Append a publisher-corroborated article identity to the two frozen v9 bibliographic tables.

The one-work pilot uses a single actual native bibliography position. Replay
the saved control before publishing the group of four source-owned positions.
"""

import argparse
import gzip
import json
from pathlib import Path

from append_annales_v9_20261212 import WORK as V9_WORK
from append_cnki_journal_attributions_20261211 import restore
from append_corroborated_openalex_dois_20261211 import rows_of
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import digest, require

PMID = "16335227"
DOI = "10.37527/2005.55.2.009"
POINTERS = ("/5080/External links/literature/3", "/12588/External links/literature/30",
            "/14416/External links/literature/171", "/60524/External links/literature/2")
V9 = "portable-annales-v9-20261212/"
SOURCE_DIR = "alan-estrada-16335227-citation-20261212/"
SOURCES = {
    "works": (V9 + "doi-lookup-v9.tsv.gz", "5d32fddf75d6bf0445515a7f4f00a8e0b027ed7231a9980fc3cb0aa875280c61"),
    "items": (V9 + "item-attributions-v9.tsv.gz",
              "3a52a81ccb475837e9547a5d2372269f836482669eee8b04b07975a779a05430"),
    "summary": (V9 + "readback.json", "51e3603bdbc0a8c72319d4faeaeeb47d513617e0f9941f46d7b8efd78898722c"),
    "literal": ("all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
                "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"),
    "registry_comparison": ("crossref-592-unresolved-comparison-20261212/final/dispositions.json",
                            "a5750fe3ee5505f899ba256b6661b05f4c45bb51adb11e36b0feab8be50fe366"),
    "journal_manifest": (SOURCE_DIR + "HANDOFF.sha256",
                         "912038c2cbf0aa913fde2a18cb45270727279baae541facfd0182614967713a2"),
    "decision": (SOURCE_DIR + "source-observation.json",
                 "0632d9ce7a23ea87021ef37ffed49712ef4bbd644c969c461c70d06b6cdb3b8c"),
    "m1_holdings": (SOURCE_DIR + "holdings/MEASUREMENTS.sha256",
                    "0d31b6a3af8a171a4d5ddd492b993ddbc30c330e71c336a542373965fe0153f4"),
}
ROUTE = "publisher_issue_archived_citation_pubmed"
ROLE = "externally_attributed_journal_article_doi"
WORK = (*V9_WORK, "v10_source_routes", "journal_issue_pmid", "journal_issue_bibliography_items",
        "journal_issue_source_sha256", "journal_issue_m1_holdings_utc")
ITEM = ("journal_issue_role", "journal_issue_registered_doi", "journal_issue_source_sha256",
        "journal_issue_crossref_response_sha256", "v10_confirmed_doi")


def validate_observation(note, native, cross):
    require(note["schema"] == "edgemech-bibliographic-identity-observation/v1"
            and note["disposition"] == "confirmed_external_bibliography_work_identity"
            and note["doi"] == DOI and note["pmid"] == PMID and note["native_role"] == "bibliography"
            and tuple(note["native_item_pointers"]) == POINTERS, "Different publication decision")
    pub, catalog, med, reg = (note[k] for k in ("publisher", "scielo", "pubmed", "crossref"))
    require(pub["doi"] == reg["doi"] == cross["doi"] == DOI and med["pmid"] == cross["pmid"] == PMID
            and med["typed_doi"] == [] and type(pub["year"]) is int and pub["year"] == 2005
            and med["date"] == catalog["date"] == "2005-06"
            and reg["issued"] == reg["published_online"] == "2026-08-05"
            and all(r["volume"] == "55" and r["issue"] == "2" for r in (pub, catalog, med, reg))
            and reg["pages"] == med["pages"] == catalog["pages"] == "167-171"
            and med["issn"] == catalog["print_issn"] == "0004-0622"
            and pub["byline"] == catalog["byline"] == reg["byline"] == ["Estrada", "Gamboa", "Chaves", "Arias"]
            and med["byline"] == ["Estrada", "Gamboa", "Arias", "Chaves"],
            "Source-owned citation coordinates or discrepancies differ")
    require(len(native) == 4 and {x["item"] for x in native} == set(POINTERS)
            and all(r["source_role"] == "bibliography" and r["pmids"] == [PMID]
                    and r["pmid_fields"] == {"Pubmed-ID": PMID} and r["doi_tokens_elsewhere_on_this_item"] == []
                    for r in native) and set(cross["native_item_pointers"]) == set(POINTERS),
            "Different raw citation ownership")
    feed = cross["native_source"]
    require(med["archive_member"] == feed["efetch_member"] and med["member_sha256"] == feed["efetch_sha256"]
            and type(med["article_zero_based"]) is int and med["article_zero_based"] == feed["efetch_record_index"]
            and cross["disposition"] == "candidate_primary_identity_unresolved"
            and any(p["query_pmid"] == PMID and p["sha256"] == reg["member_sha256"]
                    and p["member"] == reg["archive_member"] and p["json_pointer"] == reg["response_pointer"]
                    for p in cross["registered_work_positions"]), "Earlier source position differs")


def approved_evidence(root):
    manifest = checked(root, SOURCES["journal_manifest"]).decode().splitlines()
    members = {name: checked(root, (SOURCE_DIR + name, sha))
               for sha, name in (line.split("  ", 1) for line in manifest)}
    raw = checked(root, SOURCES["decision"])
    require(len(manifest) == len(members) == 6 and members["source-observation.json"] == raw,
            "Different source handoff")
    native = json.loads(members["native-items.json"])
    note = json.loads(raw)
    pairs = [r for r in json.loads(checked(root, SOURCES["registry_comparison"]))["rows"] if r["pmid"] == PMID]
    require(len(pairs) == 1, "Expected one checked registration")
    validate_observation(note, native, pairs[0])
    return note, digest(raw), pairs[0]


def chosen_rows(items, summary_sha):
    rows = {r["item_pointer"]: r for r in items if r["pmid"] == PMID}
    require(len(rows) == 4 and set(rows) == set(POINTERS), "Different set of native bibliography owners")
    for ptr, r in rows.items():
        require(r["record_pointer"] == "/" + ptr.split("/")[1] and r["native_role"] == "bibliography"
                and r["pubmed_response_sha256"] == summary_sha and not r["v9_confirmed_doi"]
                and r["pubmed_status"] == "no_typed_doi" and r["med_status"] == "med_without_reported_doi"
                and r["openalex_status"] == "no_doi" and r["disposition"] == "no_doi",
                "Different native ownership or prior evidence")
    return rows


def checked_holdings(root):
    manifest = checked(root, SOURCES["m1_holdings"]).decode().splitlines()
    m = {name: checked(root, (SOURCE_DIR + "holdings/" + name, sha))
         for sha, name in (line.split("  ", 1) for line in manifest)}
    target = json.loads(m["target.json"])
    ctl = json.loads(m["positive.json"])
    require(target == {"doi": DOI, "pmid": PMID, "exact_doi_records": [], "exact_pmid_records": []}
            and json.loads(m["status.json"])["network_used"] is False
            and ctl["catalog_records"] == 667 and ctl["catalog_sha256"] == digest(m["catalog.json"])
            and ctl["result"]["same_record_both"] is True and ctl["result"]["verified_body"] is True
            and ctl["result"]["records"][0]["size_bytes"] == 141076, "M1 holdings control differs")
    return m["finished.utc"].decode().strip()


def new_work(receipt, m1_utc):
    row = dict.fromkeys(V9_WORK, "")
    for col in V9_WORK:
        if col.endswith(("_items", "_mentions")):
            row[col] = "0"
        if col.endswith("source_routes"):
            row[col] = "outside_v9"
    row.update(doi=DOI, membership="outside_v9", m1_held="0", m1_body="0", m1_abstract="0",
               m5_held="NA", m5_body="NA", m5_abstract="NA")
    return [*row.values(), ROUTE, PMID, "4", receipt, m1_utc]


def project(root, out, phase):
    require(phase in {"pilot", "full"}, "Unknown phase")
    decision, receipt, cross = approved_evidence(root)
    m1_utc = checked_holdings(root)
    v9works = gzip.decompress(checked(root, SOURCES["works"]))
    v9items = gzip.decompress(checked(root, SOURCES["items"]))
    summary = json.loads(checked(root, SOURCES["summary"]))
    works = rows_of(v9works)
    items = rows_of(v9items)
    roster = gzip.decompress(checked(root, SOURCES["literal"])).decode().splitlines()
    keys = {r["doi"]: r for r in works}
    require(len(roster) == len(set(roster)) == summary["literal_keys"] == 84671
            and DOI not in {k.casefold() for k in roster} and DOI not in keys
            and len(keys) == len(works) == summary["distinct_doi_keys"] == 85132
            and list(keys) == sorted(keys) and tuple(works[0]) == V9_WORK,
            "Different literal or predecessor work membership")
    prior_confirmed = sum(bool(r["v9_confirmed_doi"]) for r in items)
    require(len(items) == len({r["item_pointer"] for r in items}) == 1321
            and summary["native_pmid_only_items"] == 1827
            and len(items) - prior_confirmed == summary["unresolved_pmid_only_items"],
            "Different native item table")
    selected = chosen_rows(items, cross["native_source"]["esummary_sha256"])
    ih = tuple(items[0])
    item_header = (*ih, *ITEM)
    added = new_work(receipt, m1_utc)
    def bind(r):
        return [*r.values(), ROLE, DOI, receipt, cross["registered_work_positions"][0]["sha256"], DOI]
    control = {
        "pilot-work.tsv.gz": gzip_bytes(as_tsv(WORK, [added])),
        "pilot-item.tsv.gz": gzip_bytes(as_tsv(item_header, [bind(selected[POINTERS[0]])])),
    }
    if phase == "pilot":
        for n, data in control.items():
            publish(out / n, data, allow_identical=True)
        return
    require(all((out / n).read_bytes() == data for n, data in control.items()), "Persisted pilot differs")
    work_table = as_tsv(WORK, (
        added if k == DOI else [*keys[k].values(), keys[k]["v9_source_routes"], "", "0", "", ""]
        for k in sorted(keys.keys() | {DOI})))
    item_table = as_tsv(item_header, (
        bind(r) if r["item_pointer"] in selected else [*r.values(), "", "", "", "", r["v9_confirmed_doi"]]
        for r in items))
    require(restore(work_table, V9_WORK, keys) == v9works and restore(item_table, ih) == v9items,
            "Previous streams did not restore byte for byte")
    confirmed = sum(bool(r["v10_confirmed_doi"]) for r in rows_of(item_table))
    require(confirmed == prior_confirmed + 4
            and len(items) - confirmed == summary["unresolved_pmid_only_items"] - 4,
            "Assigned and unresolved totals differ")
    result = {
        "source_route": ROUTE, "pmid": PMID, "doi": DOI, "control_pointer": POINTERS[0],
        "source_sha256": receipt, "source_inputs": SOURCES, "attribution": decision,
        "assigned_bibliography": [{"native_pointer": ptr, "record_pointer": selected[ptr]["record_pointer"],
                                   "pmid": PMID, "doi": DOI} for ptr in POINTERS],
        "v9_work_stream_sha256": digest(v9works), "v9_item_stream_sha256": digest(v9items),
        "literal_keys": len(roster), "added_work_keys": 1, "added_native_items": 4,
        "added_literal_key_overlap": 0, "added_v9_key_overlap": 0, "distinct_doi_keys": len(keys) + 1,
        "native_pmid_only_items": summary["native_pmid_only_items"],
        "attributed_pmid_only_items": summary["attributed_pmid_only_items"] + confirmed - prior_confirmed,
        "item_table_positions": len(items), "assigned_in_item_table": confirmed,
        "unresolved_pmid_only_items": len(items) - confirmed,
        "external_only_keys": summary["external_only_keys"] + 1,
        "external_keys_including_literal_overlap": summary["external_keys_including_literal_overlap"] + 1,
        "new_work_m1_holdings": {"measured_utc": m1_utc, "exact_doi_records": 0, "exact_pmid_records": 0,
                                 "measurement_sha256": SOURCES["m1_holdings"][1]},
        "new_work_m5_holdings": "unmeasured",
    }
    for name, data in {"doi-lookup-v10.tsv.gz": gzip_bytes(work_table),
                       "item-attributions-v10.tsv.gz": gzip_bytes(item_table),
                       "readback.json": (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()}.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    project(args.root, args.out, args.phase)

