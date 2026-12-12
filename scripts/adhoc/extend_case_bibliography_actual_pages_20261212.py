"""Reconcile acquired metadata with a dated case-bibliography worklist.

EdgeMech #321, 2026-12-12. Input: pinned source manifests, case index and
source projections. Output: one verified control or a private worklist.
No network access. Result-page candidates retain their source dispositions.
"""

import argparse
import io
import json
import zipfile
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from join_portable_doi_census_20261211 import checked_source
from join_unresolved_case_bibliography_20261212 import census
from reconcile_case_bibliography_search_coverage_20261212 import key
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def checked_page(row, sources):
    archive, receipts = sources
    uid = row["pmid"]
    member = "responses/" + uid + ".json"
    require(archive.namelist().count(member) == 1, "Missing or repeated response member")
    raw = archive.read(member)
    receipt = row["page"]
    require(receipts.get(uid) == {**receipt, "member": member, "requested_pmid": uid},
            "Different returned transfer for the requested PMID")
    require(receipt["sha256"] == digest(raw) and type(receipt["size_bytes"]) is int
            and receipt["size_bytes"] == len(raw) and type(receipt["http_status"]) is int
            and receipt["http_status"] == 200, "Different response bytes or HTTP receipt")
    document = json.loads(raw)
    message = document["message"]
    require(document["status"] == "ok" and document["message-type"] == "work-list"
            and type(message["query"]["start-index"]) is int and message["query"]["start-index"] == 0,
            "Different result page")
    source_items = message["items"]
    total, per_page = message["total-results"], message["items-per-page"]
    require(type(total) is int and type(per_page) is int and per_page == 5
            and isinstance(source_items, list) and 0 <= len(source_items) <= min(total, per_page),
            "Incoherent source page counts")
    candidates = row["candidates"]
    require(len(candidates) == len(source_items) and all(
        type(c["result_index"]) is int and c["result_index"] == i and c["source_fields"] == s
        and c["doi"] == s["DOI"] for i, (c, s) in enumerate(zip(candidates, source_items))),
        "Registration position or DOI differs from returned work")
    # These two finite source comparisons supply no confirmed DOI for the selected cases.
    require(row["confirmed_doi"] is None and all(c["state"] != "confirmed_by_work_owned_pii" for c in candidates),
            "A positive work requires separate disposition")
    return {"member": member, "sha256": digest(raw), "state": row["state"],
            "returned_registrations": len(source_items), "reported_total_results": total,
            "requested_rows": per_page, "missing_from_expected_first_page": min(total, per_page) - len(source_items),
            "confirmed_doi": None}


def identity(r):
    return key(r["record_pointer"], r["item_pointer"], r["pmid"])


