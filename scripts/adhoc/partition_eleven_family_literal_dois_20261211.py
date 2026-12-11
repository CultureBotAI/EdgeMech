"""Partition literal BacDive DOI keys by saved raw roles and eleven-family field attribution.

Read the dated aggregate reports only. Write one real key or a private table for the
complete roster. The 42-key text-gap list is a separate, dated membership flag. 2026-12-11.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, packed, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import ANY, COMMON, DIRECT, read
from verify_bacdive_med_completeness_20261210 import digest, require

ROLES = ("roster-field-attribution-20261210/full-private.json",
         "800c089357544b24c0b72c6dc7838cff0e640653c59f4976aeb4d502e862eb5c")
TYPES = ("bacdive-roster-resource-types/full.json", "73a8d18fbd0389223742a212b38abac1d20c8263d0984b7f4e5eb0ba689c248e")
FIELDS = ("bacdive-eleven-family-source-union-20261211/corrected/full.json",
          "86473df72fe3f81ff2aeabc66db03d6aaada4940ff5c0b3915d5dab2510221dc")
GAPS = ("residual-42-local-source-audit-20261211/keys.txt",
        "ee1b82d590c55b07a9d0d1006777df251e14c5f066ea32b1f70c9dd5eacffae4")
ORDER = ("unique_field_link", "ambiguous_field_link", "unlinked_reference", "bibliography")
INPUTS = dict([ROLES, TYPES, FIELDS, GAPS])


def classify(doi, roles, families, dataset_pattern, gap):
    strongest = next(role for role in ORDER if roles.get(role))
    status = next((role for role in (DIRECT, COMMON, ANY)
                   if any(vector.get(role) for vector in families.values())), "unmapped")
    dataset = bool(dataset_pattern.fullmatch(doi))
    if status != "unmapped":
        group = "mapped"
    elif dataset:
        group = "unmapped_straininfo_dataset"
    else:
        group = "unmapped_" + strongest
    return dict(doi=doi, strongest_raw_role=strongest, raw_mentions=roles, field_status=status,
                straininfo_dataset=dataset, partition=group, in_dated_42_text_gap=gap)


def run(root, out, verified):
    raw = json.loads(read(root, ROLES))
    types = json.loads(read(root, TYPES))
    fields = json.loads(read(root, FIELDS))
    gaps = set(read(root, GAPS).decode().splitlines())
    pattern = re.compile(types["normalized_key_regex"])
    mentions = raw["doi_mention_counts"]

    def row(doi):
        return classify(doi, mentions[doi], fields["keys"].get(doi, {}), pattern, doi in gaps)

    key = types["datacite_control_doi"]
    pilot = row(key)
    require(pilot["partition"] == "unmapped_straininfo_dataset" and pilot["strongest_raw_role"] == ORDER[0]
            and pilot["raw_mentions"] == {"unique_field_link": 1} and not pilot["in_dated_42_text_gap"],
            "Dataset control differs")
    if verified is None:
        data = encode(pilot)
    else:
        require(protected(verified) == encode(pilot), "Saved one-key control differs before full partition")
        ordered = sorted(mentions)
        plain = ("\n".join(ordered) + "\n").encode()
        require(digest(plain) == types["global"]["all_keys_plain_sha256"]
                and fields["keys"].keys() <= mentions.keys() and gaps <= mentions.keys() and len(gaps) == 42,
                "Input key sets differ")
        rows = [row(doi) for doi in ordered]
        require(rows[ordered.index(key)] == pilot, "Enrolled control lost")
        counts = Counter(r["partition"] for r in rows)
        statuses = Counter(r["field_status"] for r in rows)
        strongest = Counter(r["strongest_raw_role"] for r in rows)
        measured = fields["field_key_totals"]["eleven"]
        require(len(rows) == raw["summary"]["typed_doi_keys"] == types["global"]["typed_reference_or_bibliography_keys"]
                and strongest == Counter(raw["summary"]["keys_by_strongest_link_class"])
                and sum(r["straininfo_dataset"] for r in rows) == types["global"]["straininfo_dataset_keys"]
                and statuses["unmapped"] == fields["roster_without_any_field_key"]
                and statuses[DIRECT] == measured[DIRECT] and counts["mapped"] == measured[ANY],
                "Prior totals differ")
        gap_counts = Counter(r["partition"] for r in rows if r["in_dated_42_text_gap"])
        ledger = fields["physical_review_overlap"]
        report = dict(inputs=INPUTS, roster_size=len(rows), partition=counts, strongest_field_status=statuses,
                      dated_text_gap_by_partition=gap_counts, eligible_originals=fields["eligible_primary_bacdive"],
                      mapped_family_originals=fields["distinct_ordinals"], review_ledger=ledger["ledger"],
                      matched_ledger_roles=ledger["matches_by_role"], pilot=pilot, rows=rows,
                      scope="Raw field links identify record-local reference items. Mapped is any field candidate "
                            "in the eleven families. Text-gap flags refer only to the dated local 42-key audit.",
                      scientific_assessments_added=0)
        data = packed(encode(report), 6)
    publish(out, data)
    require(protected(out) == data, "Persisted output differs")
    print(digest(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.out, args.verified_pilot)


if __name__ == "__main__":
    main()
