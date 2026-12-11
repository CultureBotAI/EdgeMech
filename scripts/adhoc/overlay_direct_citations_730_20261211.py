"""Advance the grouped literal roster's dated direct-case layer from 727/236 to 730/239.

Read the predecessor, grouped overlay, physical ledgers, annotated case returns and
source binding TSVs. Save a one-key Jung pilot followed by a compact private
replacement row with full ordered-row replay checksums. December 11, 2026.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import ROSTER, read
from overlay_grouped_literal_dois_20261211 import PREVIOUS
from reconcile_literal_bacdive_keys_20261211 import ADDITION, AUTHORED, tsv
from update_literal_bacdive_ledger_236_20261211 import CENSUS, NEW
from verify_bacdive_med_completeness_20261210 import digest, require

KEY = "10.1099/ijsem.0.002327"
GROUPED = (
    "literal-grouped-16-20261211/overlay.json",
    "e95e3494340f4f3d4c007641dcb9c12502e3c53e74abefbf8a9c32fa20080a37",
)
ATTACH = "task105-citation-attachment-239-20261211/"
LEDGERS = "task105-census-239-20261211/handoff/"
SINGLE = (
    ATTACH + "direct-additions.tsv",
    "dd9ac0329c2002fe2887fec79265618222faafade10466a43f86dd6d153efbbd",
)
INDEX = (
    ATTACH + "index-730.json",
    "4ea4c8cc61b01c8b0704f6fffd87be16b9c64f9437307c5cf8b694ab319adbbb",
)
PRIOR_INDEX = (
    "task104-citation-attachment-237-20261211/index-728.json",
    "934bf4b22913a14e0a0dde52818b15c1b68c342f2a5db62c9565ad68e3e78851",
)
EXACT = (
    LEDGERS + "exact-730.tsv",
    "da3481381bef35fe46a95a293ea4e8498af6b428bcf73ef8c08148d67b8fb3d7",
)
AUTH = (
    LEDGERS + "authored-239.tsv",
    "ffd7d191bd9cbc777abe022555cffe3022d866eb28eaf3dd0377fdc9ec42a85e",
)
FIELD = (
    "jung-deposit-4442559-20261211/neutral/COLLECTION-REFERENCE.json",
    "5112cda7a454f7336d1f07fd291533f62d9774486b41781aee27a4e1f7da189d",
)
PHYSICAL = (
    "jung-deposit-4442559-20261211/operator/FIELD-IDENTITY.json",
    "c55eb22e23038b28c99d39eb6dcdb4546ba8a5a2f5e0e581a57345d346ed30b9",
)


def identity(row):
    return [str(row[k]) for k in ("ordinal", "occurrence_id", "row_sha256")]


def pilot(root, before, index, binding, census):
    physical = json.loads(read(root, PHYSICAL))
    field = json.loads(read(root, FIELD))
    kctc = next(r for r in index["additions"] if r["entry"]["ordinal"] == 4442559)
    roles = kctc["citation_roles"]
    native = field["fields"][binding[4]]
    (ref_item,) = native["items"]
    (reference,) = ref_item["candidates"]
    require(
        binding == roles["immediate_bacdive_field_binding"]
        and binding[:3] == identity(physical) == identity(kctc["entry"])
        and binding[:3] + ["authored"] in census
        and binding[7:] == [KEY, KEY]
        and before["doi"] == KEY
        and roles["adjacent_comparator_only"] == 4442560
        and native["status"] == "unique_reference_items"
        and native["ids"] == [int(binding[6])]
        and ref_item["id"] == binding[6]
        and reference["item"] == binding[5]
        and reference["supplied_pmid"]["pubmed"] == int(roles["reference_pmid"])
        and reference["typed_doi"] == [[binding[5] + "/doi~1url", KEY]]
        and field["token"] == [[binding[4], "KCTC 21077"]]
        and physical["field_witnesses"] == [{"field": binding[4], "reference_item": binding[5]}],
        "Jung physical case, selected field or numbered reference differs",
    )
    require(
        before["strongest_field_status"] == before["field_map_status"] == "qualified"
        and before["partition"] == "mapped_or_case_linked"
        and not before["case_direct_ordinals"],
        "Jung's prior key was not already mapped without earlier case evidence",
    )
    return {
        "inputs": dict([PREVIOUS, GROUPED, SINGLE, INDEX, EXACT, FIELD, PHYSICAL]),
        "direct_binding": binding,
        "reference_pmid": roles["reference_pmid"],
        "before": before,
        "after": {**before, "case_direct_ordinals": [int(binding[0])]},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    root = args.root
    base = json.loads(gzip.decompress(read(root, PREVIOUS)))
    grouped = json.loads(read(root, GROUPED))
    index = json.loads(read(root, INDEX))
    (binding,) = tsv(root, SINGLE)
    census = tsv(root, EXACT)
    old = {r["doi"]: r for r in base["rows"]}
    old.update(grouped["replacement_rows"])
    control = pilot(root, old[KEY], index, binding, census)
    if args.pilot:
        publish(args.out, encode(control), allow_identical=True)
        return
    require(protected(args.verified_pilot) == encode(control), "Saved Jung pilot differs")
    authored = tsv(root, AUTH)
    previous_census = tsv(root, CENSUS)
    additions = [r for r in census if r[0] in {"7603", "3422831", "4442559"}]
    require(
        len(census) == 730
        and len(previous_census) == 727
        and [r for r in census if r not in additions] == previous_census
        and len(authored) == 239
        and authored == [r[:3] for r in census if r[3] in {"authored", "authored_and_historical"}],
        "Physical ledger delta differs",
    )
    genus = json.loads(read(root, PRIOR_INDEX))["addition"]
    ec = next(r for r in index["additions"] if r["entry"]["ordinal"] == 7603)
    require(
        genus["field_citation"]["direct_article_dois"] == []
        and ec["citation_roles"]["immediate_bacdive_field_binding"] is None
        and {tuple(identity(r["entry"])) for r in (genus, ec)} | {tuple(binding[:3])}
        == {tuple(r[:3]) for r in additions},
        "Other new case identities or source roles differ",
    )
    old_bindings = [r[:9] for src in (AUTHORED, ADDITION, NEW) for r in tsv(root, src)]
    all_bindings = old_bindings + [binding]
    authored_ids = {tuple(r) for r in authored}
    require(
        all(len(r) == 9 and tuple(r[:3]) in authored_ids for r in all_bindings)
        and len(old_bindings) == 137
        and len({(r[0], r[4], r[7]) for r in all_bindings}) == 138,
        "Physical case-field-DOI triples do not preserve prior bindings",
    )
    stats = {
        "direct_originals": len({r[0] for r in all_bindings}),
        "field_bindings": len(all_bindings),
        "literal_doi_keys": len({r[7] for r in all_bindings}),
        "acquisition_works": len({r[8] for r in all_bindings}),
    }
    require(
        stats == {k: int(v) for k, v in index["direct_field_counts"].items()},
        "Independent 730/239 source counts differ",
    )
    prior_case_rows = defaultdict(list)
    for r in old_bindings:
        prior_case_rows[r[7]].append(int(r[0]))
    require(
        len(old) == 84671
        and list(old) == gzip.decompress(read(root, ROSTER)).decode().splitlines()
        and set(prior_case_rows) <= old.keys(),
        "Predecessor literal roster differs",
    )
    before_hash, after_hash = hashlib.sha256(), hashlib.sha256()
    partitions, mentions = defaultdict(Counter), Counter()
    mapped_mentions = Counter()
    qualified_keys = possible_keys = 0
    annotated_pairs = Counter()
    for key, row in old.items():
        require(
            row["case_direct_ordinals"] == sorted(prior_case_rows.get(key, [])),
            "Earlier case bindings differ from predecessor row",
        )
        before_hash.update(encode(row))
        after = control["after"] if key == KEY else row
        after_hash.update(encode(after))
        annotated_pairs.update((str(ordinal), key) for ordinal in after["case_direct_ordinals"])
        qualified_keys += after["strongest_field_status"] == "qualified"
        if after["strongest_field_status"] != "unmapped":
            possible_keys += 1
            mapped_mentions.update(after["typed_mentions"])
        mentions.update(after["typed_mentions"])
        partitions[after["partition"]].update(
            keys=1, raw_mentions=sum(after["typed_mentions"].values())
        )
    require(
        before_hash.hexdigest() == grouped["replayed_canonical_jsonl_sha256"]
        and partitions == grouped["partition"]
        and mentions == grouped["typed_mentions"]
        and mapped_mentions == grouped["mapped_typed_mentions"]
        and qualified_keys == grouped["qualified_keys"]
        and possible_keys == grouped["possible_keys"]
        and annotated_pairs == Counter((r[0], r[7]) for r in all_bindings),
        "Grouped predecessor row hash, new partition or typed mentions differ",
    )
    result = {
        "format": "complete-keyed-row-replacements/v1",
        "inputs": {
            **control["inputs"],
            **dict([ROSTER, PRIOR_INDEX, CENSUS, AUTH, AUTHORED, ADDITION, NEW]),
        },
        "verified_pilot_sha256": digest(encode(control)),
        "physical_census": 730,
        "authored_originals": 239,
        "direct_bindings": stats,
        "unchanged_binding_triples": len(old_bindings),
        "new_binding": binding,
        "verified_zero_direct_additions": [
            int(genus["entry"]["ordinal"]),
            int(ec["entry"]["ordinal"]),
        ],
        "previous_canonical_jsonl_sha256": before_hash.hexdigest(),
        "replayed_canonical_jsonl_sha256": after_hash.hexdigest(),
        "literal_keys": len(old),
        "replacement_rows": {KEY: control["after"]},
        "unchanged_rows": len(old) - 1,
        "partition": partitions,
        "typed_mentions": mentions,
        "qualified_keys": grouped["qualified_keys"],
        "possible_keys": grouped["possible_keys"],
        "mapped_typed_mentions": grouped["mapped_typed_mentions"],
        "scientific_assessments_added": 0,
    }
    publish(args.out, encode(result), allow_identical=True)


if __name__ == "__main__":
    main()
