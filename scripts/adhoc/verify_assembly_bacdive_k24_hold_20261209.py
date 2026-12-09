"""Reopen the #441 one-case or full v4 citation witness against the frozen v3 original.

2026-12-09. Inputs are two inventories, #433 source-depth roster, prior route
union, K24 assembly metadata and published PDF. Output is a private count receipt.
"""

import argparse
import gzip
import json
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_assembly_citation_correction_20261209 import (
    DATASET,
    DEPTH,
    DOI_FIELDS,
    LPSN,
    V3,
    index,
    require,
)

CASE = 16880055
NEIGHBOR = 16880046
UNION = "cd05079e15a7318dff6f725164866e756b5108162b8cb16054ac61b76bbb20b8"
NCBI = "87dcd85607bb13e27dc7cc520fc6c888bef618b34689a1510a443803ca468615"
PAPER = "39f63f04a6e410cda740c81e6f99240f1211c0fa05712e3007d200aa0f3da68d"
PRIMARY_DOI = "10.1099/ijsem.0.005777"
V4 = {
    "canary": "43cd2f0924fbcb26862a895dc42be673c84f9554217d61fcabb98e8a9fa2c8ca",
    "full": "763e5995ff08315fd2e3a2db2ff316523ff97e565e87cd933c252baddfcf46f8",
}


