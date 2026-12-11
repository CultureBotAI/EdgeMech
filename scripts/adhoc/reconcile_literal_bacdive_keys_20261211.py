"""Reconcile the frozen #881 literal DOI roster with #898 and the 230 authored case index.

Use the dated M1 evidence root. Save a private one-key Lewin control, then a
compressed metadata-only ledger with the same per-key operation. December 11, 2026.
"""
import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from bacdive_direct_field_population_20261211 import encode, packed, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import ROSTER, read
from partition_eleven_family_literal_dois_20261211 import ORDER
from verify_bacdive_med_completeness_20261210 import digest, require

PILOT = "10.1099/00221287-58-2-189"
RAW = ("bacdive-eleven-roster-partition-20261211/full.json.gz",
       "256a088f83910011ea773add72f55f4a255e4e88a8d924fc49429910e6d1d7f1")
FIELD = ("field-key-text-coverage-898-20261211/observed-field-keys.tsv",
         "9cc7f24d7c3999a09d0fdbbff6c9cecaef19b341f0c6c14303a9e32ec6350ad3")
AUTHORED = ("authored-229-direct-field-text-20261211/bindings.tsv",
            "16db7ad0f429705ac8a4399bc4f14aeaf59357783d9fd1a3a5d14262ae8b2f5f")
ADDITION = ("task101-citation-attachment-230-20261211/verified/direct-addition.tsv",
            "321573115c16d52eeacb5fe45b3e00c9a797175ee165aadb68578f6f64fca4b2")
MANIFEST = ("all-bacdive-doi-locators/full/manifest.json",
            "89b8c8ecf7001752a3b79f6e5ce720922f6dc2d80895bfae226a29b3120251a6")
MENTIONS = ("all-bacdive-doi-locators/full/mentions.parquet",
            "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa")
TEXT_GAPS = ("non-dataset-abstract-coverage-20261211/two-without-article-abstract-or-correction-text.txt",
             "8fb9ee9c9a4ba17bc363927eb445e6a3f0bc799d9d859a1e8ee35a99bf9add05")
TEXT_SCOPE = ("non-dataset-abstract-coverage-20261211/remaining-three.txt",
              "4f6c86dda901273c561817f065ade23abcd20b03d33ab92777f31f367105647c")
TEXT_PROVENANCE = ("non-dataset-abstract-coverage-20261211/READBACK.md",
                   "79b237da833572bd324ffc95d4a1d9efa99bac74ee0a1f18e5e212045163a40e")
INPUTS = dict([ROSTER, RAW, FIELD, AUTHORED, ADDITION, MANIFEST, MENTIONS, TEXT_GAPS, TEXT_SCOPE, TEXT_PROVENANCE])


def tsv(root, object_pin):
    return [line.split("\t") for line in read(root, object_pin).decode().splitlines()]


def typed_counts(root, pilot_only):
    table = pq.read_table(pa.BufferReader(read(root, MENTIONS)), columns=["normalized_doi", "role"])
    if pilot_only:
        table = table.filter(pc.equal(table["normalized_doi"], PILOT))
    grouped = table.group_by(["normalized_doi", "role"]).aggregate([("role", "count")])
    counts = defaultdict(dict)
    for key, role, count in zip(*(grouped[name].to_pylist() for name in grouped.column_names)):
        require(role in ("reference_doi", "bibliography_doi"), "Unexpected raw DOI source")
        counts[key][role] = count
    return counts


