"""Compare one pinned September field map to three earlier metadata inventories.

Inputs are retained local source lookups. Output is a private aggregate and
literal DOI lists by evidence role for the #879 extension, December 11, 2026.
"""
import argparse
import gzip
import json
import os
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode
from bacdive_eleven_family_source_union_20261211 import role_sets
from bacdive_nine_family_source_union_20261211 import ANY, COMMON, DIRECT, compressed
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import ROSTER, candidates, lines, read
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ELEVEN = ("bacdive-eleven-family-source-union-20261211/corrected/full.json",
          "86473df72fe3f81ff2aeabc66db03d6aaada4940ff5c0b3915d5dab2510221dc")
CATEGORY = ("bacdive-catalogue-category-sources-20261211/final/full.json.gz",
            "6aba382a073073335612ddb5abafbbf642d376a4be36ec2c20a14320995db19b")
LOOKUP = Path("bacdive-signed-utilization-field-sources-20261211/verified")
ONE = "1f952fc14187712df819a3a70f95d980b9a3d5d46fd41aff92f6113f30068cde"
ALL = "0be5b41f9a7595577db6a34a6258c97ead23066e0e2d743766fb098d170ae879"
IDENTITY = ("ordinal", "occurrence_id", "row_sha256")


def pinned_baselines(root, variable):
    previous = json.loads(read(root, ELEVEN))
    roles = role_sets(previous["keys"])
    qualified = roles[DIRECT] | roles[COMMON]
    require((len(qualified), len(roles[ANY])) == (3329, 3336), "Eleven-family key totals differ")
    extra_rows = compressed(root, variable)["rows"]
    category = compressed(root, CATEGORY)
    require(len(extra_rows) == 119 and len(category["rows"]) == 503 and all(
        category["counts"][f"with_any_{name}_citation_evidence"] == 0 for name in ("item", "enclosing_kit")
    ), "Comparison source counts differ")
    possible = set().union(*(set(r["doi_possible"]) for r in extra_rows))
    definite = set().union(*(set(r["doi_common"]) for r in extra_rows))
    require(definite <= possible and len(definite) == 35 and len(possible) == 42, "Finite DOI roles differ")
    previous_rows = extra_rows + category["rows"]
    excluded = {field: {r[field] for r in previous_rows} for field in IDENTITY}
    require(all(len(ids) == len(previous_rows) for ids in excluded.values()), "Physical control collision")
    return qualified, roles[ANY], definite, possible, excluded


def key_increments(qualified, possible, prior_qualified, prior_possible):
    return {
        "qualified_added": sorted(qualified - prior_qualified), "any_added": sorted(possible - prior_possible),
        "previous_possible_promoted": sorted((qualified - prior_qualified) & prior_possible),
        "qualified_union": len(qualified | prior_qualified), "any_union": len(possible | prior_possible)
    }


def compare(root, variable, full):
    qualified, previous, variable_q, variable_any, excluded = pinned_baselines(root, variable)
    roster = set(gzip.decompress(read(root, ROSTER)).decode().splitlines())
    require(len(roster) == 84671, "Literal roster size differs")
    roles = {DIRECT: set(), COMMON: set(), ANY: set()}
    filename, pin = ("originals.jsonl.gz", ALL) if full else ("pilot.jsonl.gz", ONE)
    n = 0
    for record in lines(root, (LOOKUP / filename, pin)):
        for row in record["originals"]:
            require(all(row[field] not in excluded[field] for field in IDENTITY), "Physical identity collision")
            for role, keys in zip((DIRECT, COMMON, ANY), candidates(row), strict=True):
                roles[role].update(keys)
            n += 1
    require(n == (323282 if full else 1) and roles[ANY] <= roster, "Cohort or literal roster differs")
    own_q = roles[DIRECT] | roles[COMMON]
    groups = {}
    for label, prior_q, prior_any in (("eleven", qualified, previous),
                                      ("eleven_and_variable", qualified | variable_q, previous | variable_any)):
        groups[label] = key_increments(own_q, roles[ANY], prior_q, prior_any)
    return dict(input_sha256=dict([ELEVEN, CATEGORY, variable, ROSTER, (str(LOOKUP / filename), pin)]),
                controls_checked=dict(variable=119, catalogue_category=503, collisions_by_ordinal_urn_or_row_hash=0),
                new_family_keys={role: len(keys) for role, keys in roles.items()}, originals=n,
                key_comparison=groups, scientific_reviews_added=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--variable-path", required=True, help="Frozen 119-row source path relative to root")
    parser.add_argument("--variable-sha256", required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    var = (args.variable_path, args.variable_sha256)
    control = compare(args.root, var, False)
    report = control
    if args.verified_pilot:
        control_bytes = encode(control)
        require(checked_file(args.verified_pilot, digest(control_bytes)) == control_bytes,
                "Saved pilot comparison differs")
        report = compare(args.root, var, True)
        report["comparison_pilot_sha256"] = digest(control_bytes)
    publish(args.out, encode(report), allow_identical=True)


if __name__ == "__main__":
    os.umask(0o077)
    main()
