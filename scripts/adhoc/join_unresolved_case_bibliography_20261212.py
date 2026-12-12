"""Join unresolved native bibliography items to authenticated case records (EdgeMech #321, 2026-12-12).

Inputs are a private manifest, exact census, ordinary reports and three frozen
bibliographic projections. Write an immutable control or full JSON into an
existing private directory. A shared raw record is the only evidential claim.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from join_portable_doi_census_20261211 import case_records, checked_source, tsv_rows
from verify_bacdive_med_completeness_20261210 import checked_file, require

IDENTITY = ("ordinal", "occurrence_id", "row_sha256")
ROLES = ("authored", "authored_and_historical", "historical_only", "reported_only")
ITEM = re.compile(r"(/(?:0|[1-9][0-9]*))/External links/literature(?:/(?:0|[1-9][0-9]*))?")


def selections(sidecar, registry, plan, column):
    """Check the unresolved set by individual PMID, item and original source page."""
    rows = {}
    by_record = defaultdict(list)
    by_pmid = defaultdict(set)
    pages = {}
    for row in tsv_rows(sidecar):
        if row[column]:
            continue
        item, pmid = row["item_pointer"], row["pmid"]
        match = ITEM.fullmatch(item)
        require(match and match[1] == row["record_pointer"] and row["native_role"] == "bibliography"
                and re.fullmatch(r"[1-9][0-9]*", pmid) and item not in rows, "Invalid native item")
        require(pages.setdefault(pmid, row["pubmed_response_sha256"]) == row["pubmed_response_sha256"],
                "Inconsistent PubMed source page")
        rows[item] = pmid
        by_record[match[1]].append(item)
        by_pmid[pmid].add(item)

    prior = registry["by_pmid"]
    require(registry["item_doi_column"] == column and by_pmid.keys() == prior.keys(), "Registry cohort differs")
    titles = set()
    for pmid, data in prior.items():
        require(sorted(by_pmid[pmid]) == sorted(data["native_items"])
                and pages[pmid] == data["pubmed_response_sha256"], "Registry item membership differs")
        if any("same_title" in lead["matches"] for lead in data["registry_leads"]):
            titles.add(pmid)
    planned = set()
    for row in plan["rows"]:
        pmid = row["pmid"]
        require(pmid in by_pmid and pmid not in planned and pmid not in titles, "Invalid recurrent plan member")
        items = row["native_items"]
        require(sorted(by_pmid[pmid]) == sorted(item["item_pointer"] for item in items)
                and len(items) > 1 and all(item["pmid"] == pmid and item["source_role"] == "bibliography"
                and ITEM.fullmatch(item["item_pointer"])[1] == item["raw_record_pointer"] for item in items),
                "Recurrent plan differs from native items")
        planned.add(pmid)
    counts = {"works": len(by_pmid), "items": len(rows), "title_works": len(titles), "recurrent_works": len(planned)}
    return rows, by_record, titles, planned, counts


def census(cases, physical):
    exact = {}
    for ordinal, urn, sha, role in csv.reader(io.StringIO(physical.decode()), delimiter="\t"):
        n = int(ordinal)
        require(n not in exact and role in ROLES, "Invalid physical census identity or role")
        exact[n] = (urn, sha, role)
    index = {row["ordinal"]: row for row in cases}
    require(len(index) == len(cases) and index.keys() == exact.keys(), "Census membership differs")
    for n, entry in index.items():
        require(type(n) is int and (entry["occurrence_id"], entry["row_sha256"], entry["census_role"]) == exact[n],
                "Census triple or role differs")
    return index


def native_records(native, selected):
    raw_pin = native["inputs"]["raw"]
    require(re.fullmatch(r"[0-9a-f]{64}", raw_pin), "Invalid raw snapshot digest")
    wanted = selected[0]
    matched, record_ids = set(), {}
    for row in native["rows"]:
        item = row["item_pointer"]
        if item not in wanted:
            continue
        record, rid = row["raw_record_pointer"], row["bacdive_id"]
        require(row["source_role"] == "bibliography" and row["pmid"] == wanted[item]
                and ITEM.fullmatch(item)[1] == record and type(rid) is int and rid > 0
                and record_ids.setdefault(record, rid) == rid and item not in matched,
                "Different native source item")
        matched.add(item)
    require(matched == wanted.keys(), "Missing native source items")
    return raw_pin, record_ids


def join(root, entries, selected, native, compact_sources):
    rows, by_record, titles, planned, _ = selected
    witnesses = []
    seen_records = set()
    for entry in entries:
        report = json.loads(checked_source(root, (entry["report_path"], entry["report_sha256"])))
        require(type(report["ordinal"]) is int and all(entry[k] == report[k] for k in IDENTITY),
                "Case report refers to another original")
        records = case_records(report)
        ordinary = report
        if "strains" not in report:
            source = compact_sources[str(entry["ordinal"])]
            require(report["receipt_sha256"]["occurrence"] == source[1], "Compact source receipt differs")
            ordinary = json.loads(checked_source(root, source))
            if "strains" not in ordinary:
                release = ordinary["release"]
                require(type(release["ordinal"]) is int and all(release[k] == entry[k] for k in IDENTITY)
                        and not records and not report["raw_mentions"] and not report["field_bindings"]
                        and all(pairs == [] for pairs in release["registered_bacdive_med_pairs"].values()),
                        "Compact source without a raw snapshot cannot contribute a record")
                continue
            require(type(ordinary["ordinal"]) is int and all(ordinary[k] == entry[k] for k in IDENTITY)
                    and records <= case_records(ordinary), "Compact evidence exceeds its source")
        require(ordinary["raw_bacdive_sha256"] == native[0], "Different raw BacDive snapshot")
        for strain in ordinary["strains"]:
            for rec in strain["records"]:
                ptr = rec["record_pointer"]
                if ptr in records and ptr in native[1]:
                    require(type(strain["bacdive_id"]) is int and strain["bacdive_id"] == native[1][ptr],
                            "Different BacDive record identity")
        require(all(re.fullmatch(r"/(?:0|[1-9][0-9]*)", key) for key in records), "Invalid raw record pointer")
        seen_records.update(records)
        case = {k: entry[k] for k in (*IDENTITY, "census_role", "report_path", "report_sha256")}
        for record in sorted(records):
            for item in sorted(by_record.get(record, [])):
                pmid = rows[item]
                witnesses.append({**case, "record_pointer": record, "item_pointer": item, "pmid": pmid,
                                  "prior_title_match": pmid in titles, "recurrent_plan": pmid in planned})
    return {"checked_case_reports": len(entries), "case_record_pointers": len(seen_records), "witnesses": witnesses}


def counts(rows):
    return {"ordinals": len({r["ordinal"] for r in rows}), "records": len({r["record_pointer"] for r in rows}),
            "works": len({r["pmid"] for r in rows}), "items": len({r["item_pointer"] for r in rows}),
            "case_item_pairs": len(rows)}


def run(root, config, pin, out, phase):
    def read(key):
        return checked_source(root, config["inputs"][key])

    selected = selections(read("items"), json.loads(read("registry")), json.loads(read("plan")), config["doi_column"])
    require(encoded(selected[-1]) == encoded(config["expected_selection"]), "Unresolved selection size differs")
    entries = census(json.loads(read("cases"))["originals"], read("physical"))
    require(type(config["case_count"]) is int and len(entries) == config["case_count"], "Wrong case population")
    control = config["control"]
    require(type(control["ordinal"]) is int, "Invalid control ordinal")
    native = native_records(json.loads(gzip.decompress(read("native"))), selected)
    compact_sources = config["compact_sources"]
    pilot_result = join(root, [entries[control["ordinal"]]], selected, native, compact_sources)
    require(any(r["pmid"] == control["pmid"] and r["item_pointer"] == control["item_pointer"]
                for r in pilot_result["witnesses"]), "Missing designated native control item")
    pilot = {"phase": "pilot", "manifest_sha256": pin, "raw_bacdive_sha256": native[0],
             "selection": selected[-1], **pilot_result}
    if phase == "pilot":
        return publish(out / "pilot.json", encoded(pilot), allow_identical=True)
    require((out / "pilot.json").read_bytes() == encoded(pilot), "Saved positive pilot differs")
    result = join(root, list(entries.values()), selected, native, compact_sources)
    witnesses = result["witnesses"]
    require([r for r in witnesses if r["ordinal"] == control["ordinal"]] == pilot_result["witnesses"],
            "Control changed during full case read")
    by_group = {role: counts([r for r in witnesses if r["census_role"] == role]) for role in ROLES}
    subsets = {key: counts([r for r in witnesses if r[key]]) for key in ("prior_title_match", "recurrent_plan")}
    full = {"phase": "full", "manifest_sha256": pin, "raw_bacdive_sha256": native[0],
            "selection": selected[-1], **result,
            "all_matches": counts(witnesses), "by_census_role": by_group, "prior_cohorts": subsets}
    publish(out / "full.json", encoded(full), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.root, json.loads(checked_file(args.manifest, args.sha256)), args.sha256, args.out, args.phase)
