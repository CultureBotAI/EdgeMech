"""Compare Madin habitat packet references with the BacDive DOI table, 2026-12-12.

Inputs are the case directory/index, selected ordinals and the portable TSV.gz.
Output is one TSV row per saved compendium group, with literal work-level counts.
This supports the Task157 follow-on source accounting in the EdgeMech review.
"""

import argparse
import csv
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path


def work_counts(table):
    counts = {}
    with gzip.open(table, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            key = row["doi"]
            values = (
                int(row["literal_numbered_reference_mentions"]),
                int(row["literal_bibliography_mentions"]),
            )
            if not key or key != key.strip().lower() or key in counts or min(values) < 0:
                raise ValueError(f"Invalid or duplicate portable DOI entry: {key!r}")
            counts[key] = values
    if not counts:
        raise ValueError("Empty portable DOI table")
    return counts


def citation_rows(case, counts):
    release = case["release"]
    if (release["primary_knowledge_source"], release["predicate"]) != (
        "infores:madin_etal",
        "biolink:has_attribute",
    ):
        raise ValueError("Expected a Madin habitat attribute")
    if release["publications"] != "" or case["producer"]["fields"]["publications"] != "":
        raise ValueError("A release or producer publication requires separate accounting")
    contexts = case["compendium_context_by_literal_isolation_source"]
    if not contexts or not all(contexts.values()):
        raise ValueError("This comparison requires documented compendium groups for each token")
    if set(contexts) != {row["fields"]["Type"] for row in case["mapping_rows"]}:
        raise ValueError("Habitat tokens differ between mapping and compendium context")
    for habitat, groups in contexts.items():
        seen_groups = set()
        for group in groups:
            ref = group["reference_entry"]
            ref_id = group["ref_id"]
            source_group = (group["data_source"], ref_id)
            if source_group in seen_groups:
                raise ValueError(f"Repeated compendium group for {habitat}: {source_group}")
            seen_groups.add(source_group)
            if type(group["matching_records"]) is not int or group["matching_records"] < 1:
                raise ValueError("A compendium group must contain at least one record")
            if ref is not None and ref["ref_id"] != ref_id:
                raise ValueError(f"Wrong reference entry for {ref_id}")
            kind = ref["ref_type"] if ref is not None else ""
            spelling = ref["reference"] if ref is not None else ""
            key = ""
            status = "missing_reference_entry" if ref is None else "other_identifier"
            if kind == "doi":
                key = re.sub(
                    r"^(?:https?://)?(?:dx\.)?doi\.org/", "", spelling.strip(), flags=re.IGNORECASE
                ).lower()
                if not re.fullmatch(r"10\.[0-9]{4,9}/\S+", key):
                    key, status = "", "unparsed_doi"
                elif key not in counts:
                    status = "outside_portable_table"
                else:
                    status = "literal_bacdive" if any(counts[key]) else "external_only"
            yield (
                case["ordinal"],
                case["occurrence_id"],
                case["release_row_sha256"],
                habitat,
                group["data_source"],
                group["matching_records"],
                ref_id,
                kind,
                spelling,
                key,
                status,
                *counts.get(key, (0, 0)),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--lookup", type=Path, required=True)
    parser.add_argument("ordinal", nargs="+", type=int)
    args = parser.parse_args()
    if len(set(args.ordinal)) != len(args.ordinal):
        parser.error("Repeated case ordinal")
    index = json.loads((args.cases / "INDEX.json").read_bytes())
    counts = work_counts(args.lookup)
    rows = []
    for ordinal in args.ordinal:
        name = f"case-{ordinal}.json"
        data = (args.cases / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != index[name]:
            raise ValueError(f"Case differs from index: {name}")
        case = json.loads(data)
        if case["ordinal"] != ordinal:
            raise ValueError(f"Ordinal differs from filename: {name}")
        rows.extend(citation_rows(case, counts))
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(
        (
            "ordinal",
            "occurrence_id",
            "row_sha256",
            "habitat_token",
            "data_source",
            "matching_records",
            "ref_id",
            "ref_type",
            "source_reference",
            "doi_key",
            "work_comparison",
            "bacdive_numbered_mentions",
            "bacdive_bibliography_mentions",
        )
    )
    writer.writerows(rows)


if __name__ == "__main__":
    main()
