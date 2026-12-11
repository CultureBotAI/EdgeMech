"""Compare the 2026-12-10 #730 field witnesses to the 2026-12-11 #934 DOI ledger.

Private inputs also include the frozen literal roster and the Task104 physical census.
Write the real 160219 pilot first, reopen it, then project bibliography and identity only.
"""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish
from bactotraits_native_citations_20261210 import SOURCE
from lookup_release_bacdive_citations_20261209 import MEMBER, checked, digest
from measure_bactotraits_native_citations_20261210 import PILOT, PILOT_SHA, SINGLE_SHA

NATIVE = "bactotraits-native-citation-lookup-20261210"
FULL = "e06226a43d651346f642fa2a2b84357fb9fdb5ee201262d7d4bfe459d31963d8"
LEDGER = (
    "bacdive-literal-source-ledger-236-20261211/full.json.gz",
    "e68ba14bef02f55318cf6aed3231e55687ea31ea5bd53f5781c4ea23f8ff5554",
)
CENSUS = (
    "task104-census-237-20261211/handoff/exact-728.tsv",
    "009b3c53761a017b8e4754f6d35c6cc3e163db415d780203ff6536efd3ea27c8",
)
ROSTER = (
    "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
    "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0",
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def load_common(root):
    ledger = json.loads(gzip.decompress(checked(root / LEDGER[0], LEDGER[1])))
    literal = gzip.decompress(checked(root / ROSTER[0], ROSTER[1])).decode().splitlines()
    index = {r["doi"]: r for r in ledger["rows"]}
    require(literal == list(index) and len(index) == 84671, "Ledger and literal roster differ")
    statuses = Counter(row["strongest_field_status"] for row in index.values())
    require(
        statuses == {"qualified": 3365, "alternative_only": 4, "unmapped": 81302},
        "Wrong dated source-map baseline",
    )
    census = {}
    for line in checked(root / CENSUS[0], CENSUS[1]).decode().splitlines():
        ordinal, urn, sha, role = line.split("\t")
        census[int(ordinal)] = (urn, sha, role)
    require(len(census) == 728, "Wrong physical census")
    return index, census


def project(native, index, census):
    fields, cases, reviewed = [], [], {}
    counts = Counter()
    key_uses = Counter()
    context_keys = set()
    rows = native["rows"]
    require(len({r["ordinal"] for r in rows}) == len(rows), "Duplicate physical original")
    for row in rows:
        n = row["ordinal"]
        keys, context = set(row["field_typed_keys"]), set(row["record_typed_keys"])
        require(
            row["scope_disposition"] == "eligible" and keys <= context <= index.keys(),
            "Unexpected field, record or eligibility scope",
        )
        context_keys.update(context)
        if n in census:
            uid, sha, role = census[n]
            require((uid, sha) == (row["occurrence_id"], row["row_sha256"]), "Physical mismatch")
            reviewed[n] = dict(role=role, field_doi_count=len(keys), record_doi_count=len(context))
        if context:
            counts["with_record_doi"] += 1
        if not keys:
            continue
        refs = row["field_references"]
        require(keys == {key for ref in refs for key in ref["typed_keys"]}, "Field links differ")
        cases.append(
            dict(
                ordinal=n,
                occurrence_id=row["occurrence_id"],
                row_sha256=row["row_sha256"],
                producer_row_sha256=row["producer_row_sha256"],
                native_row_sha256=row["native_row_sha256"],
            )
        )
        for ref in refs:
            for key in sorted(set(ref["typed_keys"])):
                fields.append(
                    dict(
                        ordinal=n,
                        doi=key,
                        reference_pointer=ref["item"],
                        reference_id=ref["reference_id"],
                        source_field_pointer_sha256=digest(ref["field"].encode()),
                    )
                )
        for key in keys:
            key_uses[key] += 1
            if n in index[key]["case_direct_ordinals"]:
                counts["prior_authored_direct_original_key_pairs"] += 1
    crosswalk = {
        k: dict(
            originals=v,
            prior_field_status=index[k]["strongest_field_status"],
            prior_partition=index[k]["partition"],
            raw_mentions=sum(index[k]["raw_mentions"].values()),
        )
        for k, v in sorted(key_uses.items())
    }
    status = Counter(item["prior_field_status"] for item in crosswalk.values())
    pairs = sum(key_uses.values())
    summary = dict(
        source_originals=len(rows),
        originals_with_record_doi=counts["with_record_doi"],
        originals_with_field_doi=len(cases),
        originals_with_record_doi_only=counts["with_record_doi"] - len(cases),
        distinct_field_keys=len(crosswalk),
        distinct_record_keys=len(context_keys),
        distinct_keys_only_in_record_context=len(context_keys - key_uses.keys()),
        original_doi_pairs=pairs,
        field_reference_doi_links=len(fields),
        field_key_prior_status=dict(status),
        prior_authored_direct_original_key_pairs=counts["prior_authored_direct_original_key_pairs"],
        pairs_outside_prior_authored_direct_column=pairs
        - counts["prior_authored_direct_original_key_pairs"],
        reviewed_source_originals=len(reviewed),
        reviewed_with_field_doi=sum(r["field_doi_count"] > 0 for r in reviewed.values()),
        reviewed_with_record_doi_only=sum(
            r["record_doi_count"] > 0 and not r["field_doi_count"] for r in reviewed.values()
        ),
        reviewed_without_record_doi=sum(not r["record_doi_count"] for r in reviewed.values()),
        projected_qualified_keys=3365 + status["alternative_only"] + status["unmapped"],
        projected_any_keys=3369 + status["unmapped"],
        raw_bacdive_mentions_on_field_keys=sum(item["raw_mentions"] for item in crosswalk.values()),
    )
    return dict(
        summary=summary,
        field_originals=cases,
        field_links=fields,
        doi_crosswalk=crosswalk,
        reviewed_source_originals=reviewed,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    phase = cli.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    index, census = load_common(args.root)
    earlier = args.root / NATIVE
    one = json.loads(gzip.decompress(checked(earlier / "canary-732.json.gz", PILOT_SHA)))
    original = json.loads(checked(earlier / "ordinary-native.json", SINGLE_SHA))
    (row,) = one["rows"]
    require(
        row["ordinal"] == original["ordinal"] == PILOT
        and all(row[k] == original[k] for k in ("occurrence_id", "row_sha256"))
        and row["field_references"] == original["bactotraits_native"]["field_references"]
        and row["field_typed_keys"] == ["10.1099/00207713-45-2-297"],
        "Ordinary pilot differs",
    )
    pins = dict(
        roster=ROSTER[1],
        source_map=LEDGER[1],
        physical_census=CENSUS[1],
        source_pilot=PILOT_SHA,
        ordinary_pilot=SINGLE_SHA,
    )
    pilot = dict(
        primary_source=SOURCE,
        native_map_date="2026-12-10",
        ledger_date="2026-12-11",
        ledger_authored_originals=236,
        ledger_physical_originals=727,
        physical_census_originals=728,
        inputs=pins,
        **project(one, index, census),
    )
    if args.pilot:
        publish(args.out, encoded(pilot), allow_identical=True)
        return
    require(args.verified_pilot.read_bytes() == encoded(pilot), "Persisted pilot differs")
    full = json.loads(gzip.decompress(checked(earlier / "full-732.json.gz", FULL)))
    require(
        full["release_member_sha256"] == MEMBER
        and full["ordinary_pilot_sha256"] == SINGLE_SHA
        and [r for r in full["rows"] if r["ordinal"] == PILOT] == [row],
        "Full source pilot differs",
    )
    projected = project(full, index, census)
    summary = projected["summary"]
    require(
        (
            summary["source_originals"],
            summary["originals_with_field_doi"],
            summary["distinct_field_keys"],
            summary["distinct_record_keys"],
        )
        == (87856, 3604, 383, 19619),
        "Unexpected count scope",
    )
    result = dict(pilot, **projected)
    result["inputs"] = dict(pins, full_source_map=FULL, verified_pilot=digest(encoded(pilot)))
    publish(
        args.out, gzip.compress(encoded(result), compresslevel=9, mtime=0), allow_identical=True
    )


if __name__ == "__main__":
    main()
