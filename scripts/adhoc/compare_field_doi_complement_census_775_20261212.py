"""Compare field citations missing from release cells with the dated 775 census.

EdgeMech #321, 2026-12-12. Read the frozen complement SQLite, census JSON and
earlier 176-pair minimum. Emit a private per-pair comparison with both original
identifiers and positional support. Run one original before the dated census.
"""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INDEX = (
    "bacdive-field-dois-outside-release-cell-20261212/position-extent/full.sqlite",
    "a667c2d78427cd005f4ff153f79494b19c0ad85b1e4e367e23e3c71a11a5b4d5",
)
CENSUS = (
    "task171-citation-attachment-284-20261212/index-775.json",
    "dbcd83e78097bd725cccbba04543eef79f4ca118ee19bff1ce1562f158338cc0",
)
PRIOR = (
    "historical-bacdive-release-field-772-20261212/authored-and-historical-minimum.tsv",
    "36189a30ad468d3b4182a50f6f524040c01afed4f6d82048cdd1957038c9cc58",
)
CONTROL = 3221198


def comparison(root, full):
    census = json.loads(checked_file(root / CENSUS[0], CENSUS[1]))["originals"]
    prior = {
        tuple(row.split("\t")[:2])
        for row in checked_file(root / PRIOR[0], PRIOR[1]).decode().splitlines()
    }
    require(
        len(census) == len({r["ordinal"] for r in census}) == 775 and len(prior) == 176,
        "Different census or prior bindings",
    )
    rows = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked_file(root / INDEX[0], INDEX[1]))
        for case in census:
            n = case["ordinal"]
            if n != CONTROL and not full:
                continue
            identity = db.execute(
                "SELECT occurrence_id,row_sha256 FROM originals WHERE ordinal=?", (n,)
            ).fetchone()
            if identity is None:
                continue
            require(
                identity == (case["occurrence_id"], case["row_sha256"])
                and case["primary_knowledge_source"] == "infores:bacdive",
                f"Different dated original {n}",
            )
            for doi, support, extent in db.execute(
                "SELECT doi,support,json_extract(witnesses,'$.position_extent') "
                "FROM works WHERE ordinal=? ORDER BY doi", (n,)
            ):
                rows.append(
                    dict(
                        ordinal=n,
                        occurrence_id=identity[0],
                        row_sha256=identity[1],
                        census_role=case["census_role"],
                        doi=doi,
                        support=support,
                        position_extent=extent if extent is not None else support,
                        in_prior_minimum=(str(n), doi) in prior,
                    )
                )
    control = [r for r in rows if r["ordinal"] == CONTROL]
    require(
        [r["doi"] for r in control] == ["10.1099/ijs.0.65593-0", "10.1128/msphere.00237-17"]
        and all(r["support"] == "direct_field" and r["in_prior_minimum"] for r in control),
        "Different two-work authored control",
    )
    return dict(
        mode="full" if full else "pilot",
        inputs=dict((INDEX, CENSUS, PRIOR)),
        matched_originals=len({r["ordinal"] for r in rows}),
        matched_works=len({r["doi"] for r in rows}),
        work_pairs=len(rows),
        support_counts=Counter(r["support"] for r in rows),
        previously_documented_pairs=sum(r["in_prior_minimum"] for r in rows),
        controls=control,
        pairs=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["pilot", "full"])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pilot = comparison(args.root, False)
    result = pilot
    if args.mode == "full":
        require(
            protected(args.out / "census-pilot.json") == encode(pilot), "Different saved control"
        )
        result = comparison(args.root, True)
        require(result["controls"] == pilot["pairs"], "Different population control")
    data = encode(result)
    publish(args.out / ("census-" + args.mode + ".json"), data, allow_identical=True)
    print(digest(data))


if __name__ == "__main__":
    main()
