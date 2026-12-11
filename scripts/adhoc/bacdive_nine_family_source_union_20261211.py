"""Combine the frozen seven-family, LPSN and NCBI citation maps. 2026-12-11.

Write one private original control or an aggregate with per-key family incidences.
Taxon bibliographies, record-version DOIs and field database citations retain
their separate roles. Inputs are local artifacts of #858, #864 and #865.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import bacdive_seven_family_key_union_20261211 as seven
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import digest, require

SEVEN = ("bacdive-seven-family-doi-union-20261211/full.json",
         "59b4081cc9db3896e948beeb54f0fa10f431ea3d66048748a12be870cf2ae388")
LPSN = ("bacdive-lpsn-strain-sources-20261211/full.json.gz",
        "222aa11ba2c4330f31c390e169cd8df73a18c9fe7aa015aeacd517f564616bb4")
TAXID = ("bacdive-direct-taxid-citations-20261211/verified/full.json.gz",
         "57fa5efece3b6f090c56e28cca92ed21d0be88fe99dc0be255b28100f2932418")
PILOT = ("bacdive-direct-taxid-citations-20261211/verified/pilot.json.gz",
         "bfe54dde67a04b88fa0d663f04a4e2f110ca4289f58d3ce6a31fc80ef4acbdad")
DATABASE = "10.1099/ijsem.0.004332"
SIZES = dict(seven.SIZES, lpsn=62096, taxid=99381)
DIRECT, COMMON, ANY = seven.DIRECT, seven.COMMON, seven.ANY


def compressed(root, source):
    return json.loads(gzip.decompress(seven.read(root, source)))


def taxid_fields(row):
    return {column + "_" + role: set(row[column + "_field_identifiers"][role])
            for column in ("numeric", "name") for role in ("doi", "registry_doi")}


def case(doc, row):
    fields = taxid_fields(row)
    raw = doc["raw_records"][str(row["record_index"])]
    require(raw["bacdive_id"] == row["bacdive_id"], "Raw record mismatch")
    index, = row["exact_species_indices"]
    link, = raw["classification"][index]["links"]
    item, = link["entries"]
    values = {raw["record_doi_inventory"][k]["doi"] for k in item["doi_indices"]}
    require(link["resolution"] == "unique" and values == fields["name_doi"]
            and len(values) == 1 and not fields["numeric_doi"], "Pilot field evidence differs")
    return {**{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "target", "record_index")},
            "classification_reference": link["pointer"], "reference_item": item["pointer"],
            "direct_source_keys": sorted(set.union(*fields.values())),
            "target_citation_ids": [c["cit_id"] for c in doc["taxa"][row["target"]]["citations"]]}


class Combined:
    def __init__(self, roster):
        self.roster = roster
        self.ordinals = set()
        self.occurrences = set()
        self.coverage = defaultdict(Counter)
        self.keys = defaultdict(dict)

    def add(self, family, row, direct, common, possible):
        ordinal = row["ordinal"]
        urn = row["occurrence_id"]
        prefix = "urn:kg-microbe:occurrence:v1:"
        require(urn.startswith(prefix) and len(urn) == len(prefix) + 64, "Malformed occurrence ID")
        identity = bytes.fromhex(urn[len(prefix):])
        require(ordinal not in self.ordinals and identity not in self.occurrences,
                "Duplicate physical ordinal or occurrence ID across enrolled rows")
        require(direct | common <= possible <= self.roster, "Field DOI outside literal roster")
        self.ordinals.add(ordinal)
        self.occurrences.add(identity)
        counts = self.coverage[family]
        counts["originals"] += 1
        counts["without_candidate_key"] += not possible
        counts["possible_only"] += bool(possible and not (direct | common))
        for role, keys in ((DIRECT, direct), (COMMON, common), (ANY, possible)):
            counts[role] += bool(keys)
            for key in keys:
                self.keys[key].setdefault(family, Counter())[role] += 1

    def totals(self):
        counts = {}
        for key, families in self.keys.items():
            counts[key] = sum(families.values(), Counter())
        return seven.summarize(counts)


def first_seven(root, joined):
    previous = json.loads(seven.read(root, SEVEN))
    for row in seven.lines(root, seven.FOUR):
        keys = set(row["direct_dois"])
        joined.add(row["transform"], row, keys, set(), keys)
    for row in compressed(root, seven.LOCATION_FULL)["rows"]:
        require(not row["qualified_field_dois"], "Changed location field attribution")
        joined.add("location", row, set(), set(), set())
    for name, source in (("activity", seven.ACTIVITY), ("observation", seven.OBSERVATION)):
        for record in seven.lines(root, source):
            for row in record["originals"]:
                joined.add(name, row, *seven.candidates(row))
    require(joined.keys == previous["keys"] and joined.totals() == previous["counts"]
            and previous["eligible_by_family"] == seven.SIZES, "Seven-family replay differs")
    return previous["counts"]


def compare_scope(keys, roster):
    return {"distinct": len(keys), "literal_roster": len(keys & roster), "outside": len(keys - roster)}


def lpsn_family(root, joined):
    doc = compressed(root, LPSN)
    contexts = {"target_publication": set(), "target_list": set()}
    for row in doc["originals"]:
        keys = set(row["unique_field_owner_doi_keys"])
        require(keys == {DATABASE}, "Changed database role")
        joined.add("lpsn", row, keys, set(), keys)
        target = doc["lpsn_sources"][row["target"]]
        for role, column in (("target_publication", "publication_doi"), ("target_list", "ijsem_list_doi")):
            if target.get(column):
                contexts[role].add(target[column].lower())
    return {role: compare_scope(keys, joined.roster) for role, keys in contexts.items()}


def ncbi_family(root, joined, pilot):
    doc = compressed(root, TAXID)
    fields, contexts = defaultdict(Counter), defaultdict(set)
    with_target_citation = 0
    seen = 0
    for row in doc["originals"]:
        if row["ordinal"] == pilot["ordinal"]:
            require(case(doc, row) == pilot, "Expanded TaxID row differs from saved pilot")
            seen += 1
        groups = taxid_fields(row)
        keys = set.union(*groups.values())
        joined.add("taxid", row, keys, set(), keys)
        for role, vals in groups.items():
            fields[role].update(vals)
        with_target_citation += bool(doc["taxa"][row["target"]]["citations"])
    require(seen == 1, "Missing or repeated TaxID control")
    for record in doc["raw_records"].values():
        for item in record["record_doi_inventory"]:
            contexts[item["role"]].add(item["doi"])
    contexts["record_typed_union"] = contexts["reference_doi"] | contexts["bibliography_doi"]
    require(contexts["record_typed_union"] == joined.roster, "Changed record-wide roster scope")
    contexts["native_target_citation_literals"] = {v["key"] for c in doc["citations"].values()
                                                   for v in c["doi_literals"]}
    return {"field_key_original_counts": fields, "originals_with_target_citation": with_target_citation,
            "context_keys": {role: compare_scope(keys, joined.roster) for role, keys in contexts.items()}}


def run(root, output, verified):
    doc = compressed(root, PILOT)
    row, = doc["originals"]
    pilot = case(doc, row)
    if verified is None:
        publish(output, encode(pilot))
        return
    require(protected(verified) == encode(pilot), "Persisted one-original control differs")
    roster = set(gzip.decompress(seven.read(root, seven.ROSTER)).decode().splitlines())
    require(len(roster) == 84671, "Changed typed roster")
    joined = Combined(roster)
    first = first_seven(root, joined)
    lpsn = lpsn_family(root, joined)
    eight = joined.totals()
    ncbi = ncbi_family(root, joined, pilot)
    require({k: c["originals"] for k, c in joined.coverage.items()} == SIZES, "Family count differs")
    enrolled = len(joined.ordinals)
    require(enrolled == len(joined.occurrences) == sum(SIZES.values()), "Disjointness mismatch")
    totals = joined.totals()
    report = dict(eligible_primary_bacdive=4518786, distinct_ordinals=enrolled, distinct_occurrence_ids=enrolled,
                  outside_nine=4518786-enrolled, keys=joined.keys, per_family_originals=joined.coverage,
                  field_key_totals={"seven": first, "eight": eight, "nine": totals},
                  roster_without_any_field_key=len(roster)-totals[ANY], database_field_doi=DATABASE,
                  native_lpsn_context=lpsn, taxid_sources=ncbi, pilot=pilot, scientific_assessments_added=0,
                  inputs=dict([SEVEN, LPSN, TAXID, PILOT, seven.ROSTER, seven.FOUR,
                               seven.LOCATION_FULL, seven.ACTIVITY, seven.OBSERVATION]))
    body = encode(report)
    publish(output, body)
    require(protected(output) == body, "Published union differs")
    print(digest(body))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    a = p.parse_args()
    run(a.root, a.out, a.verified_pilot)


if __name__ == "__main__":
    main()
