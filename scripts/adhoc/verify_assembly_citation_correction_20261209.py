"""Reconcile #437 against #427 and #433, using one persisted canary before the full result.

2026-12-09. Inputs are the private release inventories, frozen DOI catalog, NCBI
metadata and prior source-depth result. Output is a private aggregate readback.
"""

import argparse
import gzip
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, save_once
from summarize_bacdive_locator_join_20261209 import CATALOG

V2 = "74981bdbb05f1c35821bd7d486b066ded46b0717d0d793f4f96f2c9927658f5b"
DEPTH = "e32ac2f4596997c075fef50f4bc163fb3bf3ac2174758334301b624d8381bc36"
NCBI = "1ed6e13f0b99750bc302950f182922c20b3c0375071b94e4182d415ed680a4b0"
V3 = {
    "canary": "e54dd964fe372e4cbfaec9ae790df42d8ebc8e0176104df3c71a723bd744656f",
    "full": "48e2734661b9bc7026e5edba43a17536c25b5b1e5507e8469ea5a344db0d4d91",
}
CASE = 7702178
OCCURRENCE = (
    "urn:kg-microbe:occurrence:v1:ff8f1fbb8c49df592269df6763725a8046deb6ae41eb6be34e3914300b6f2e90"
)
DOI_FIELDS = {"reference_doi", "bibliography_doi"}
DATASET = re.compile(r"10\.60712/si-id[0-9]+\.[0-9]+")
LPSN = "10.1099/ijsem.0.004332"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def index(items, key):
    result = {item[key]: item for item in items}
    require(len(result) == len(items), "Duplicate row or record in saved inventory")
    return result


