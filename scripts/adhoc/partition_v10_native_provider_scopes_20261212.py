"""Partition frozen unresolved bibliography positions by retained provider evidence, 2026-12-12.

Inputs are locally deposited responses, source manifests, and the v10 native roster.
Outputs give exact-position source status and counts. All work identities are inherited.
"""
import argparse
import csv
import gzip
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from extend_case_bibliography_actual_pages_20261212 import checked_page
from join_portable_doi_census_20261211 import checked_source
from reconcile_case_bibliography_search_coverage_20261212 import key
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

CONTROL = "9345789"
LANES = ("pii", "pmc", "recurrent", "pubmed")
NONE = "outside_retained_scope"
PINS = "100efc8502fff43ae2c971138689b337471e91e8c8797f4b2315342ba7019db0"


def native(index, pointer, pmid, value):
    record = pointer.split("/External links/literature", 1)[0]
    triple = key(record, pointer, pmid)
    require(triple not in index, "Repeated native item within a source")
    index[triple] = value


def crossref(report, archive, pilot):
    manifest = archive.read("manifest.json")
    require(digest(manifest) == report["source_manifest_sha256"], "Different Crossref source manifest")
    pages = json.loads(manifest)["pages"]
    receipts = {p["requested_pmid"]: p for p in pages}
    require(len(archive.namelist()) == len(set(archive.namelist())) == 1 + len(pages) and
            len(receipts) == len(pages) == len(report["rows"]) and set(receipts) == {r["pmid"] for r in report["rows"]},
            "Different Crossref query set")
    out = {}
    for r in report["rows"]:
        uid = r["pmid"]
        if pilot and uid != CONTROL:
            continue
        page = checked_page(r, (archive, receipts))
        extra = dict(returned=page["returned_registrations"], short_by=page["missing_from_expected_first_page"])
        for i in r["native_items"]:
            require(i["pmid"] == uid and i["source_role"] == "bibliography" and
                    key(i["raw_record_pointer"], i["item_pointer"], uid), "Different native Crossref identity")
            native(out, i["item_pointer"], uid, dict(state=r["state"], sha256=page["sha256"], **extra))
    return out


def pmc(report, archive, pilot):
    recs = json.loads(archive.read("manifest.json"))["records"]
    receipts = {r["pmid"]: r for r in recs}
    require(len(receipts) == len(recs) == report["works"] == 64 and receipts.keys() == report["results"].keys(),
            "Different PMC work scope")
    out = {}
    for uid, r in report["results"].items():
        if pilot and uid != CONTROL:
            continue
        p = receipts[uid]
        member = f"responses/{uid}.xml"
        require(uid == r["pmid"] and p["pmcid"] == r["pmcid"] and p["member"] == member and
                archive.namelist().count(member) == 1, "Different PMC front identity")
        raw = archive.read(member)
        require(digest(raw) == p["sha256"] == r["xml_sha256"] and len(raw) == p["bytes"] and
                p["doi_status"] == r["doi_status"] and p["direct_article_doi_literals"] == r["article_id_dois"],
                "Different PMC report/front")
        for ptr in r["native_items"]:
            native(out, ptr, uid, dict(state=r["doi_status"], sha256=r["xml_sha256"]))
    return out


def pubmed(report, archive, pilot):
    out, requested = {}, {}
    for n, page in enumerate(report["pages"]):
        ids = page["requested"]
        if pilot and CONTROL not in ids:
            continue
        member = f"responses/page-{n:02d}.xml"
        require(archive.namelist().count(member) == 1, "Missing PubMed response")
        raw = archive.read(member)
        require(digest(raw) == page["sha256"] and len(raw) == page["bytes"], "Different PubMed response")
        for uid in ids:
            require(uid not in requested, "Repeated PubMed request")
            requested[uid] = page["sha256"]
    if not pilot:
        require(requested.keys() == report["by_pmid"].keys() and len(requested) == 996, "Different PubMed scope")
    for uid, r in report["by_pmid"].items():
        if pilot and uid != CONTROL:
            continue
        require(r["response_sha256"] == requested[uid] and r["status"] == "no_primary_doi_in_either_field"
                and r["normalized_keys"] == [], "Different PubMed primary-identifier evidence")
        for ptr in r["native_items"]:
            native(out, ptr, uid, dict(state=r["status"], sha256=requested[uid]))
    return out


