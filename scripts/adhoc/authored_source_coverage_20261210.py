"""Join individual authored decisions to original primary sources and #335 eligibility.

Inputs: accepted private December rosters, September census shards and selected scope.
Output: private per-original lookup and denominator table, pilot or full. 2026-12-10.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from append_nonblind_assessments_20261209 import anchor_rows
from kg_microbe_curation.identity import occurrence_id
from nonblind_six_axis_coverage_20261209 import (
    FROZEN,
    FROZEN_SHA,
    MANIFEST,
    MEMBER,
    MEMBER_SHA,
    SCOPE,
    eligible,
    historical_pairs,
    pinned,
    require,
    sha,
)
from reconcile_native_authored_coverage_20261210 import AUTHORED, CENSUS, publish

FILES = {
    "versioned": (
        "m5-task19-deposit-followons-20261210/append-five-v02.json",
        "1230deb81a3d537795270165cfc656520030ac3210fc92872ca57b00fbfa878a",
    ),
    "native": (
        "native-authored-coverage-20261210/reconcile-full-535.json",
        "229c229e06a996094c13ebbb196dc2d7b852fb47613ee6aefd3306dfaeb21343",
    ),
    "denominators": (
        "eligible-joint-citation-full-bound.json",
        "e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc",
    ),
}
HD = 3490490
HD_DIR = "cyclobacterium-hd17-3490490-neutral-20261210/original-native-assessment"
HD_ASSESSMENT = "5affe27cf0305d6165db01efacd374b29fe9968272d5f26e115e65f18f4297ba"
HD_FINAL = "be2383942c25d340700dbc099b69e7f4006ac8358c6ff2b0affa7a278fe3f4c6"
TIERS = (
    "versioned_common",
    "versioned_verbatim",
    "native_only_categories",
    "native_only_narrative",
    "hd17_independent",
)


def catalog(root, name):
    path, digest = FILES[name]
    return json.loads(pinned(root / path, digest))


def roster(root):
    rows = {}

    def add(row, tier):
        n = row["ordinal"]
        require(type(n) is int and n not in rows, "Duplicate or invalid assessed ordinal")
        rows[n] = {
            "ordinal": n,
            "occurrence_id": row["occurrence_id"],
            "row_sha256": row["row_sha256"],
            "tier": tier,
        }

    versioned = anchor_rows(root)
    for r in catalog(root, "versioned")["rows"]:
        n = r["ordinal"]
        if n in versioned:
            require(
                all(versioned[n][k] == r[k] for k in ("occurrence_id", "row_sha256")),
                "Rebound version",
            )
        versioned[n] = r
    for r in versioned.values():
        literal = r["versions"][-1].get("category_vocabulary") == "native_authored_verbatim"
        add(r, "versioned_verbatim" if literal else "versioned_common")
    for r in catalog(root, "native")["rows"]:
        if r["native_extent"] in AUTHORED and not r["in_versioned_63"]:
            add(
                r,
                "native_only_categories"
                if r["native_extent"] == "authored_categories"
                else "native_only_narrative",
            )
    hd = json.loads(pinned(root / HD_DIR / "ASSESSMENT.json", HD_ASSESSMENT))
    final = pinned(root / HD_DIR / "INDEPENDENT-HD17-3490490-FINAL-19-01.md", HD_FINAL).decode()
    require(
        hd["ordinal"] == HD
        and HD_ASSESSMENT in final
        and hd["occurrence_id"] in final
        and "PASS at actual own-case" in final,
        "Different HD-17 terminal",
    )
    add(hd, "hd17_independent")
    require(
        Counter(r["tier"] for r in rows.values()) == dict(zip(TIERS, (67, 6, 6, 5, 1), strict=True))
        and len({r["occurrence_id"] for r in rows.values()}) == 85,
        "Different authored population",
    )
    return rows


def count_sources(rows, denominators, tier_names=TIERS):
    counts = {source: dict.fromkeys(tier_names, 0) for source in denominators}
    for r in rows:
        counts[r["primary_knowledge_source"]][r["tier"]] += 1
    result = {}
    for source, tiers in counts.items():
        total = sum(tiers.values())
        eligible_count = denominators[source]
        require(
            type(eligible_count) is int and 0 <= total <= eligible_count,
            "Invalid source denominator",
        )
        result[source] = {
            "eligible": eligible_count,
            "authored_in_selection": total,
            "by_tier": tiers,
        }
    return result


def release_sources(root, census, selected):
    """Read the SHA-256-verified physical source field and eligibility for enrolled identities."""
    den = catalog(root, "denominators")
    scope_dir = root / "selected-review-scope-v1"
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    manifest = json.loads(pinned(census / "census-manifest.json", CENSUS))
    source = manifest["source"]
    require(
        source["manifest_sha256"]
        == den["release_manifest_sha256"]
        == scope["release_manifest_sha256"]
        == MANIFEST
        and source["edge_member_sha256"]
        == den["edge_member_sha256"]
        == scope["edge_member_sha256"]
        == MEMBER_SHA
        and den["scope_manifest_sha256"] == SCOPE,
        "Different eligible release",
    )
    header = source["header"]
    ix = header.index("primary_knowledge_source")
    denominators = {k: v["eligible"] for k, v in den["by_source"].items()}
    require(
        sum(denominators.values()) == den["eligible"] == scope["eligible"] == 16044752,
        "Wrong eligible denominator",
    )
    history = historical_pairs(root)
    history_ids = set(history.values())
    frozen_ids = set(pinned(root / FROZEN, FROZEN_SHA).decode().splitlines())
    partitions = defaultdict(list)
    for n in sorted(selected):
        partitions[(n - 1) // 20000].append(n)
    rows = []
    for i, ordinals in sorted(partitions.items()):
        part = manifest["partitions"][i]
        table = pq.read_table(
            pa.BufferReader(pinned(census / part["path"], part["sha256"])),
            columns=["row_number", "source_row", "row_sha256", "occurrence_id"],
        )
        for n in ordinals:
            r = selected[n]
            require(
                part["first_row"] <= n <= part["last_row"] and len(table) == part["rows"],
                "Different census shard",
            )
            stored = table.slice(n - part["first_row"], 1).to_pylist()[0]
            raw = stored["source_row"]
            digest = sha(raw)
            oid = occurrence_id(
                manifest_sha256=MANIFEST,
                member=MEMBER,
                member_sha256=MEMBER_SHA,
                row_number=n,
                row_sha256=digest,
            )
            require(
                stored["row_number"] == n
                and oid == r["occurrence_id"] == stored["occurrence_id"]
                and digest == r["row_sha256"] == stored["row_sha256"]
                and eligible(scope_dir, scope, n),
                "Original identity or scope differs",
            )
            require(
                (n in history) == (oid in history_ids)
                and (n not in history or oid == history[n])
                and oid not in frozen_ids,
                "Historical or frozen identity differs",
            )
            fields = raw.rstrip(b"\r\n").split(b"\t")
            require(len(fields) == len(header), "Wrong original column count")
            rows.append(
                dict(
                    r,
                    primary_knowledge_source=fields[ix].decode(),
                    historical_overlap=n in history,
                    census_partition_sha256=part["sha256"],
                )
            )
    return rows, denominators, len(history)


def run(root, census, phase):
    authored = roster(root)
    selected = {HD: authored[HD]} if phase == "canary" else authored
    rows, denominators, historical_count = release_sources(root, census, selected)
    by_source = count_sources(rows, denominators)
    historical_overlap = sum(r["historical_overlap"] for r in rows)
    if phase == "full":
        require(historical_overlap == 1, "Different intersection with historical inventory")
    return {
        "format": "edgemech-individually-authored-by-primary-source/v1",
        "phase": phase,
        "group_column": "primary_knowledge_source",
        "authority": {
            "rosters_and_denominators": FILES,
            "hd17_assessment": HD_ASSESSMENT,
            "hd17_independent_final": HD_FINAL,
            "scope": SCOPE,
            "census": CENSUS,
            "release": MANIFEST,
            "member": MEMBER_SHA,
        },
        "rows": rows,
        "by_source": by_source,
        "eligible": sum(denominators.values()),
        "selected_authored": len(rows),
        "separate_pre_cutoff_originals": historical_count,
        "authored_overlap_with_pre_cutoff": historical_overlap,
        "new_scientific_credit": 0,
        "new_calibration_credit": 0,
        "new_production_credit": 0,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--phase", choices=("canary", "full"), required=True)
    a = p.parse_args()
    publish(a.out, run(a.root, a.census, a.phase))
