"""Join the #870 and #871 citation maps with the physical 712-original census, 2026-12-11.

Write an authenticated one-original control before the ten-family comparison.
Each census match requires the September ordinal, occurrence identifier and row hash.
"""
import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import bacdive_nine_family_source_union_20261211 as nine
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import digest, require

seven = nine.seven
NINE = ("bacdive-nine-family-source-union-20261211/full.json",
        "e28d3ef2572964c43b24e505bfb8376e790d8a82701b989f83945b4e3b7c0375")
COLLECTION = ("bacdive-collection-taxid-citations-20261211/verified-872/full.json.gz",
              "70140d82dd4ab1d552ae4470d420fce113f9feba040c5578cb6b63e3593a4edb")
CONTROL = ("bacdive-collection-taxid-citations-20261211/verified-872/pilot.json.gz",
           "389f5366c0ca28b9818654953525397c2203934d670754f1b825fb4dc0b0cc37")
LEDGER = ("task93-census-221-20261211/exact-712.tsv",
          "7bc60d7c614af630d2f95890b2f99e0654820e15dd723f020bb4ef32b8088547")
FAMILY = "collection_to_taxid"
ID = ("ordinal", "occurrence_id", "row_sha256")
STRICT = ("strict_deposit", "strict_name", "strict_numeric", "strict_name_registry")


class CensusJoin(nine.Combined):
    def __init__(self, roster, ledger):
        super().__init__(roster)
        self.by_ordinal = {}
        self.urns = set()
        self.hashes = set()
        self.matches = []
        for line in ledger.decode().splitlines():
            n, urn, sha, status = line.split("\t")
            ordinal = int(n)
            require(ordinal not in self.by_ordinal and urn not in self.urns and sha not in self.hashes,
                    "Duplicate physical census identity")
            self.by_ordinal[ordinal] = (urn, sha, status)
            self.urns.add(urn)
            self.hashes.add(sha)

    def add(self, family, row, direct, common, possible):
        ordinal, urn, sha = (row[k] for k in ID)
        if ordinal in self.by_ordinal or urn in self.urns or sha in self.hashes:
            saved = self.by_ordinal.get(ordinal)
            require(saved is not None and saved[:2] == (urn, sha), "Partial census identity collision")
            self.matches.append(dict(family=family, evidence=saved[2], **{k: row[k] for k in ID}))
        super().add(family, row, direct, common, possible)

    def census_report(self):
        census = Counter(r[2] for r in self.by_ordinal.values())
        require(census == {"authored": 220, "authored_and_historical": 1, "historical_only": 487,
                           "reported_only": 4}, "Changed census enrollment")
        by_family = defaultdict(Counter)
        counts = Counter()
        for r in self.matches:
            counts[r["evidence"]] += 1
            by_family[r["family"]][r["evidence"]] += 1
        return dict(ledger=census, matches_by_role=counts, matches_by_family=by_family,
                    outside_ten=census - counts, match_count=len(self.matches),
                    matches=sorted(self.matches, key=lambda r: r["ordinal"]))


def fields(row, rank):
    owners = row["deposit_citation_owners"]
    roles = {"strict_deposit": {k for owner in owners for k in owner["strict_doi"]},
             "possible_deposit": {k for owner in owners for k in owner["possible_doi"]},
             "rank_fallback": set(rank.get("unique_rank_doi", [])),
             "rank_fallback_registry": set(rank.get("unique_rank_registry", []))}
    for role in ("strict_name", "strict_numeric", "strict_name_registry"):
        roles[role] = set(row[role + "_doi"])
    require(roles["strict_deposit"] <= roles["possible_deposit"], "Missing possible deposit key")
    return roles


def case(doc, row):
    owner, = row["deposit_citation_owners"]
    match, = owner["matches"]
    item, = match["items"]
    ref, = item["candidates"]
    roles = fields(row, doc["rank_fallback"].get(str(row["ordinal"]), {}))
    key, = roles["strict_deposit"]
    require(row["qualified_single_owner"] and owner["resolution"] == "complete"
            and match["status"] == "unique_reference_items" and item["id"] == str(match["raw_ids"][0])
            and len(match["raw_ids"]) == 1 and {x[1] for x in ref["typed_doi"]} == {key}
            and roles["strict_name"] == {key} and not roles["strict_numeric"],
            "Different physical canary or field reference")
    taxon = doc["taxa"][row["target"].removeprefix("NCBITaxon:")]
    return dict(**{k: row[k] for k in ID}, producer=row["producer"], record_index=owner["index"],
                field=match["field"], field_ref=match["ref_pointer"], literal_ref=match["raw_ids"][0],
                item=ref["item"], doi_pointer=ref["typed_doi"][0][0], target=row["target"],
                fields={k: sorted(v) for k, v in roles.items()},
                native_target_citations=[c["cit_id"] for c in taxon["citations"]])


