"""Join the #781 physical output ledger to v142 citations and retained BacDive MED pairs.

Offline inputs are pinned. Store occurrence identities, reaction citations and
bibliographic roles in a private report. No article text is used (2026-12-11).
"""

import argparse
import gzip
import json
import os
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from audit_rhea_release_inputs_20261210 import KG_MODULES, OUTPUT, PINS, RDF_SHA
from verify_native_local_assessment_delta_20261210 import publish

ONE = "7ff43f32073a25c5c0f006b40f324eab843ddde126723c9d75b2246d028a7264"
ALL = "b97ab706ede95512952683685f840c51a9852a47be324d065dc74c55aafa1b05"
MED = "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da"
CONTROL = "6ba48b7b9a743d50d8ccbac3b6baaa7467a57d472f9ab50a684926ea6d37acbe"
PUBMED = re.compile(r"http://rdf\.ncbi\.nlm\.nih\.gov/pubmed/([1-9][0-9]*)\Z")


def med_pairs(pairs):
    index = defaultdict(list)
    counts = Counter()
    for pair in pairs:
        pmid, raw = pair["raw_pmid"], pair["raw_doi"]
        indexed, status = pair.get("indexed_doi"), pair["status"]
        if status == "DOI_MATCH":
            core.require(raw == indexed and bool(raw), "Exact MED DOI differs")
        elif status == "DOI_DIFFERS":
            core.require(indexed and raw != indexed, "Conflicting identifiers are indistinct")
        else:
            core.require(status == "PMID_NOT_RETURNED" and indexed is None, "Unknown MED outcome")
        index[pmid].append({"raw_doi": raw, "indexed_doi": indexed, "status": status})
        counts[status] += 1
    return index, dict(counts)


def native_links(args, subject=None):
    helper = Path(__file__).with_name("rhea_native_input_witnesses_20261210.py")
    command = [str(args.kg_python), str(helper), "--citations", "--cache", str(args.v142)]
    if subject:
        command.extend(["--subject", subject])
    result = json.loads(subprocess.check_output(command, env=os.environ | {"PYTHONPATH": str(args.kg_source)}))
    core.require(result["module_sha256"] == KG_MODULES and result["input_sha256"] ==
                 {"rhea.rdf.gz": RDF_SHA, "rhea-directions.tsv": PINS["142"]["directions"]},
                 "Native reader or source differs from #781")
    return result["citations"]


