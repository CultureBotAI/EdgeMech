"""Replay the 1,117–1,119 physical census changes on the two native DOI rosters.

Inputs are authenticated local cohort databases, source rows, previous downloads
and standard field counters. Output is a 313-column TSV. 2026-12-14.
"""

import argparse
import csv
import gzip
import io
from dataclasses import dataclass
from pathlib import Path

from bacdive_oxygen_citation_paths import verified_database
from bacdive_product_citation_coverage_20261213 import checked_bytes
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output
from compare_halophily_citations_1116 import PRIOR, PRIOR_SHA
from compare_structured_product_pairs_1111_20261213 import DIGESTS, LI
from compare_trophic_type_citations_1117 import TROPHIC
from rebase_oxygen_citation_download_1113_20261214 import table

DOI = "10.1099/ijsem.0.000877"
CITRATE = (295232, "urn:kg-microbe:occurrence:v1:4ae6862154d8fe7818e85d80f18f3fec9540c7b3e599b1ec648302442e826f94",
           "caa71d5638f0f52bf3f956b42cd4108aa689dadfdbb95aecaad7890675a668cd")
DEPOSIT = (4420477, "urn:kg-microbe:occurrence:v1:9ea31b6c666f989cbe0cd4a280bb2b7f0f2b1c16619d307524aa0c609d6ce93d",
           "19447fbd12b85c180c2900e17726ad53842ac5c8fee320ccd8ae4b97bdde4a22")
COHORT = {1117: TROPHIC.cohort_sha, 1118: "b23acc9e1407757ac373902a1a522e2a873840d7dfa4a2e0b39743451da591b1",
          1119: "ebe65f1b5083c38c80355d328be092d66ec07efbb75d13a815fa5d22643aee54"}
DIRECTORY = "bacdive-trophic-type-citation-coverage-1117-20261214"
CANDIDATES_SHA = "93248f89246dc0ea1d514929fd714a728b2b966430d19bf2f1b6a18579a4c927"
PREVIOUS = {"registered": "dc14269e77ca0f5e38dbf94491f3b70234b38383fad620ab128b603a09aa7311",
            "publisher-inclusive": "af8ff51eb82b0fb3192a7255901d1215239600630a538665b0fc3bca57f13d0a"}
CURRENT_STANDARD = {"registered": "e662862b56c374ea48ff19da608007d69cafdbede89fc8165c3511af8b3ba21f",
                    "publisher-inclusive": "11d4cf08e25d661c0edff1ab05519fe55f9cf2b2978fbea5b9d1734260cdd1c1"}
STANDARD_FIELDS = {"frozen_eligible": "qualified_field", "frozen_mixed": "qualified_field_in_census",
                   "frozen_public_m5": "qualified_field_in_census_public_m5",
                   "frozen_registered_m5": "qualified_field_in_census_registered_m5"}


@dataclass(frozen=True)
class Cutoff:
    doi: str
    other: tuple
    other_predicate: str
    deposit: tuple
    cohorts: dict
    previous_folder: str
    previous_pins: dict
    standard_folder: str
    standard_pins: dict


WATER_KEFIR = Cutoff(DOI, CITRATE, "METPO:2000015", DEPOSIT, COHORT, f"{DIRECTORY}/downloads",
                     PREVIOUS, "water-kefir-ccug-non-subclass-doi-1119-20261214", CURRENT_STANDARD)


def check_sources(root, snapshot):
    previous = None
    first, intermediate, final = sorted(snapshot.cohorts)
    if (intermediate, final) != (first + 1, first + 2):
        raise ValueError("Expected consecutive physical cohort snapshots")
    for cutoff in (first, intermediate, final):
        sha = snapshot.cohorts[cutoff]
        path = root / f"non-subclass-predicate-coverage-{cutoff}-20261214/cohort.sqlite"
        with verified_database(path, sha) as db:
            members = set(db.execute("SELECT co,o,occ,h,role,pred,src FROM cohort"))
            direct = list(db.execute("SELECT o,occ,h,doi,work,fam,cl,flag FROM dc WHERE o IN (?,?)",
                                     (snapshot.other[0], snapshot.deposit[0])))
        expected_pair = (*snapshot.deposit, snapshot.doi, snapshot.doi,
                         "nonliteral DOI", "single_matching_field", 1)
        if direct != ([expected_pair] if cutoff == final else []):
            raise ValueError("Unexpected direct-field case evidence")
        if previous is not None:
            added = ((*snapshot.other, "m1_only_six_axis", snapshot.other_predicate, "infores:gtdb-metatraits")
                     if cutoff == intermediate else
                     (*snapshot.deposit, "m1_only_six_axis", "biolink:close_match", "infores:bacdive"))
            if previous - members or members - previous != {("combined", *added)}:
                raise ValueError("Unexpected physical cohort delta")
        previous = members

    ordinals = {snapshot.other[0], snapshot.deposit[0]}
    with gzip.open(io.BytesIO(checked_bytes(root / PRIOR, PRIOR_SHA)), "rt") as stream:
        hits = [r for r in csv.DictReader(stream, delimiter="\t") if int(r["ordinal"]) in ordinals]
    if [(int(r["ordinal"]), r["occurrence_id"], r["row_sha256"], r["literal_doi"], r["indexed_work"],
         r["source"], r["predicate"], r["temperature_keyword"]) for r in hits] != [
            (*snapshot.deposit, snapshot.doi, snapshot.doi, "infores:bacdive", "biolink:close_match", "0")]:
        raise ValueError("Physical citation delta differs")
    # Later halophily and nutrition sources, as well as the five separate Li
    # source candidates, have no item on either of these physical originals.
    for name, sha in (TROPHIC.additional_prior,
                      (f"{DIRECTORY}/comparison/full/candidate-pairs.tsv", CANDIDATES_SHA),
                      (LI, DIGESTS[LI])):
        if any(int(row["ordinal"]) in ordinals for row in table(root / name, sha)):
            raise ValueError("Unexpected additional citation family")


def frozen_mixed_columns(header):
    # Only the frozen component and each cumulative union inherit the deposit.
    result = {name for name in header if name.endswith("_mixed")
              and (name == "frozen_mixed" or name.startswith("union_") or "_union" in name)}
    if len(header) != 313 or len(result) != 24 or not set(STANDARD_FIELDS) <= set(header):
        raise ValueError("Unexpected native 313-column roster schema")
    return result


def materialize(root, roster, out, pilot, snapshot=WATER_KEFIR):
    check_sources(root, snapshot)
    previous = table(root / snapshot.previous_folder / roster / "by-doi.tsv", snapshot.previous_pins[roster])
    standard = table(root / snapshot.standard_folder / roster / "by-doi.tsv", snapshot.standard_pins[roster])
    columns = frozen_mixed_columns(previous.fieldnames)
    matched = 0
    with staged_output(out) as staged, staged.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=previous.fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row, control in zip(previous, standard, strict=True):
            if row["doi"] != control["doi"]:
                raise ValueError("Roster keys or ordering differ")
            if row["doi"] == snapshot.doi:
                matched += 1
                for name in columns:
                    row[name] = str(int(row[name]) + 1)
            elif pilot:
                continue
            if any(row[name] != control[field] for name, field in STANDARD_FIELDS.items()):
                raise ValueError("Native frozen counts differ from the standard export")
            writer.writerow(row)
        if matched != 1:
            raise ValueError("Expected the single deposit DOI key")


def main(snapshot, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--roster", choices=snapshot.previous_pins, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    materialize(args.evidence, args.roster, args.out, args.pilot, snapshot)


if __name__ == "__main__":
    main(WATER_KEFIR, __doc__)