def audit(args):
    before = json.loads(gzip.decompress(checked(args.before, V2)))
    past_gaps = json.loads(checked(args.depth, DEPTH))
    ncbi = json.loads(checked(args.ncbi, NCBI))["reports"][0]
    data = checked(args.after, V3[args.phase])
    after = json.loads(gzip.decompress(data))
    full = args.phase == "full"
    require(
        after["cohort"]["phase"] == args.phase and after["format"].endswith("/v3"),
        "Wrong phase or format",
    )
    rows, old = (
        index(after["release_occurrences"], "ordinal"),
        index(before["release_occurrences"], "ordinal"),
    )
    require(set(rows) == (set(old) if full else {CASE}), "Occurrence population differs")
    src, orig_src = (
        index(after["bacdive_source_records"], "raw_index"),
        index(before["bacdive_source_records"], "raw_index"),
    )
    require(
        set(src) == ((set(orig_src) | {12948}) if full else {12948, 12956}), "Source records differ"
    )
    require(
        all(rec == orig_src[i] for i, rec in src.items() if i != 12948), "Prior DOI source changed"
    )
    case = rows[CASE]
    new = {
        k: v
        for k, v in case.items()
        if k not in {"citation_record_basis", "citation_record_indices", "strain_link_review"}
    }
    prev = {
        k: v
        for k, v in old[CASE].items()
        if k not in {"citation_record_basis", "citation_record_indices"}
    }
    require(
        new == prev and all(row == old[i] for i, row in rows.items() if i != CASE),
        "Original or unrelated occurrence changed",
    )
    require(
        (
            case["occurrence_id"],
            case["native_row"],
            case["raw_record_indices"],
            case["citation_record_indices"],
            case["citation_record_basis"],
        )
        == (OCCURRENCE, 339, [12956], [12948], "reviewed_strain_correction"),
        "Wrong reviewed occurrence or assigned source",
    )
    decision = case["strain_link_review"]
    require(
        (
            case["assembly"],
            ncbi["accession"],
            ncbi["organism"]["infraspecific_names"]["strain"],
            ncbi["assembly_info"]["biosample"]["accession"],
        )
        == ("GCF_000718005.1", "GCF_000718005.1", "NRRL B-2194", "SAMN02645219"),
        "NCBI assembly identity differs",
    )
    require(
        decision["corrected_bacdive_id"] == 13191
        and decision["reported_join"] == "contradicted"
        and decision["assembly_strain"] == "NRRL B-2194"
        and decision["biosample"] == "SAMN02645219"
        and decision["reviewed_assembly_report_sha256"] == NCBI
        and decision["independent_article_doi"] == "10.1099/ijsem.0.005075",
        "Reviewed identity attribution differs",
    )
    for key, i, deposits in [
        (
            "corrected_record_identity",
            12948,
            ["DSM 40103", "JCM 4014", "NBRC 13344", "NRRL B-2194"],
        ),
        (
            "reported_record_identity",
            12956,
            ["DSM 43889", "JCM 6095", "NBRC 14455", "NRRL B-16252"],
        ),
    ]:
        require(
            decision[key]["deposit_field_matches"]
            == {f"/{i}/External links/culture collection no.": deposits}
            and decision[key]["shared_deposit_tokens"] == deposits,
            "Saved deposit or owner differs",
        )

    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        published = list(
            db.execute(
                "SELECT role,pointer,raw_token,normalized_doi,start_char,end_char,reference_pointer,reference_id "
                "FROM doi_occurrences WHERE record_index=12948 ORDER BY pointer,start_char"
            )
        )
        require(
            list(
                db.execute(
                    "SELECT record_index,bacdive_id FROM records WHERE bacdive_id IN (13191,13192) ORDER BY bacdive_id"
                )
            )
            == [(12948, 13191), (12956, 13192)],
            "Frozen raw record indices differ",
        )
    rec = src[12948]
    actual = [
        (
            m["role"],
            m["pointer"],
            m["literal"],
            m["normalized_doi"],
            *m["span"],
            m["reference_pointer"],
            m["reference_id"],
        )
        for m in rec["typed_mentions"]
    ]
    require(
        actual == published
        and rec["bacdive_id"] == 13191
        and not rec["malformed_fields"]
        and not rec["untyped_text_candidates"],
        "New raw citation role, pointer or literal differs",
    )
    record_keys = {
        i: {m["normalized_doi"] for m in rec["typed_mentions"] if m["role"] in DOI_FIELDS}
        for i, rec in src.items()
    }
    used = {i for row in rows.values() for i in row["citation_record_indices"]}
    keys = set().union(*(record_keys[i] for i in used))
    require(
        (len(used), len(keys), sum(bool(DATASET.fullmatch(k)) for k in keys))
        == (
            after["citation_records_used"],
            after["citation_record_reference_keys"],
            after["citation_record_straininfo_dataset_keys"],
        ),
        "Reported corrected DOI counts differ",
    )
    gaps, linked = set(), 0
    for i, row in rows.items():
        selected = set().union(*(record_keys[j] for j in row["citation_record_indices"]))
        linked += bool(selected)
        if LPSN in selected and all(k == LPSN or DATASET.fullmatch(k) for k in selected):
            gaps.add(i)
    expected_gaps = {row["ordinal"] for row in past_gaps["source_retrieval_queue"]} & rows.keys()
    require(
        gaps == expected_gaps and linked == len(rows),
        "Source-depth membership or eligible occurrence union changes",
    )
    require(
        all(
            after[k] == 0 for k in ("scientific_credit", "calibration_credit", "production_credit")
        ),
        "Credit changed",
    )
    if full:
        require(
            before["cohort"] == after["cohort"]
            and before["record_totals"] == after["record_totals"],
            "Reported-source inventory changed",
        )
        require((len(rows), len(gaps)) == (14061, 951), "Unexpected full source-depth counts")
    return {
        "phase": args.phase,
        "v3_sha256": digest(data),
        "v2_sha256": V2,
        "prior_depth_sha256": DEPTH,
        "catalog_sha256": CATALOG,
        "ncbi_sha256": NCBI,
        "occurrences": len(rows),
        "with_corrected_reference_or_bibliography": linked,
        "lpsn_only_after_straininfo": len(gaps),
        "prior_gap_membership_equal": True,
        "citation_records_used": len(used),
        "citation_record_reference_keys": len(keys),
        "citation_record_straininfo_dataset_keys": sum(bool(DATASET.fullmatch(k)) for k in keys),
        "prior_eligible_citation_union_delta": 0,
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "depth", "catalog", "ncbi", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    result = json.dumps(audit(args), sort_keys=True, indent=2).encode() + b"\n"
    save_once(args.out, result)
    require(
        not args.out.is_symlink()
        and not args.out.stat().st_mode & 0o077
        and args.out.read_bytes() == result,
        "Private verification readback failed",
    )
    print(digest(result))
