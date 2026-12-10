"""Verify each #611 observation against both signed native #2166 edges, 2026-12-10.

Reads the frozen private source and native receipts; writes a private field-level comparison.
"""

import argparse
from pathlib import Path

from replay_opposed_gram_sources_20261210 import (
    ROSTERS,
    digest,
    encoded,
    frozen,
    private_read,
    require,
    save_once,
)

NATIVE = {
    "canary": "3c5d16592b179bfa0c519089c97c40548ac0051c2739b763e8abacf09ebffe03",
    "full": "015c723fab43d2a91b58b40b907ef9c2342296844e6bcd878291a74a59b10730",
}
OBSERVATION_PILOT = "bb603cff0eec3fcdfa077b3bfd3cfb73364d7ed6a1815b9f26fe6fd6b062b238"


def compare_observations(pairs, evidence):
    signed = {(row["record"], row["sign"]): row for row in evidence}
    require(
        len(signed) == len(evidence) == 2 * len(pairs), "Missing or duplicate signed native results"
    )
    rows = []
    for p in pairs:
        for sign, opposite in (("positive", "negative"), ("negative", "positive")):
            same = signed[p["bacdive_id"], sign]
            other = signed[p["bacdive_id"], opposite]
            require(
                len(same["actual"]) == len(other["actual"]) == 1,
                "Missing or duplicate signed native edge",
            )
            for field in p["observations"][sign]:
                for b in field["bindings"]:
                    ref = str(int(str(b["raw_id"]).strip()))
                    keys = sorted(
                        {d["normalized_doi"] for item in b["items"] for d in item["doi_mentions"]}
                    )
                    published = set(same["actual"][0]["publications"])
                    opposed = set(other["actual"][0]["publications"])
                    expected_opposite = set(other["expected_dois"])
                    rows.append(
                        {
                            "record": p["bacdive_id"],
                            "sign": sign,
                            "field": field["field_pointer"],
                            "source_reference": ref,
                            "resolution": b["resolution"],
                            "owner_dois": keys,
                            "same_sign_has_pointer": ref in same["actual"][0]["pointers"],
                            "missing_same_sign_dois": [
                                k for k in keys if "doi:" + k not in published
                            ],
                            "unexpected_opposite_pointer": ref not in other["pointers"]
                            and ref in other["actual"][0]["pointers"],
                            "unexpected_opposite_dois": [
                                k
                                for k in keys
                                if k not in expected_opposite and "doi:" + k in opposed
                            ],
                        }
                    )
    return rows


def run(phase, roster, native, output, verified_canary):
    prior = frozen(verified_canary, OBSERVATION_PILOT) if phase == "full" else None
    pairs = frozen(roster, ROSTERS[phase])["pairs"]
    evidence = frozen(native, NATIVE[phase])["evidence"]
    rows = compare_observations(pairs, evidence)
    require(
        len({(r["record"], r["field"]) for r in rows})
        == sum(len(items) for p in pairs for items in p["observations"].values()),
        "An observation has no reference binding",
    )
    if prior:
        require(all(r in rows for r in prior["rows"]), "Pilot observation differs in full")
    summary = {
        "distinct_observations": len({(r["record"], r["field"]) for r in rows}),
        "source_reference_bindings": len(rows),
        "bindings_with_doi": sum(bool(r["owner_dois"]) for r in rows),
        "missing_same_sign_pointer": sum(not r["same_sign_has_pointer"] for r in rows),
        "missing_same_sign_doi": sum(bool(r["missing_same_sign_dois"]) for r in rows),
        "unexpected_opposite_pointer": sum(r["unexpected_opposite_pointer"] for r in rows),
        "unexpected_opposite_doi": sum(bool(r["unexpected_opposite_dois"]) for r in rows),
    }
    content = encoded(
        {
            "phase": phase,
            "roster_sha256": ROSTERS[phase],
            "native_sha256": NATIVE[phase],
            "canary_sha256": OBSERVATION_PILOT if prior else None,
            "summary": summary,
            "rows": rows,
        }
    )
    save_once(output, content)
    require(private_read(output) == content, "Observation result readback differs")
    return digest(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=ROSTERS, required=True)
    for key in ("roster", "native", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--verified-canary", type=Path)
    args = parser.parse_args()
    if bool(args.verified_canary) != (args.phase == "full"):
        parser.error("--verified-canary is required only for full")
    print(run(args.phase, args.roster, args.native, args.output, args.verified_canary))
