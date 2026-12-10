"""Measure September graph exposure to two oppositely signed API ZYM wells (2026-12-10).

Read frozen BacDive JSON, release edge TSV, and the pinned eligibility bitmap.
Print aggregate screening counts for assay-metadata's well-12 identity review.
Use --strain for the one-record canary. No scientific judgments or credits.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
WELL_2 = "Alkaline phosphatase"
WELL_12 = "Naphthol-AS-BI-phosphohydrolase"
SIGNS = {"+", "-"}
PREFIX = b"kgmicrobe.strain:bacdive_"
PREDICATES = {b"METPO:2000302": "+", b"METPO:2000303": "-"}
TARGETS = {
    b"kgmicrobe.assay:API_zym_Alkaline_phosphatase": "well_2",
    b"kgmicrobe.assay:API_zym_Naphthol-AS-BI-phosphohydrolase": "well_12",
    b"EC:3.1.3.1": "ec",
    b"GO:0004035": "go",
}


def checked_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    return data


def eligibility(directory):
    manifest = json.loads(checked_bytes(directory / "selected-scope-manifest.json", SCOPE))
    if manifest["edge_member_sha256"] != MEMBER:
        raise ValueError("Scope belongs to a different release")
    bits = bytearray()
    for shard in manifest["partitions"]:
        first, last = shard["first"], shard["last"]
        if first != len(bits) * 8 + 1:
            raise ValueError("Expected contiguous byte-aligned partitions")
        part = zlib.decompress(checked_bytes(directory / shard["file"], shard["sha256"]))
        if (
            len(part) != (last - first + 8) // 8
            or hashlib.sha256(part).hexdigest() != shard["bitmap_sha256"]
        ):
            raise ValueError("Eligibility bitmap differs from descriptor")
        bits.extend(part)
    return manifest["occurrences"], bits


def read_panels(records, strain):
    panels = defaultdict(list)
    id_counts = Counter()
    field_shapes = Counter()
    for _, record in records:
        bacdive_id = record["General"]["BacDive-ID"]
        if strain is not None and bacdive_id != strain:
            continue
        id_counts[bacdive_id] += 1
        section = record.get("Physiology and metabolism", {})
        if "API zym" not in section:
            continue
        value = section["API zym"]
        shape = type(value).__name__
        field_shapes[shape] += 1
        for panel in value if isinstance(value, list) else [value]:
            if not isinstance(panel, dict):
                continue
            pair = (panel.get(WELL_2), panel.get(WELL_12))
            if all(isinstance(sign, str) and sign in SIGNS for sign in pair):
                panels[bacdive_id].append((shape, pair))
    return panels, id_counts, field_shapes


def graph_evidence(edges_path, scope_directory, ids, observe=None):
    total, bits = eligibility(scope_directory)
    evidence = defaultdict(Counter)
    selected = {PREFIX + str(bacdive_id).encode(): bacdive_id for bacdive_id in ids}
    sha = hashlib.sha256()
    ordinal = 0
    with edges_path.open("rb") as stream:
        header = stream.readline()
        sha.update(header)
        if header.split(b"\t")[:5] != [
            b"subject",
            b"predicate",
            b"object",
            b"relation",
            b"primary_knowledge_source",
        ]:
            raise ValueError("Unexpected release header")
        for ordinal, row in enumerate(stream, 1):
            sha.update(row)
            if not row.startswith(PREFIX):
                continue
            subject, predicate, obj, _, source, _ = row.split(b"\t", 5)
            if (
                subject not in selected
                or source != b"infores:bacdive"
                or obj not in TARGETS
                or predicate not in PREDICATES
            ):
                continue
            offset = ordinal - 1
            if bits[offset // 8] & (1 << (offset % 8)):
                strain, role, sign = selected[subject], TARGETS[obj], PREDICATES[predicate]
                evidence[strain][role, sign] += 1
                if observe is not None:
                    observe(strain, role, sign, ordinal, row)
    if ordinal != total or sha.hexdigest() != MEMBER:
        raise ValueError("Release edge member or row count changed")
    return evidence


def summarize(panels, id_counts, evidence):
    groups = defaultdict(Counter)
    ambiguous = []
    for bacdive_id, matches in sorted(panels.items()):
        if id_counts[bacdive_id] != 1:
            ambiguous.append(bacdive_id)
            continue
        shape = matches[0][0]
        pairs = {pair for _, pair in matches}
        if len(pairs) == 1:
            sign2, sign12 = next(iter(pairs))
            group = f"well2{sign2}/well12{sign12}"
        else:
            group = "multiple_within_panel_patterns"
        counts = groups[f"{shape}:{group}"]
        counts["distinct_ids"] += 1
        counts["complete_raw_panels"] += len(matches)
        if any(a != b for a, b in pairs):
            counts["ids_with_an_opposing_within_panel_pair"] += 1
        observed = evidence.get(bacdive_id, {})
        required_wells = {
            (role, sign) for pair in pairs for role, sign in zip(("well_2", "well_12"), pair)
        }
        for role in ("well_2", "well_12"):
            if all(observed.get(key, 0) for key in required_wells if key[0] == role):
                counts[f"{role}_all_observed_signs_present"] += 1
        for role in ("ec", "go"):
            if all(observed.get((role, sign), 0) for sign in SIGNS):
                counts[f"{role}_opposing_release_signs"] += 1
        if all(observed.get(key, 0) for key in required_wells) and all(
            observed.get((role, sign), 0) for role in ("ec", "go") for sign in SIGNS
        ):
            counts["both_wells_and_both_molecular_sign_pairs"] += 1
        counts["eligible_occurrences_across_four_targets"] += sum(observed.values())
    return {
        "both_signed_raw_panels": sum(map(len, panels.values())),
        "repeated_raw_ids_with_a_complete_panel_excluded_from_groups": ambiguous,
        "groups": groups,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "edges", "scope"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument(
        "--strain", type=int, help="Limit reported IDs; still verify both complete source files"
    )
    args = parser.parse_args()
    panels, id_counts, field_shapes = read_panels(iter_records(args.raw), args.strain)
    if args.strain is not None and (args.strain not in panels or id_counts[args.strain] != 1):
        raise ValueError("Canary must resolve to exactly one record with both explicit signs")
    evidence = graph_evidence(args.edges, args.scope, panels)
    result = summarize(panels, id_counts, evidence)
    result["api_zym_field_shapes_in_selection"] = field_shapes
    result.update(
        raw_sha256=RAW_SHA,
        edge_sha256=MEMBER,
        scope_sha256=SCOPE,
        strain=args.strain,
        phase="one" if args.strain is not None else "all",
        scientific_review_credit=0,
        evidence_scope="Joint raw panel signs and eligible graph edges; other producer routes can contribute.",
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
