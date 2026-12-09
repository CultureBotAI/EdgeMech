"""Join KG-Microbe #2096 subspecies records to the saved EdgeMech #435 assembly graph comparison.

2026-12-09. Authenticated GSS and two private #435 projections in, private JSON
out. The source provides name components. #435 provides graph coordinates and categories.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

GSS = "31cb2ac2d4eaf965a92a02ad28a39cfece141f703b17815b4223ac091ea603f3"
RELATIONS = "b377e40e1210804e29a3ef71892f260c2536e3478de32d8b5b5f656d3745380b"
NODES = "28ac5a61b3e3f05008e3803729e9ba8e07929effc7471538b2e5ecb1e3a5e4fe"
LABEL_AUDIT = "e97802041dc8d437f59df0c2cc4b6bd3a92cdb8ccd9c89c109aa15fc120fb00b"
K24_ORDINAL = 16880055


def labels(data):
    names = {}
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source, strict=True):
            genus, species, sub = (
                row[k].strip() for k in ("genus_name", "sp_epithet", "subsp_epithet")
            )
            if not sub:
                continue
            number = row["record_no"].strip()
            curie = "lpsn:" + number
            if not number.isdecimal() or not genus or not species or curie in names:
                raise ValueError("Duplicate or incomplete GSS subspecies identity")
            names[curie] = dict(
                gss_record_no=number,
                unmarked=" ".join((genus, species, sub)),
                proposed=" ".join((genus, species, "subsp.", sub)),
            )
    return names


def overlap(names, relations, nodes, ordinal=None):
    selected = []
    multiplicity = Counter()
    seen_ordinals, seen_ids = set(), set()
    for entry in relations["results"]:
        original = entry["original"]
        curie = original["subject"]
        if curie not in names or (ordinal is not None and original["ordinal"] != ordinal):
            continue
        if original["ordinal"] in seen_ordinals or original["occurrence_id"] in seen_ids:
            raise ValueError("Duplicate original occurrence")
        seen_ordinals.add(original["ordinal"])
        seen_ids.add(original["occurrence_id"])
        (taxon,) = nodes["nodes"][curie]
        (genome,) = nodes["nodes"][original["object"]]
        (october,) = entry["october_pair_rows"]
        if (
            taxon["category"] != "biolink:OrganismTaxon"
            or genome["category"] != "biolink:Genome"
            or original["predicate"] != "biolink:close_match"
            or original["relation"] != "skos:closeMatch"
            or original["primary_knowledge_source"] != "infores:microbedecoder"
            or (october["subject"], october["object"]) != (original["object"], curie)
            or (october["predicate"], october["relation"]) != ("biolink:in_taxon", "RO:0002162")
            or october["source_record"] != original["source_record"]
            or october["primary_knowledge_source"] != original["primary_knowledge_source"]
        ):
            raise ValueError("Wrong graph binding or recorded category")
        selected.append(
            dict(
                original=original,
                source_label=names[curie],
                september_subject_node=taxon,
                september_object_node=genome,
                october_relation_row=october,
            )
        )
        multiplicity[curie] += 1
    if ordinal is not None and len(selected) != 1:
        raise ValueError("One-case overlap is missing")
    return dict(
        distinct_matching_subspecies=len(multiplicity),
        matching_original_occurrences=len(selected),
        crosswalks_per_matching_subspecies=dict(sorted(Counter(multiplicity.values()).items())),
        results=sorted(selected, key=lambda row: row["original"]["ordinal"]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("gss", "relations", "nodes", "label-audit", "out"):
        parser.add_argument("--" + flag, required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    args = parser.parse_args()
    names = labels(checked(args.gss, GSS))
    relations = json.loads(gzip.decompress(checked(args.relations, RELATIONS)))
    nodes = json.loads(gzip.decompress(checked(args.nodes, NODES)))
    audit = json.loads(checked(args.label_audit, LABEL_AUDIT))
    if (len(names), relations["original_occurrences"], nodes["original_occurrences"]) != (
        910,
        15584,
        15584,
    ):
        raise ValueError("Incorrect source or graph denominator")
    producer, merged = audit["node_tables"]
    if (
        audit["gss_sha256"] != GSS
        or audit["selected_subspecies"] != len(names)
        or merged["sha256"] != nodes["original_node_member_sha256"]
        or any(
            t["matched_ids"] != len(names)
            or t["missing_ids"] != 0
            or t["counts"] != {"unmarked_source_name": len(names)}
            for t in (producer, merged)
        )
    ):
        raise ValueError(
            "Rank-label audit does not cover the original graph and every selected GSS name"
        )
    result = overlap(names, relations, nodes, K24_ORDINAL if args.phase == "canary" else None)
    if args.phase == "canary" and result["results"][0]["original"]["subject"] != "lpsn:37844":
        raise ValueError("Wrong K24 occurrence")
    result.update(
        phase=args.phase,
        gss_sha256=GSS,
        full_relation_projection_sha256=RELATIONS,
        full_node_projection_sha256=NODES,
        original_release=relations["september"],
        original_node_member_sha256=nodes["original_node_member_sha256"],
        october=relations["october"],
        source_subspecies=len(names),
        source_assembly_occurrences=relations["original_occurrences"],
        upstream_rank_label_audit_sha256=LABEL_AUDIT,
        source_label_extent="Forms derived from GSS components; all archived spellings and proposed forms verified by KG-Microbe #2098.",
        october_node_labels_examined=False,
        individual_identity_assessed=False,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )
    if args.phase == "full":
        result["source_subspecies_outside_this_assembly_cohort"] = (
            len(names) - result["distinct_matching_subspecies"]
        )
    data = encoded(result)
    save_once(args.out, data)
    if args.out.is_symlink() or args.out.stat().st_mode & 0o077 or args.out.read_bytes() != data:
        raise ValueError("Private saved overlap differs")
    print(
        digest(data),
        result["distinct_matching_subspecies"],
        result["matching_original_occurrences"],
    )


if __name__ == "__main__":
    main()