def key_row(raw, typed, field, case_ordinals, gaps, secondary):
    doi = raw["doi"]
    roles = raw["raw_mentions"]
    require(roles and roles.keys() <= set(ORDER) and all(n > 0 for n in roles.values()), "Unknown raw role")
    strongest = next(role for role in ORDER if role in roles)
    require(strongest == raw["strongest_raw_role"], "Strongest raw role differs")
    bibliography = roles.get("bibliography", 0)
    require(typed.get("bibliography_doi", 0) == bibliography
            and typed.get("reference_doi", 0) == sum(roles.values()) - bibliography, "Typed counts differ")
    mapped = field[0] if field else "unmapped"
    require(mapped in ("qualified", "alternative_only", "unmapped"), "Unexpected field status")
    linked = "qualified" if case_ordinals else mapped
    if raw["straininfo_dataset"]:
        require(linked == "unmapped" and doi not in gaps | secondary, "Conflicting dataset evidence")
        partition, text = "registered_straininfo_dataset", "dataset_registration"
    else:
        partition = "mapped_or_case_linked" if linked != "unmapped" else "remaining_" + strongest
        text = "observed_text"
        if doi in gaps:
            text = "relevant_text_unverified"
        elif doi in secondary:
            text = "secondary_index_abstract_only"
    if field:
        expected_text = {"observed_earlier_inventory": "observed_text", "observed_openalex_addition": "observed_text",
                         "observed_secondary_index_only": "secondary_index_abstract_only",
                         "work_without_measured_article_or_chapter_text": "relevant_text_unverified"}
        require(expected_text[field[1]] == text, "Field and inventory text status differ")
    return dict(doi=doi, partition=partition, strongest_raw_role=strongest, raw_mentions=roles,
                typed_mentions=typed, field_map_status=mapped, case_direct_ordinals=sorted(case_ordinals),
                strongest_field_status=linked, source_availability=text)


def run(root, out, verified_pilot):
    originals = json.loads(gzip.decompress(read(root, RAW)))["rows"]
    fields = {doi: (status, extent) for doi, status, extent in tsv(root, FIELD)}
    cases = defaultdict(list)
    for row in tsv(root, AUTHORED) + tsv(root, ADDITION):
        cases[row[7]].append(int(row[0]))  # Literal field DOI; column 9 is the acquisition identity.
    gaps = set(read(root, TEXT_GAPS).decode().splitlines())
    critical = set(read(root, TEXT_SCOPE).decode().splitlines())
    read(root, TEXT_PROVENANCE)
    require(gaps < critical and len(critical - gaps) == 1, "Unexpected secondary-only cohort")
    counts = typed_counts(root, verified_pilot is None)
    by_doi = {row["doi"]: row for row in originals}

    def make(doi):
        return key_row(by_doi[doi], counts[doi], fields.get(doi), cases.get(doi, []), gaps, critical - gaps)

    canary = make(PILOT)
    require(canary["strongest_field_status"] == "qualified" and canary["field_map_status"] == "unmapped"
            and canary["case_direct_ordinals"] == [6916286, 6916392, 6916420, 6916438, 6916447]
            and canary["typed_mentions"] == {"reference_doi": 1}, "Lewin single-key comparison differs")
    if verified_pilot is None:
        data = encode(canary)
    else:
        require(protected(verified_pilot) == encode(canary), "Saved Lewin pilot differs")
        roster = gzip.decompress(read(root, ROSTER)).decode().splitlines()
        manifest = json.loads(read(root, MANIFEST))["mentions"]
        require(roster == sorted(by_doi) and len(originals) == len(roster) == manifest["distinct_doi_keys"]
                and set(roster) == counts.keys() and (fields.keys() | cases.keys() | critical) <= counts.keys(),
                "Source populations disagree")
        rows = [make(doi) for doi in roster]
        typed = Counter()
        groups = defaultdict(Counter)
        sources = defaultdict(Counter)
        for row in rows:
            typed.update(row["typed_mentions"])
            group = groups[row["partition"]]
            mentions = sum(row["typed_mentions"].values())
            group["keys"] += 1
            group["raw_mentions"] += mentions
            group[row["source_availability"]] += 1
            group[row["strongest_field_status"]] += 1
            source = sources[row["source_availability"]]
            source["keys"] += 1
            source["raw_mentions"] += mentions
        require(typed == manifest["role_counts"] and sum(typed.values()) == manifest["rows"]
                and manifest["sha256"] == MENTIONS[1], "Frozen raw mention total differs")
        report = dict(inputs=INPUTS, pilot=canary, raw_mention_counts=typed, partition=groups,
                      literal_keys=len(rows), source_availability=sources, rows=rows, new_assessments=0)
        data = packed(encode(report), 6)
    publish(out, data)
    require(protected(out) == data, "Saved ledger differs")
    print(digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.out, args.verified_pilot)