def replay_nine(root, joined, prior):
    seven_counts = nine.first_seven(root, joined)
    lpsn = nine.lpsn_family(root, joined)
    eight_counts = joined.totals()
    taxid = nine.ncbi_family(root, joined, prior["pilot"])
    require(prior["field_key_totals"] == {"seven": seven_counts, "eight": eight_counts,
                                          "nine": joined.totals()}
            and prior["native_lpsn_context"] == lpsn and prior["taxid_sources"] == taxid
            and prior["keys"] == joined.keys and prior["per_family_originals"] == joined.coverage
            and len(joined.ordinals) == prior["distinct_ordinals"]
            and len(joined.occurrences) == prior["distinct_occurrence_ids"],
            "The verified nine-family comparison changed")


def add_collection(root, joined, pilot):
    doc = nine.compressed(root, COLLECTION)
    role_keys = defaultdict(Counter)
    role_originals = Counter()
    rank_increment = Counter()
    census_pilot_count = 0
    for row in doc["originals"]:
        rank = doc["rank_fallback"].get(str(row["ordinal"]), {})
        roles = fields(row, rank)
        if row["ordinal"] == pilot["ordinal"]:
            require(case(doc, row) == pilot, "Expanded original differs from the verified control")
            census_pilot_count += 1
        strict = set.union(*(roles[k] for k in STRICT))
        possible = strict | roles["possible_deposit"]
        joined.add(FAMILY, row, strict, set(), possible)
        fallback = roles["rank_fallback"] | roles["rank_fallback_registry"]
        for level, base in (("strict", strict), ("possible", possible)):
            rank_increment[level + "_originals_with_key_only_via_rank"] += bool(fallback and not base)
        for name, values in roles.items():
            role_keys[name].update(values)
            role_originals[name] += bool(values)
    require(census_pilot_count == 1, "Missing or repeated collection original")
    summary = doc["summary"]
    for role in (*STRICT, "possible_deposit", "rank_fallback", "rank_fallback_registry"):
        require(role_originals[role] == summary["original_counts"][role + "_doi"]
                and len(role_keys[role]) == summary["distinct_keys"][role]["total"],
                "Role differs from the verified collection report")
    return dict(field_key_original_counts=role_keys, originals_by_field_role=role_originals,
                additional_originals_if_rank_fallback_included=rank_increment,
                measured_rank_fallback_originals=len(doc["rank_fallback"]),
                source_roles=summary["distinct_keys"], native_target_memberships=summary["native_taxid_citation_memberships"],
                originals_with_target_citation=summary["original_counts"]["native_citation"],
                excluded_other_producer=len(doc["excluded_other_source"]))


def run(root, output, verified):
    one = nine.compressed(root, CONTROL)
    row, = one["originals"]
    pilot = case(one, row)
    if verified is None:
        result = pilot
    else:
        require(protected(verified) == encode(pilot), "Persisted original control differs")
        prior = json.loads(seven.read(root, NINE))
        raw_keys = gzip.decompress(seven.read(root, seven.ROSTER)).decode().splitlines()
        roster = set(raw_keys)
        require(len(raw_keys) == len(roster) == 84671, "Changed roster")
        joined = CensusJoin(roster, seven.read(root, LEDGER))
        replay_nine(root, joined, prior)
        before = joined.totals()
        before_direct = {k for k, fs in joined.keys.items() if any(c.get(nine.DIRECT) for c in fs.values())}
        before_any = set(joined.keys)
        collection = add_collection(root, joined, pilot)
        sizes = {**nine.SIZES, FAMILY: 151558}
        require({k: v["originals"] for k, v in joined.coverage.items()} == sizes
                and len(joined.ordinals) == len(joined.occurrences) == sum(sizes.values()),
                "Ten-family enrollment differs")
        after = joined.totals()
        after_direct = {k for k, fs in joined.keys.items() if any(c.get(nine.DIRECT) for c in fs.values())}
        ranked = set(collection["field_key_original_counts"]["rank_fallback"])
        ranked.update(collection["field_key_original_counts"]["rank_fallback_registry"])
        require(ranked <= roster, "Rank fallback key absent from the literal roster")
        result = dict(pilot=pilot, eligible_primary_bacdive=prior["eligible_primary_bacdive"],
                      distinct_ordinals=len(joined.ordinals), distinct_occurrence_ids=len(joined.occurrences),
                      outside_ten=prior["eligible_primary_bacdive"] - len(joined.ordinals),
                      per_family_originals=joined.coverage, keys=joined.keys,
                      field_key_totals={"nine": before, "ten": after},
                      new_direct_or_single_keys=sorted(after_direct - before_direct),
                      new_possible_keys=sorted(set(joined.keys) - before_any),
                      new_keys_if_rank_fallback_included={
                          "direct_or_single": sorted(ranked - after_direct),
                          "any_possible": sorted(ranked - joined.keys.keys())},
                      roster_without_any_field_key=len(roster) - after[nine.ANY],
                      collection_sources=collection, physical_review_overlap=joined.census_report(),
                      scope="Field union includes strict deposit, name, numeric and name-registry. "
                            "Possible deposit is candidate evidence. Rank fallback and native taxon or record "
                            "citations are reported separately.",
                      inputs={**prior["inputs"], **dict([NINE, COLLECTION, CONTROL, LEDGER])},
                      scientific_assessments_added=0)
    body = encode(result)
    publish(output, body)
    require(protected(output) == body, "Persisted report differs")
    print(digest(body))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.out, args.verified_pilot)


if __name__ == "__main__":
    main()
