"""Count eligible endpoint spellings by authenticated release partition for #321, 2026-12-09.

Read the frozen census and eligibility bitmap only. Save one private aggregate per
partition. An accession-shaped endpoint makes its row a candidate for a later lookup.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import bridge_release_bacdive_locators_20261209 as bridge
import lookup_release_bacdive_citations_20261209 as lookup
import measure_release_accession_coverage_20261209 as accession
from prepare_bacdive_citation_20261208 import encoded, save_once

REVISION = "b2b88c3c2cf2eff09fbbe1ae1130d87d6b6e3d39"
RULES = {
    accession: "885b4bc3144c28d25d192b74d786fbc47dcab9e5a854e11fab9d1e973fc2403c",
    lookup: "51042f3cc7f5e021019992ddf34b61e8bef60832329b03ceceeb32790960786d",
    bridge: "d13d59f05a7ea1f7ad88fe955358f35d98f67227c1195c34528e846df9abfce6",
}
STATES = ("supported_only", "supported_and_unsupported", "unsupported_only", "neither")


def summarize(numbers, source_rows, bits, first, last, header):
    cells = Counter()
    rows = 0
    for offset, (number, raw) in enumerate(zip(numbers, source_rows, strict=True)):
        if number != first + offset:
            raise ValueError("Census ordinals are out of sequence")
        rows += 1
        if not bits[offset // 8] & (1 << (offset % 8)):
            continue
        tokens, unsupported = accession.endpoints(raw, header)
        if tokens:
            state = "supported_and_unsupported" if unsupported else "supported_only"
        else:
            state = "unsupported_only" if unsupported else "neither"
        # The frozen locator accepts only ASCII spellings containing this literal.
        explicit = b"bacdive" in raw.lower() and bool(lookup.locate(raw, header)[0])
        cells[state, explicit] += 1
    if rows != last - first + 1 or len(bits) != (rows + 7) // 8:
        raise ValueError("Bitmap and data bounds differ")
    if rows % 8 and bits[-1] >> (rows % 8):
        raise ValueError("Nonzero eligibility padding")
    counts = {state: cells[state, True] + cells[state, False] for state in STATES}
    eligible = sum(counts.values())
    return {
        "rows": rows,
        "eligible": eligible,
        "excluded": rows - eligible,
        **counts,
        "supported": counts["supported_only"] + counts["supported_and_unsupported"],
        "with_explicit_locator": sum(cells[state, True] for state in STATES),
        "supported_with_explicit_locator": cells["supported_only", True]
        + cells["supported_and_unsupported", True],
    }


def prefilter(census_dir, scope_dir, phase):
    for module, expected in RULES.items():
        lookup.checked(Path(module.__file__), expected)
    census = json.loads(lookup.checked(census_dir / "census-manifest.json", lookup.CENSUS))
    scope = json.loads(lookup.checked(scope_dir / "selected-scope-manifest.json", lookup.SCOPE))
    if (
        scope["release_manifest_sha256"] != census["source"]["manifest_sha256"]
        or scope["release_manifest_sha256"] != lookup.RELEASE
        or scope["edge_member_sha256"] != census["source"]["edge_member_sha256"]
        or scope["edge_member_sha256"] != lookup.MEMBER
        or scope["rule"] != lookup.RULE
        or len(scope["partitions"]) != len(census["partitions"])
    ):
        raise ValueError("Release and selected scope disagree")
    reader = lookup.ReleaseLookup(census_dir, scope_dir, census, scope, None, None)
    selected = [150] if phase == "canary" else range(len(scope["partitions"]))
    partitions = []
    totals = Counter()
    for i in selected:
        descriptor = census["partitions"][i]
        eligibility = scope["partitions"][i]
        table, bits = reader.shard(i)
        counts = summarize(
            table["row_number"].to_pylist(),
            table["source_row"].to_pylist(),
            bits,
            descriptor["first_row"],
            descriptor["last_row"],
            census["source"]["header"],
        )
        if (
            counts["eligible"] != eligibility["eligible"]
            or counts["excluded"] != eligibility["excluded"]
        ):
            raise ValueError("Selected-scope counts differ")
        totals.update(counts)
        partitions.append(
            {
                "partition": i,
                "first": descriptor["first_row"],
                "last": descriptor["last_row"],
                "census_partition_sha256": descriptor["sha256"],
                "eligibility_bitmap_sha256": eligibility["bitmap_sha256"],
                "counts": counts,
            }
        )
    if phase == "full" and (totals["rows"], totals["eligible"], totals["excluded"]) != (
        scope["occurrences"],
        scope["eligible"],
        scope["excluded"],
    ):
        raise ValueError("Full population does not reconcile to scope")
    return {
        "format": "edgemech-release-accession-partition-prefilter/v1",
        "phase": phase,
        "endpoint_revision": REVISION,
        "code_inputs_sha256": {m.__name__: s for m, s in RULES.items()},
        "census_sha256": lookup.CENSUS,
        "scope_sha256": lookup.SCOPE,
        "release_manifest_sha256": lookup.RELEASE,
        "edge_member_sha256": lookup.MEMBER,
        "counts": dict(totals),
        "partitions": partitions,
        "with_supported_endpoints": [
            p["partition"] for p in partitions if p["counts"]["supported"]
        ],
        "without_supported_endpoints": [
            p["partition"] for p in partitions if not p["counts"]["supported"]
        ],
        "scientific_review_credit": 0,
        "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--census", type=Path, required=True)
    parser.add_argument("--scope", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = encoded(prefilter(args.census, args.scope, args.phase))
    save_once(args.output, data)
    if args.output.read_bytes() != data:
        raise ValueError("Saved aggregate differs")
    print(lookup.digest(data))