def reconcile(before, after, depth, routes, ncbi, full):
    old = index(before["release_occurrences"], "ordinal")
    rows = index(after["release_occurrences"], "ordinal")
    src = index(after["bacdive_source_records"], "raw_index")
    previous = index(before["bacdive_source_records"], "raw_index")
    require(set(rows) == (set(old) if full else {CASE}), "Occurrence population differs")
    require(
        src == (previous if full else {90351: previous[90351]}),
        "Original source or DOI owner changed",
    )
    require(
        after["cohort"]["phase"] == ("full" if full else "canary")
        and after["format"] == "edgemech-microbedecoder-assembly-record-dois/v4",
        "Wrong output scope",
    )
    for key in ("raw_sha256", "catalog_sha256", "catalog_verifier_sha256"):
        require(before[key] == after[key], "Source snapshot changed")
    require(
        all(rows[i] == old[i] for i in rows if i != CASE), "Unrelated citation assignment changed"
    )
    review_fields = {"citation_record_indices", "citation_record_basis", "strain_link_review"}
    row = rows[CASE]
    require(
        {k: v for k, v in row.items() if k not in review_fields}
        == {k: v for k, v in old[CASE].items() if k not in review_fields},
        "Original K24 release identity or source changed",
    )
    require(
        (
            row["occurrence_id"],
            row["native_row"],
            row["assembly"],
            row["lpsn"],
            row["bacdive_id"],
            row["raw_record_indices"],
            old[CASE]["citation_record_indices"],
            row["citation_record_indices"],
            row["citation_record_basis"],
        )
        == (
            "urn:kg-microbe:occurrence:v1:0cf712c941e13232e77dbe8bf25bebdff8342871ed9f20edfa9f141b9edbe248",
            16674,
            "GCF_022602435.1",
            "37844",
            167350,
            [90351],
            [90351],
            [],
            "withheld_contradicted_strain_no_verified_replacement",
        ),
        "Wrong K24 source or disposition",
    )
    decision = row["strain_link_review"]
    require(
        decision["reported_join"] == "contradicted"
        and decision["corrected_bacdive_id"] is None
        and decision["independent_article_doi"] == PRIMARY_DOI
        and decision["independent_article_pdf_sha256"] == PAPER
        and decision["reviewed_assembly_report_sha256"] == NCBI,
        "Incorrect external authority",
    )
    require(
        (
            ncbi["accession"],
            ncbi["paired_accession"],
            ncbi["organism"]["infraspecific_names"]["strain"],
            ncbi["assembly_info"]["biosample"]["accession"],
        )
        == ("GCF_022602435.1", "GCA_022602435.1", "K24", "SAMN26199805"),
        "Wrong assembly metadata",
    )
    witness = decision["reported_record_identity"]
    require(
        witness["deposit_field_matches"]
        == {"/90351/External links/culture collection no.": ["CECT 8502", "LMG 27956"]}
        and witness["designation_field_matches"]
        == {"/90351/Name and taxonomic classification/strain designation": ["2.1A"]},
        "Wrong raw strain owner or designation",
    )
    mentions = src[90351]["typed_mentions"]
    require(
        [(m["role"], m["normalized_doi"]) for m in mentions]
        == [
            ("bibliography_doi", "10.1016/j.syapm.2014.03.002"),
            ("record_doi", "10.13145/bacdive167350.20240916.9.1"),
            ("reference_doi", LPSN),
            ("reference_doi", "10.60712/si-id391681.1"),
        ],
        "Raw source citations changed",
    )
    by_record = {
        i: {m["normalized_doi"] for m in s["typed_mentions"] if m["role"] in DOI_FIELDS}
        for i, s in src.items()
    }
    used = {i for r in rows.values() for i in r["citation_record_indices"]}
    keys = set().union(*(by_record[i] for i in used))
    linked, gaps = set(), set()
    for i, r in rows.items():
        selected = set().union(*(by_record[j] for j in r["citation_record_indices"]))
        if selected:
            linked.add(i)
            if LPSN in selected and all(k == LPSN or DATASET.fullmatch(k) for k in selected):
                gaps.add(i)
    require(rows.keys() - linked == {CASE}, "Another row lost its qualifying citation route")
    prior_gaps = {r["ordinal"] for r in depth["source_retrieval_queue"]}
    require(
        gaps == prior_gaps & rows.keys() and CASE not in prior_gaps, "LPSN-only origin set differs"
    )
    datasets = sum(bool(DATASET.fullmatch(k)) for k in keys)
    require(
        (
            after["counts"]["occurrences_with_typed_doi_on_citation_record"],
            after["counts"]["occurrences_with_typed_doi_on_reported_record"],
            after["counts"]["reviewed_strain_holds_without_replacement"],
            after["citation_records_used"],
            after["citation_record_reference_keys"],
            after["citation_record_straininfo_dataset_keys"],
        )
        == (len(linked), len(rows), 1, len(used), len(keys), datasets),
        "Published counters disagree",
    )
    require(
        all(
            after[k] == 0 for k in ("calibration_credit", "scientific_credit", "production_credit")
        ),
        "Changed review credit",
    )
    result = dict(
        source_reported_doi_occurrences=len(rows),
        qualifying_raw_citation_occurrences=len(linked),
        withheld_without_replacement=[CASE],
        lpsn_only_after_straininfo=len(gaps),
        same_lpsn_only_ordinals=True,
        distinct_assigned_records=len(used),
        distinct_reference_or_bibliography_keys=len(keys),
        straininfo_dataset_keys=datasets,
        independent_identity_paper_counted_as_raw=False,
        calibration_credit=0,
        scientific_credit=0,
        production_credit=0,
    )
    if full:
        require(
            (
                rows[NEIGHBOR]["native_row"],
                rows[NEIGHBOR]["assembly"],
                rows[NEIGHBOR]["citation_record_indices"],
            )
            == (16673, "GCF_018494055.1", [90351]),
            "Neighbor lost its supported source",
        )
        require(
            after["cohort"] == before["cohort"]
            and after["record_totals"] == before["record_totals"]
            and (len(rows), len(gaps)) == (14061, 951),
            "Reported cohort changed",
        )
        base = routes["prior_union"]
        require(
            routes["microbedecoder_increment"]["overlap_with_old_graph_or_explicit_bacdive_routes"]
            == 0
            and routes["microbedecoder_increment"]["overlap_with_old_collection_routes"] == 0
            and routes["distinct_occurrence_union"] == base + len(rows)
            and (base, routes["eligible"]) == (4557611, 16044752),
            "Prior route union differs",
        )
        result.update(
            earlier_disjoint_routes=base,
            eligible=routes["eligible"],
            distinct_route_union=base + len(linked),
            residual=routes["eligible"] - base - len(linked),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("before", "after", "depth", "prior-union", "ncbi", "paper", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    before = json.loads(gzip.decompress(checked(args.before, V3["full"])))
    after = json.loads(gzip.decompress(checked(args.after, V4[args.phase])))
    depth = json.loads(checked(args.depth, DEPTH))
    routes = json.loads(checked(args.prior_union, UNION))
    (ncbi,) = json.loads(checked(args.ncbi, NCBI))["reports"]
    checked(args.paper, PAPER)
    counts = reconcile(before, after, depth, routes, ncbi, args.phase == "full")
    payload = encoded(
        dict(
            phase=args.phase,
            v3_full_sha256=V3["full"],
            v4_sha256=V4[args.phase],
            prior_depth_sha256=DEPTH,
            prior_union_sha256=UNION,
            ncbi_sha256=NCBI,
            external_primary_pdf_sha256=PAPER,
            **counts,
        )
    )
    save_once(args.out, payload)
    require(
        not args.out.is_symlink()
        and not args.out.stat().st_mode & 0o077
        and args.out.read_bytes() == payload,
        "Private readback differs",
    )
    print(digest(payload))


if __name__ == "__main__":
    main()
