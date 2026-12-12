"""Compare three dated bibliographic sources against an authenticated set of case–item witnesses.

EdgeMech #321, 2026-12-12. Offline only. Run pilot first, then full with the
reopened pilot digest. The output concerns bibliography on a case's raw record.
"""

import argparse
import io
import json
import re
import zipfile
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from join_portable_doi_census_20261211 import checked_source
from join_unresolved_case_bibliography_20261212 import ITEM, census
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SOURCES = {
    "case": ("case-record-unresolved-bibliography-757-20261211/verified",
             "a8bacd086dbe82e6676af0b78eb8317c7ae655656c187a2713f0791e337f0521"),
    "search": ("crossref-pii-work-comparison-20261211/crossref-results/verified",
               "680f3dd5bfed19f567fa489507e7c772b55b46dd4d3de4553c17768d3ac9bd0d"),
    "pmc": ("pmc-front-matter-bibliography-20261211",
            "5d1cbeeab77b4f9137dd64aebe6f331ce2f489421bfef1c291b3e78c2338618b"),
    "recurrent": ("recurrent-pmid-work-identification-20261211",
                  "1e8ea3ca9a0ce66455ccdbb20acc3e62d2f154e86c42d2bdf75553523213b1bc"),
    "primary": ("pmid-26730335-primary-citation-20261211",
                "bcdcddd90ce9aca537ce3fd4912a7aab8cd960acde8b3f591bf1a56bc2e8d369"),
}


def source_members(root, group):
    directory, pin = SOURCES[group]
    seal = checked_source(root, (directory + "/HANDOFF.sha256", pin))
    members = {}
    for line in seal.decode().splitlines():
        sha, name = line.split("  ", 1)
        require(re.fullmatch(r"[0-9a-f]{64}", sha) and Path(name).name == name
                and name not in members, "Unexpected member of source seal")
        members[name] = checked_source(root, (directory + "/" + name, sha))
    return members


def key(record, item, pmid):
    m = ITEM.fullmatch(item)
    require(m and m[1] == record and isinstance(pmid, str) and re.fullmatch(r"[1-9]\d*", pmid),
            "Different native record, item pointer or PMID")
    return record, item, pmid


def add_rows(table, rows, value):
    for i, item in enumerate(rows):
        uid = item["pmid"]
        label = value(i, item)
        for n in item["native_items"]:
            require(n["source_role"] == "bibliography" and n["pmid"] == uid, "Different work or native role")
            k = key(n["raw_record_pointer"], n["item_pointer"], uid)
            require(k not in table, "Repeated source item")
            table[k] = label


def sources(blobs):
    search = json.loads(blobs["search"]["full.json"])
    manifest = json.loads(blobs["search"]["source-manifest.json"])
    require(len(search["rows"]) == len(manifest["pages"]) == 73, "Search cohort differs")
    found = {}
    with zipfile.ZipFile(io.BytesIO(blobs["search"]["crossref-bibliographic-responses.zip"])) as z:
        def search_label(index, row):
            page = manifest["pages"][index]
            require(row["pmid"] == page["requested_pmid"] and row["page"]["sha256"] == page["sha256"]
                    and digest(z.read(page["member"])) == page["sha256"], "Different actual Crossref page")
            return {"state":row["state"], "member":page["member"], "sha256":page["sha256"]}
        add_rows(found, search["rows"], search_label)
    require(len(found) == 95, "Crossref native count differs")
    recurrent = json.loads(blobs["recurrent"]["query-plan-full.json"])
    planned = {}
    add_rows(planned, recurrent["rows"], lambda i, _row: {"plan_row":i})
    require(len(recurrent["rows"]) == 127 and len(planned) == 311, "Recurrent count differs")
    pmc = json.loads(blobs["pmc"]["full-plan.json"])
    front = {}
    for uid, row in pmc["by_pmid"].items():
        if row["needs_front_matter"]:
            require(row["existing_attributed_doi"] is None, "Selected PMC already assigned")
            for item in row["native_items"]:
                k = key(item.rsplit("/External links/", 1)[0], item, uid)
                require(k not in front, "Repeated PMC plan item")
                front[k] = {"pmcid":row["pmcid"], "converter_response_sha256":row["converter_response_sha256"],
                            "converter_result_index":row["converter_result_index"]}
    require(len(front) == 71 and len({k[2] for k in front}) == 64, "PMC cohort differs")
    native = json.loads(blobs["primary"]["native-bacdive-item.json"])
    primary = json.loads(blobs["primary"]["primary-bibliography.json"])
    ids = primary["article_ids"]
    k = key("/6397", native["item"], "26730335")
    require(native["pmids"] == ids["pmid"] == [k[2]] and native["source_role"] == "bibliography"
            and front[k]["pmcid"] == "PMC4686570" and ids["pmcid"] == ["PMC4686570"]
            and len(ids) == sum(map(len, ids.values())) == 6 and "doi" not in ids,
            "Different observed primary front or identifier scope")
    return found, front, planned, {k:{"pmcid":"PMC4686570", "observed_direct_ids":6,
                                      "direct_article_doi_found":False, "source_sha256":primary["response_sha256"]}}