def report(rows, native, catalog, pin, med_counts):
    subjects = {row["subject"] for row in rows}
    core.require(subjects <= native.keys(), "Directed reaction missing from v142")
    records, works, physical = {}, {}, []
    for subject in sorted(subjects):
        pmids, other = [], []
        for iri in native[subject]:
            match = PUBMED.fullmatch(iri)
            if match:
                pmids.append(match[1])
            else:
                other.append(iri)
        exact = set()
        for pmid in pmids:
            pairs = catalog.get(pmid, [])
            works[pmid] = {"pair_status": "raw_pair_present" if pairs else "no_bacdive_same_item_pair",
                           "observed_pairs": pairs}
            exact.update(p["raw_doi"] for p in pairs if p["status"] == "DOI_MATCH")
        records[subject] = {"pmids": pmids, "other_citation_values": other, "same_item_exact_dois": sorted(exact)}
    for row in rows:
        core.require(row["relation"] == "RO:" + OUTPUT.relation_id, "Unexpected product relation")
        physical.append({k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "subject")})
    core.require(len(physical) == len({r["ordinal"] for r in physical}) == len({r["occurrence_id"] for r in physical}),
                 "Duplicate physical original")
    role_flags = {}
    for subject, rec in records.items():
        pairs = [p for pmid in rec["pmids"] for p in works[pmid]["observed_pairs"]]
        role_flags[subject] = {
            "native_pubmed": bool(rec["pmids"]),
            "no_native_citation": not (rec["pmids"] or rec["other_citation_values"]),
            "other_native_citation": bool(rec["other_citation_values"]),
            "exact_bacdive_work": bool(rec["same_item_exact_dois"]),
            "multiple_exact_work_dois": len(rec["same_item_exact_dois"]) > 1,
            "native_pubmed_without_exact_work": bool(rec["pmids"]) and not rec["same_item_exact_dois"],
            "pmid_absent_from_same_item_pairs": any(not works[p]["observed_pairs"] for p in rec["pmids"]),
            "doi_differs": any(p["status"] == "DOI_DIFFERS" for p in pairs),
            "pmid_not_returned": any(p["status"] == "PMID_NOT_RETURNED" for p in pairs),
        }
    multiplicity = Counter(row["subject"] for row in rows)
    roles = {key: {"reactions": sum(flags[key] for flags in role_flags.values()),
                   "originals": sum(multiplicity[s] for s, flags in role_flags.items() if flags[key])}
             for key in next(iter(role_flags.values()))}
    distinct_dois = {doi for rec in records.values() for doi in rec["same_item_exact_dois"]}
    distinct_matched_pmids = sum(any(p["status"] == "DOI_MATCH" for p in w["observed_pairs"]) for w in works.values())
    return {"input_sha256": {"physical_products": pin, "native_rdf": RDF_SHA, "directions": PINS["142"]["directions"],
                             "med_pair_report": MED, "native_loader": KG_MODULES},
            "physical_originals": physical, "reactions": records, "native_pmid_evidence": works,
            "summary": {"originals": len(physical), "reactions": len(records), "native_pmids": len(works),
                        "distinct_exact_work_dois": len(distinct_dois), "native_pmids_with_exact_work": distinct_matched_pmids,
                        "roles": roles, "historical_bacdive_pairs_by_status": med_counts},
            "scope": "Native v142 reaction citation and historical BacDive same-item indexed identifier correspondence. "
                     "Missing joins are unresolved. The producer's generating snapshot date is unverified. "
                     "No direct BacDive field-to-edge literature or source text inspection is inferred.",
            "new_scientific_assessments": 0}


def run(args):
    table = json.loads(gzip.decompress(core.pinned(args.med, MED)))
    catalog, counts = med_pairs(table["pairs"])
    core.require(counts == table["counts_by_pair"], "Historical MED outcome counts differ")
    one, = json.loads(core.pinned(args.one, ONE))["rows"]
    core.require((one["ordinal"], one["row_sha256"]) == (OUTPUT.pilot, OUTPUT.pilot_sha), "Wrong pilot")
    small = report([one], native_links(args, one["subject"]), catalog, ONE, counts)
    known = json.loads(core.pinned(args.citation_control, CONTROL))
    core.require(known["rhea"] == one["subject"] and sorted(r["pmid"] for r in known["rows"]) ==
                 sorted(small["reactions"][one["subject"]]["pmids"]), "Real native citation control differs")
    small["native_control_sha256"] = CONTROL
    if args.verified_pilot is None:
        return small
    expected = (json.dumps(small, indent=2, sort_keys=True) + "\n").encode()
    core.require(args.verified_pilot.lstat().st_uid == os.getuid(), "Pilot owner differs")
    core.private_readback(args.verified_pilot, expected)
    rows = json.loads(core.pinned(args.all, ALL))["rows"]
    core.require(len(rows) == OUTPUT.total and [r for r in rows if r["ordinal"] == OUTPUT.pilot] == [one],
                 "Full physical cohort or pilot differs")
    full = report(rows, native_links(args), catalog, ALL, counts)
    subject = one["subject"]
    core.require(full["reactions"][subject] == small["reactions"][subject] and
                 all(full["native_pmid_evidence"][p] == w for p, w in small["native_pmid_evidence"].items()),
                 "Full cohort differs from the actual pilot")
    full["pilot_sha256"] = core.sha(expected)
    full["native_control_sha256"] = CONTROL
    return full


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("one", "med", "citation-control", "v142", "kg-python", "kg-source", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--all", type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    if bool(args.all) != bool(args.verified_pilot):
        parser.error("--all and --verified-pilot are required together")
    value = run(args)
    print(publish(args.v142.resolve(), args.out.absolute(), value))


if __name__ == "__main__":
    main()
