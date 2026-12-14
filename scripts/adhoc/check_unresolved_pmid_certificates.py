"""Check dated PMID coverage certificates against a pinned lookup, 2026-12-14.

Inputs are a September DuckDB and a witness JSON file. Output is a compact JSON
readback of independently verified disjoint lower bounds and upper assignments.
"""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_cohort(certificate, neighbors, represented, unit="pmid"):
    vacant = {p for p, choices in neighbors.items() if not choices}
    missing = neighbors.keys() - represented - vacant
    require(certificate[f"represented_{unit}s"] == sorted(represented), "represented target set differs")
    require(certificate["without_eligible_original"] == sorted(vacant), "unreachable target set differs")
    require(certificate[f"reachable_missing_{unit}s"] == len(missing), "missing target count differs")
    lower = certificate[f"disjoint_neighborhood_{unit}s"]
    occupied = set()
    for target in lower:
        require(target in missing, "lower witness is not a missing reachable target")
        require(occupied.isdisjoint(neighbors[target]), "lower witness neighborhoods overlap")
        occupied.update(neighbors[target])
    require(certificate["lower_bound"] == len(lower), "lower cardinality differs")
    assignments = certificate[f"{unit}_to_selected_ordinal"]
    require(assignments.keys() == {str(p) for p in missing}, "upper assignment domain differs")
    for p in missing:
        require(assignments[str(p)] in neighbors[p], "upper assignment outside physical neighborhood")
    selected = sorted(set(assignments.values()))
    require(certificate["selected_ordinals"] == selected, "selected ordinal set differs")
    require(certificate["upper_bound"] == len(selected), "upper cardinality differs")
    require(len(lower) <= len(selected), "inconsistent lower and upper bounds")
    require(certificate["minimum_for_reachable_proved"] is (len(lower) == len(selected)),
            "incorrect equality certificate")
    return {"represented": len(represented), "unreachable": len(vacant), "assignments": len(missing),
            f"lower_{unit}s": len(lower), "lower_neighborhood_ordinals": len(occupied),
            "selected_ordinals": len(selected), "minimum_proved": len(lower) == len(selected)}


def validate_observations(db):
    invalid = db.execute("""
        SELECT count(*) FILTER (WHERE
            NOT coalesce(regexp_full_match(pmid,'[1-9][0-9]*'),false)
            OR NOT coalesce(native_role IN ('reference','bibliography'),false)
            OR NOT coalesce(regexp_full_match(native_data_line,'[1-9][0-9]*'),false)
        ), count(*)-count(DISTINCT native_data_line) FROM unresolved_source_reports
    """).fetchone()
    require(invalid == (0, 0), "invalid unresolved source identifier, native role or position")


def verify(db, report, unit="pmid"):
    require(db.execute("SELECT review_cutoff,pilot_ordinal FROM build_info").fetchall()
            == [(report["review_cutoff"], None)], "certificate cutoff or lookup scope differs")
    selected = report["pilot_pmid"]
    validate_observations(db)
    # Independent of the solver: use the materialized unresolved source observations,
    # then the explicit record bridge, rather than the solver's null-DOI query.
    target_column = {"pmid": "pmid", "position": "native_data_line"}[unit]
    targets = db.execute(f"SELECT DISTINCT {target_column}::BIGINT FROM unresolved_source_reports "
                         "WHERE ? IS NULL OR pmid::BIGINT=?", [selected, selected]).fetchall()
    neighbors = {p: set() for (p,) in targets}
    require(neighbors and len(neighbors) == report.get(f"unresolved_{unit}s"), "target scope differs")
    cohorts = {"combined": 4, "public_m5": 16, "registered_m5": 64}
    represented = {name: set() for name in cohorts}
    rows = db.execute(f"""
        SELECT DISTINCT p.{target_column}::BIGINT,l.ordinal,s.status FROM unresolved_source_reports p
        JOIN record_locators l ON l.bacdive_id=p.bacdive_id::BIGINT
        JOIN ordinal_status s USING(ordinal)
        WHERE (s.status & 3)=3 AND (? IS NULL OR p.pmid::BIGINT=?)
    """, [selected, selected]).fetchall()
    for target, ordinal, status in rows:
        neighbors[target].add(ordinal)
        for name, flag in cohorts.items():
            if status & flag:
                represented[name].add(target)
    pairs = sum(map(len, neighbors.values()))
    require(pairs == report[f"eligible_original_{unit}_pairs"], "eligible original/target count differs")
    require(report["cohorts"].keys() == cohorts.keys(), "unexpected cohorts")
    return {
        f"{unit}s": len(neighbors), f"eligible_original_{unit}_pairs": pairs,
        "public_registered_represented_sets_equal": represented["public_m5"] == represented["registered_m5"],
        "cohorts": {k: check_cohort(report["cohorts"][k], neighbors, represented[k], unit) for k in cohorts},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("certificate", type=Path)
    parser.add_argument("--database-sha256", required=True)
    parser.add_argument("--unit", choices=["pmid", "position"], default="pmid",
                        help="Check each distinct PMID or each distinct native position")
    args = parser.parse_args()
    report = json.loads(args.certificate.read_bytes())
    require(report["database_sha256"] == args.database_sha256, "certificate database pin differs")
    with TemporaryDirectory() as workspace:
        snapshot = Path(workspace) / "lookup.duckdb"
        shutil.copyfile(args.database, snapshot)
        with snapshot.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == args.database_sha256,
                    "database content digest differs")
        with duckdb.connect(str(snapshot), read_only=True) as db:
            result = verify(db, report, args.unit)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
