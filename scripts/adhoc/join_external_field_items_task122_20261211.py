"""Join four externally identified citation items to the 744/253 census, 2026-12-11.

For the #1111 follow-up, read sealed bibliographic identities and exact census
tuples. Write a private JSON result comparing the direct-literal and external routes.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from check_numbered_citation_field_owners_20261211 import CONTROL, PMID_ONLY, read
from verify_bacdive_med_completeness_20261210 import digest, require

EXTERNAL = (
    "numbered-citation-field-owners-20261211/full.json",
    "64b557232d80224a0a3bb0d10d5ff609fb8505260411f555dab6639147c86dbf",
)
TITLES = (
    "portable-native-title-doi-attribution-20261211/three-title-bindings.tsv",
    "ae54bbf114a9c31f62bbd4944fa5132e7eff3dfc9824074370d5ebd2a1544c20",
)
CENSUS = "task122-census-253-20261211/handoff/"
EXACT = (
    CENSUS + "exact-744.tsv",
    "589f6a5e92b263e088d834d962a9c7c240669435547f03f56e6db9c6a71cc3c5",
)
AUTHORED = (
    CENSUS + "authored-253.tsv",
    "df40a483b3fce2758fd5158e72036602b19dcb33bfd99015f14462eaa8eee6b2",
)
ATTACHMENT = "task122-citation-attachment-253-20261211/"
INDEX = (
    ATTACHMENT + "index-744.json",
    "e713b017111fbab32a4493b4acb4958db7212045564e45e1fd6ac66903a1bb8c",
)
BINDINGS = (
    ATTACHMENT + "case-to-work.tsv",
    "12f2ca002633eb5b7f97a1570646cabe753ddb5f7cef851a81da5ab526b9ec0d",
)


def tsv(root, source):
    return csv.reader(io.StringIO(read(root, source).decode()), delimiter="\t")


def external_dois(root):
    titles = csv.DictReader(io.StringIO(read(root, TITLES).decode()), delimiter="\t")
    result = {r["numbered_title_pointer"]: r["doi"] for r in titles}
    ptr = "/63643/Reference/1"
    data = json.loads(gzip.decompress(read(root, PMID_ONLY)))
    (entry,) = [r for r in data["rows"] if r["item_pointer"] == ptr]
    require(
        entry["source_role"] == "reference"
        and entry["pmid"] == "16529380"
        and entry["unambiguous_med_doi"] == "10.1094/mpmi-19-0181",
        "PMID-only identity mismatch",
    )
    result[ptr] = entry["unambiguous_med_doi"]
    require(len(result) == len(set(result.values())) == 4, "External work identities differ")
    return result


def load_census(root):
    exact = {int(n): (urn, sha, role) for n, urn, sha, role in tsv(root, EXACT)}
    authored = {int(n): (urn, sha) for n, urn, sha in tsv(root, AUTHORED)}
    index = json.loads(read(root, INDEX))
    projected = {
        r["ordinal"]: (r["occurrence_id"], r["row_sha256"], r["census_role"])
        for r in index["originals"]
    }
    require(
        exact == projected
        and len(exact) == 744
        and len(authored) == 253
        and authored
        == {
            n: row[:2]
            for n, row in exact.items()
            if row[2] in {"authored", "authored_and_historical"}
        },
        "Independent census and authored tuples differ",
    )
    by_case = defaultdict(list)
    for n, key, work in tsv(root, BINDINGS):
        require(int(n) in authored, "Literal binding outside the authored cohort")
        by_case[int(n)].append((key, work))
    counts = dict(
        direct_originals=len(by_case),
        field_bindings=sum(map(len, by_case.values())),
        literal_doi_keys=len({key for bindings in by_case.values() for key, _ in bindings}),
        acquisition_works=len({work for bindings in by_case.values() for _, work in bindings}),
    )
    require(
        counts == {key: int(value) for key, value in index["direct_field_counts"].items()}
        and (len(by_case), counts["field_bindings"]) == (141, 143),
        "Literal baseline differs",
    )
    return exact, by_case, counts


def compare(row, doi, exact, bindings):
    n, sha = row["ordinal"], row["row_sha256"]
    require(
        not row["unresolved_position"]
        and row["exact_item_positions"] == row["positions"] > 0
        and row["ambiguous_item_positions"] == 0,
        "Unproven item in the supplied positive set",
    )
    census = exact.get(n)
    require(census is None or census[1] == sha, "Ordinal exists with a different physical digest")
    own = bindings.get(n, [])
    return dict(
        ordinal=n,
        row_sha256=sha,
        citation_pointer=row["citation_pointer"],
        external_doi=doi,
        census_role=census[2] if census else "outside",
        existing_literal_keys=sorted({key for key, _ in own}),
        same_literal_field_doi=any(key == doi for key, _ in own),
        same_reconciled_field_work=any(doi in (key, work) for key, work in own),
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()

    works = external_dois(args.root)
    exact, by_case, baseline = load_census(args.root)
    rows = json.loads(read(args.root, EXTERNAL))["rows"]
    require(
        len(rows) == len({r["ordinal"] for r in rows}) == 36, "Unexpected external-original scope"
    )
    (unit,) = [r for r in rows if r["ordinal"] == CONTROL]
    control = compare(unit, works[unit["citation_pointer"]], exact, by_case)
    result = dict(
        inputs=dict([EXTERNAL, TITLES, PMID_ONLY, EXACT, AUTHORED, INDEX, BINDINGS]),
        literal_baseline=baseline,
        control=control,
    )
    if args.verified_pilot:
        require(protected(args.verified_pilot) == encode(result), "Saved control differs")
        joined = [compare(r, works[r["citation_pointer"]], exact, by_case) for r in rows]
        matches = [r for r in joined if r["census_role"] != "outside"]
        authored = [
            r for r in matches if r["census_role"] in {"authored", "authored_and_historical"}
        ]
        added = [r for r in authored if not r["same_reconciled_field_work"]]
        result.update(
            rows=joined,
            census_membership=Counter(r["census_role"] for r in joined),
            same_literal_authored=sum(r["same_literal_field_doi"] for r in authored),
            same_work_authored=sum(r["same_reconciled_field_work"] for r in authored),
            additional_authored_work_bindings=len(added),
            additional_authored_originals_without_prior_binding=sum(
                not r["existing_literal_keys"] for r in added
            ),
        )
    publish(args.out, encode(result))
    require(protected(args.out) == encode(result), "Saved readback differs")
    print(digest(encode(result)))


if __name__ == "__main__":
    main()