def coverage(r, reports, archives, fronts):
    k = identity(r)
    observed = {}
    for lane, work_rows in reports.items():
        hits = [(i, work) for i, work in enumerate(work_rows) if work["pmid"] == k[2]]
        require(len(hits) <= 1, "Duplicate reported PMID in one source")
        if not hits:
            continue
        i, work = hits[0]
        native = [key(n["raw_record_pointer"], n["item_pointer"], n["pmid"]) for n in work["native_items"]
                  if n["source_role"] == "bibliography" and n["pmid"] == work["pmid"]]
        require(len(native) == len(set(native)) == len(work["native_items"]), "Different native PMID or role")
        if k not in native:
            continue
        result = checked_page(work, archives[lane])
        prior = r["coverage"].get(lane)
        if lane == "recurrent_plan":
            require(prior and type(prior["plan_row"]) is int and prior["plan_row"] == i, "Different planned work")
        else:
            require(prior and all(result[f] == prior[f] for f in ("member", "sha256", "state")),
                    "Different earlier returned page")
        observed[lane] = result
    if k in fronts:
        front = fronts[k]
        require(r["coverage"].get("pmc_plan", {}).get("pmcid") == front["pmcid"] and
                front["article_id_dois"] == [] and front["cases"] == r["cases"], "Different observed PMC position")
        observed["pmc_plan"] = {f: front[f] for f in
                                ("pmcid", "article_id_dois", "receipt_sha256", "xml_sha256", "observed_utc")}
    require(observed.keys() == r["coverage"].keys() and len(observed) <= 1,
            "Actual coverage differs from dated source assignments")
    labels = {"recurrent_plan": "recurrent_crossref_page", "crossref_page": "earlier_crossref_page",
              "pmc_plan": "pmc_front"}
    return {**r, "source_observations": {labels[lane]: value for lane, value in observed.items()}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    for flag in ("root", "inputs", "out"):
        p.add_argument("--" + flag, type=Path, required=True)
    p.add_argument("--inputs-sha256", required=True)
    p.add_argument("--pilot-sha256")
    args = p.parse_args()
    inputs = json.loads(checked_file(args.inputs, args.inputs_sha256))

    def read(name):
        return checked_source(args.root, inputs[name])

    args.out.mkdir(parents=True, mode=0o700, exist_ok=True)
    case_index = census(json.loads(read("case_index"))["originals"], read("physical"))
    earlier = json.loads(read("previous_pilot"))["row"]
    (witness,) = earlier["cases"]
    require(type(witness["ordinal"]) is int, "Invalid control ordinal")
    case = case_index[witness["ordinal"]]
    require(all(witness[f] == case[f] for f in witness), "Different physical control or report")
    checked_source(args.root, (case["report_path"], case["report_sha256"]))
    lanes = ("recurrent_plan", "crossref_page")
    with ExitStack() as stack:
        reports, archives = {}, {}
        for lane in lanes:
            report = json.loads(read(lane + "_report"))
            archive = read(lane + "_archive")
            require(digest(archive) == report["archive_sha256"], "Report/ZIP binding differs")
            opened = stack.enter_context(zipfile.ZipFile(io.BytesIO(archive)))
            manifest = opened.read("manifest.json")
            require(digest(manifest) == report["source_manifest_sha256"],
                    "Report/source manifest binding differs")
            reports[lane] = report["rows"]
            pages = json.loads(manifest)["pages"]
            receipts = {page["requested_pmid"]: page for page in pages}
            require(len(receipts) == len(pages) == len(reports[lane]) and
                    set(receipts) == {r["pmid"] for r in reports[lane]}, "Different source PMID roster")
            archives[lane] = opened, receipts
        observed_pmc = json.loads(read("pmc"))
        fronts = {identity(r): r for r in observed_pmc["rows"]}
        require(len(fronts) == len(observed_pmc["rows"]), "Repeated PMC position")
        control = coverage(earlier, reports, archives, fronts)
        require(set(control["source_observations"]) == {"recurrent_crossref_page"}, "Different control scope")
        pilot = encoded({"inputs_sha256": args.inputs_sha256, "row": control})
        if args.phase == "pilot":
            publish(args.out / "pilot.json", pilot, allow_identical=True)
            return
        require(args.pilot_sha256 and checked_file(args.out / "pilot.json", args.pilot_sha256) == pilot,
                "Different persisted case/source control")
        old = json.loads(read("worklist"))
        rows = [coverage(r, reports, archives, fronts) for r in old["rows"]]
    keys = [identity(r) for r in rows]
    pairs = [(c["ordinal"], identity(r)) for r in rows for c in r["cases"]]
    require(len(set(keys)) == len(keys) == old["native_items"] and
            len(set(pairs)) == len(pairs) == old["case_item_pairs"] and
            len({ordinal for ordinal, _ in pairs}) == old["cases"] and rows.count(control) == 1,
            "Case, native position, case-item pair, or control changed")
    scopes, pair_counts = Counter(), Counter()
    for r in rows:
        lane = next(iter(r["source_observations"]), "outside_all_three")
        scopes[lane] += 1
        pair_counts[lane] += len(r["cases"])
    output = {"inputs_sha256": args.inputs_sha256, "pilot_sha256": digest(pilot), "rows": rows,
              "source_counts": dict(scopes), "case_item_pairs_by_source": dict(pair_counts),
              "distinct_cases": old["cases"], "native_positions": len(keys), "case_item_pairs": len(pairs),
              "distinct_outside_pmc_observation": old["primary_pmc_observation"],
              "scope": "Native record bibliography. Crossref states concern returned registrations only."}
    publish(args.out / "worklist.json", encoded(output), allow_identical=True)


if __name__ == "__main__":
    main()