def project(root, inputs, pilot):
    def read(name):
        return checked_source(root, inputs[name])

    roster = list(csv.DictReader(io.StringIO(gzip.decompress(read("v10")).decode()), delimiter="\t"))
    identities = {key(r["record_pointer"], r["item_pointer"], r["pmid"]): r for r in roster}
    unresolved = {k for k, r in identities.items() if not r["v10_confirmed_doi"]}
    require(len(identities) == len(roster) == 1321 and len(unresolved) == 1223 and
            all(r["native_role"] == "bibliography" for r in roster), "Different frozen native population")
    target = {k for k in unresolved if k[2] == CONTROL} if pilot else unresolved
    if pilot:
        require(len(target) == 6, "Missing native control positions")
    indices = {}
    for lane in LANES:
        raw = read(lane + "_archive")
        report = json.loads(read(lane + "_report"))
        if lane != "pmc":
            require(digest(raw) == report["archive_sha256"], "Different source archive")
        verify = {"pmc": pmc, "pubmed": pubmed}.get(lane, crossref)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            indices[lane] = verify(report, archive, pilot)
        require(indices[lane].keys() <= identities.keys(), "Unrecognised source/native identity")
    rows = []
    for record, pointer, uid in sorted(target):
        row = dict(record_pointer=record, item_pointer=pointer, pmid=uid)
        for lane in LANES:
            hit = indices[lane].get((record, pointer, uid))
            row[lane + "_state"] = hit["state"] if hit else NONE
            row[lane + "_response_sha256"] = hit["sha256"] if hit else ""
            if lane in {"pii", "recurrent"}:
                row[lane + "_returned"] = hit["returned"] if hit else ""
                row[lane + "_short_by"] = hit["short_by"] if hit else ""
        rows.append(row)
    return rows, {name: len(entries) for name, entries in indices.items()}


def tsv(rows):
    data = io.StringIO(newline="")
    writer = csv.DictWriter(data, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return data.getvalue().encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "inputs", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = p.parse_args()
    inputs = json.loads(checked_file(args.inputs, PINS))
    first, _ = project(args.root, inputs, True)
    require(all(r["recurrent_returned"] == 5 and r["recurrent_short_by"] == 0 and
                r["pubmed_state"] != NONE and r["pii_state"] == r["pmc_state"] == NONE for r in first),
            "Different saved control scope")
    if args.pilot:
        publish(args.out / "pilot.tsv", tsv(first), allow_identical=True)
        return
    require(args.verified_pilot.read_bytes() == tsv(first), "Saved native-position control differs")
    rows, observed = project(args.root, inputs, False)
    require([r for r in rows if r["pmid"] == CONTROL] == first, "Control differs after full join")
    partition = Counter(tuple(n for n in LANES[:3] if r[n + "_state"] != NONE) for r in rows)
    summary = {"native_items": len(rows), "distinct_pmids": len({r["pmid"] for r in rows}),
               "deposited_source_positions": observed,
               "represented_v10_positions": {n: sum(r[n + "_state"] != NONE for r in rows) for n in LANES},
               "three_source_partition": {"+".join(k) or "outside_all_three": v for k, v in sorted(partition.items())},
               "pubmed_only": sum(all(r[n + "_state"] == NONE for n in LANES[:3]) and r["pubmed_state"] != NONE for r in rows),
               "no_record_in_any_of_four": sum(all(r[n + "_state"] == NONE for n in LANES) for r in rows)}
    publish(args.out / "positions.tsv", tsv(rows), allow_identical=True)
    publish(args.out / "summary.json", encoded(summary), allow_identical=True)


if __name__ == "__main__":
    main()