def join(witnesses, physical, maps):
    grouped, pairs = {}, set()
    known = {}
    for table in maps:
        for entry in table:
            ptr = entry[1]
            require(known.setdefault(ptr, entry) == entry, "Conflicting source PMID on one native item")
    for w in witnesses:
        n = w["ordinal"]
        k = key(w["record_pointer"], w["item_pointer"], w["pmid"])
        require(known.setdefault(k[1], k) == k, "Witness PMID or native record differs from source")
        case = {field:w[field] for field in ("ordinal","occurrence_id","row_sha256","census_role","report_sha256")}
        require(type(n) is int and n in physical and all(physical[n][f] == case[f] for f in ("occurrence_id","row_sha256","census_role"))
                and w["report_sha256"] == physical[n]["report_sha256"]
                and (n, k) not in pairs, "Different census identity, case report or repeated case–item pair")
        pairs.add((n, k))
        require(w["recurrent_plan"] is (k in maps[2]), "Earlier recurrent coverage differs")
        if k not in grouped:
            state = {tag:table[k] for tag,table in zip(("crossref_page","pmc_plan","recurrent_plan","pmc_observed"),maps)
                     if k in table}
            grouped[k] = {"record_pointer":k[0], "item_pointer":k[1], "pmid":k[2], "cases":[], "coverage":state}
        grouped[k]["cases"].append(case)
    return [grouped[k] for k in sorted(grouped)]


def counts(rows):
    stats = {}
    for r in rows:
        selected = sorted(set(r["coverage"]) - {"pmc_observed"})
        label = "+".join(selected) or "outside_all_three"
        c = stats.setdefault(label, Counter())
        c["distinct_items"] += 1
        c["case_item_pairs"] += len(r["cases"])
    return stats


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot","full"))
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pilot-sha256")
    args = p.parse_args()
    blobs = {k:source_members(args.root,k) for k in SOURCES}
    previous = json.loads(blobs["case"]["inputs.json"])
    index = previous["inputs"]
    physical = census(json.loads(checked_source(args.root, index["cases"]))["originals"],
                      checked_source(args.root,index["physical"]))
    maps = sources(blobs)
    controls = [w for w in json.loads(blobs["case"]["pilot.json"])["witnesses"] if
                (w["ordinal"],w["pmid"],w["item_pointer"]) == (3274299,"1418079","/12727/External links/literature/7")]
    require(len(controls) == 1, "Earlier genuine control differs")
    control = join(controls,physical,maps)[0]
    require(set(control["coverage"]) == {"recurrent_plan"}, "Genuine control comparison differs")
    pilot = encoded({"source_seals":SOURCES,"row":control})
    args.out.mkdir(mode=0o700,parents=True,exist_ok=True)
    if args.phase == "pilot":
        publish(args.out/"pilot.json",pilot,allow_identical=True)
        return
    require(args.pilot_sha256 and checked_file(args.out/"pilot.json",args.pilot_sha256) == pilot,
            "Genuine persisted control differs")
    witnesses = json.loads(blobs["case"]["full.json"])["witnesses"]
    require(controls[0] in witnesses, "Genuine predecessor case missing")
    rows = join(witnesses,physical,maps)
    require(len(rows) == len({r["pmid"] for r in rows}) == 93 and len(witnesses) == 107 and
            len({w["ordinal"] for w in witnesses}) == 19, "Different case subset")
    (primary_key, observation), = maps[3].items()
    pmc_record, pmc_item, pmid = primary_key
    applicable = [c["ordinal"] for r in rows for c in r["cases"]
                  if (r["record_pointer"], r["item_pointer"], r["pmid"]) == primary_key]
    direct_pmc = {**observation, "record_pointer":pmc_record, "item_pointer":pmc_item, "pmid":pmid,
                  "matching_originals":applicable, "matched_among_93":bool(applicable)}
    output = {"primary_pmc_observation":direct_pmc, "pilot_sha256":digest(pilot), "source_seals":SOURCES, "exclusive_counts":counts(rows),
              "cases":19, "native_items":93, "case_item_pairs":107, "rows":rows,
              "scope":"On-record bibliography. Plans are held separately from acquired work metadata."}
    publish(args.out/"worklist.json",encoded(output),allow_identical=True)


if __name__ == "__main__":
    main()
