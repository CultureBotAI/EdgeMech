"""Join six physical additions to the dated 724-source table for Task105, 2026-12-11.

Read existing local release identities, source denominators and the citation index.
Write a single original's metadata or the full private 31-source TSV to stdout.
"""

import argparse
import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path

from nonblind_six_axis_coverage_20261209 import pinned, require
from review_coverage_by_source_20261211 import source_counts

PINS = {
    "previous": (
        "task102-source-coverage-724-20261211/sources.tsv",
        "9805a655f197cfc69778a2f8d46a47207a2b9a4485db5f5e8352f7cae4bd3f00",
    ),
    "old": (
        "task102-census-233-20261211/handoff/exact-724.tsv",
        "af434612d17724cd409bcaa54861661f964c3280d3aac0cc1aa49aa35e5a7294",
    ),
    "current": (
        "task105-census-239-20261211/handoff/exact-730.tsv",
        "da3481381bef35fe46a95a293ea4e8498af6b428bcf73ef8c08148d67b8fb3d7",
    ),
    "index": (
        "task105-citation-attachment-239-20261211/index-730.tsv",
        "b1cdfa345bda202de312410091f380cb78809d31465765dc992bd73423e127df",
    ),
    "103": (
        "task103-census-236-20261211/handoff/added-three.tsv",
        "7cf95b8479afc2454237ae551c70f72ca173286531af0bd392bcdd0d7625df6a",
    ),
    "104": (
        "task104-census-237-20261211/handoff/added-one.tsv",
        "2a1c2ae683118993f0c3e471e3987583fd16591da06c86ff3d31129087b3f87d",
    ),
    "105": (
        "task105-census-239-20261211/handoff/added-two.tsv",
        "6b304f074448c3b75785d3a7f3386dfef18f880e6cd26928d8e26a9716e0425e",
    ),
}


def file_bytes(root, label):
    name, sha = PINS[label]
    return pinned(root / name, sha)


def triples(raw):
    rows = [line.split("\t") for line in raw.decode().splitlines()]
    named = {(ordinal, urn, sha): value for ordinal, urn, sha, value in rows}
    require(
        len(named) == len(rows)
        and all(len({key[i] for key in named}) == len(rows) for i in range(3)),
        "Duplicate identity component",
    )
    return named


def run(root, verified):
    indexed = list(csv.DictReader(io.StringIO(file_bytes(root, "index").decode()), delimiter="\t"))
    by_id = {
        (r["ordinal"], r["occurrence_id"], r["row_sha256"]): {
            "primary_knowledge_source": r["primary_knowledge_source"],
            "role": r["census_role"],
        }
        for r in indexed
    }
    current = triples(file_bytes(root, "current"))
    latest_additions = triples(file_bytes(root, "105"))
    (pilot,) = (key for key in current if key[0] == "7603")
    require(
        current[pilot] == by_id[pilot]["role"] == "authored"
        and by_id[pilot]["primary_knowledge_source"]
        == latest_additions[pilot]
        == "infores:bacdive",
        "Source pilot differs",
    )
    receipt = (
        json.dumps(
            {
                "ordinal": pilot[0],
                "occurrence_id": pilot[1],
                "row_sha256": pilot[2],
                **by_id[pilot],
                "pins": {k: PINS[k][1] for k in ("current", "index", "105")},
            },
            sort_keys=True,
            indent=2,
        )
        + "\n"
    ).encode()
    if verified is None:
        return receipt
    require(verified.read_bytes() == receipt, "Saved source pilot differs")
    old = triples(file_bytes(root, "old"))
    require(
        len(indexed) == len(current) == 730
        and len(old) == 724
        and {key: row["role"] for key, row in by_id.items()} == current
        and old.items() <= current.items(),
        "Census identity or class changed",
    )
    extra = {}
    for task in ("103", "104", "105"):
        unit = triples(file_bytes(root, task))
        require(not extra.keys() & unit.keys(), "Repeated source addition")
        extra.update(unit)
    require(
        extra.keys() == current.keys() - old.keys()
        and all(
            by_id[k] == {"primary_knowledge_source": v, "role": "authored"}
            for k, v in extra.items()
        )
        and Counter(extra.values()) == {"infores:bacdive": 5, "infores:metatraits": 1},
        "Source/role delta differs",
    )
    previous = list(
        csv.DictReader(io.StringIO(file_bytes(root, "previous").decode()), delimiter="\t")
    )
    src = "primary_knowledge_source"
    before = {row[src]: {k: int(v) for k, v in row.items() if k != src} for row in previous}
    denoms = {k: v["eligible"] for k, v in before.items()}
    require(
        source_counts([by_id[k] for k in old], denoms) == before,
        "Prior class reconciliation differs",
    )
    after = source_counts(by_id.values(), denoms)
    require(
        len(after) == len(previous) == 31
        and sum(denoms.values()) == 16044752
        and sum(r["documented_or_reported"] for r in after.values()) == 730,
        "Source denominator or total differs",
    )
    text = io.StringIO()
    table = csv.DictWriter(text, fieldnames=previous[0], delimiter="\t", lineterminator="\n")
    table.writeheader()
    table.writerows({src: key, **counts} for key, counts in after.items())
    return text.getvalue().encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    sys.stdout.buffer.write(run(args.root, args.verified_pilot))
