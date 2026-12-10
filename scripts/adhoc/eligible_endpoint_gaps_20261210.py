"""Intersect issue #36's original endpoint-metadata inventory with the accepted scope, 2026-12-10.

Inputs: frozen September content inventory and review-scope directory.
Output: a private aggregate for one partition or the complete eligible/excluded population.
"""

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from select_release_review_scope_20261209 import SELECTED_MANIFESTS, json_bytes, read, unpack

INVENTORY = "01a89d9db03cdd37b3e7d3483a16e8a3748fe1c60e1b356bf11d6f7790099a3c"
REPLAY = "3ee8ffc808f8fb08f31943bf59bc5af6244d95ecd6415d5baf6828d3a7108028"
ROLES = ("subject", "object")
COLUMNS = [
    "row_number",
    "primary_knowledge_source",
    "endpoint_status",
    *(field for role in ROLES for field in (role, role + "_label", role + "_category")),
]


class Totals:
    """Count original occurrences once and distinguish endpoint roles and node identities."""

    def __init__(self):
        self.population = 0
        self.sources = Counter()
        self.nodes = set()
        self.roles = Counter()
        self.missing_fields = Counter()

    def add(self, row):
        self.sources[row["primary_knowledge_source"]] += 1
        affected = False
        for role in ROLES:
            fields = [f for f in ("label", "category") if not (row[role + "_" + f] or "").strip()]
            if fields:
                self.roles[role] += 1
                self.nodes.add(row[role])
                self.missing_fields.update(fields)
                affected = True
        if not affected:
            raise ValueError("Inventory status disagrees with endpoint fields")

    def summary(self):
        return {
            "population": self.population,
            "affected_occurrences": self.sources.total(),
            "distinct_incomplete_node_ids": len(self.nodes),
            "subject_roles": self.roles["subject"],
            "object_roles": self.roles["object"],
            "missing_label_roles": self.missing_fields["label"],
            "missing_category_roles": self.missing_fields["category"],
            "affected_occurrences_by_primary_source": dict(self.sources),
        }


def add_partition(table, part, bitmap, eligible, excluded):
    size = part["last"] - part["first"] + 1
    offsets = table["row_number"].to_numpy() - part["first"]
    if len(table) != size or not np.array_equal(np.sort(offsets), np.arange(size)):
        raise ValueError("Inventory and scope ordinals differ")
    bits = np.unpackbits(np.frombuffer(bitmap, dtype=np.uint8), bitorder="little")[:size]
    if int(bits.sum()) != part["eligible"]:
        raise ValueError("Eligibility count mismatch")
    eligible.population += part["eligible"]
    excluded.population += size - part["eligible"]
    status = table["endpoint_status"]
    if (
        status.null_count
        or not pc.all(
            pc.is_in(status, value_set=pa.array(["present", "missing_label_or_category"]))
        ).as_py()
    ):
        raise ValueError("Unexpected endpoint state in frozen inventory")
    for row in table.filter(pc.equal(status, "missing_label_or_category")).to_pylist():
        group = eligible if bits[row["row_number"] - part["first"]] else excluded
        group.add(row)


def report(inventory, scope, partition):
    data = json.loads(read(inventory / "manifest.json", INVENTORY))
    selected = json.loads(read(scope / "selected-scope-manifest.json", SELECTED_MANIFESTS["full"]))
    replay = json.loads(read(scope / "verification-receipt.json", REPLAY))
    if (
        replay["selected_manifest_sha256"] != SELECTED_MANIFESTS["full"]
        or not replay["compared_every_ordinal_to_source"]
        or data["source"]["edge_member_sha256"] != selected["edge_member_sha256"]
        or data["source"]["manifest_sha256"] != selected["release_manifest_sha256"]
    ):
        raise ValueError("Inputs do not describe the same verified release and scope")
    pairs = list(zip(data["partitions"], selected["partitions"], strict=True))
    if partition is not None:
        if not 0 <= partition < len(pairs):
            raise ValueError("Invalid zero-based partition")
        pairs = [pairs[partition]]
    eligible, excluded = Totals(), Totals()
    for shard, part in pairs:
        block = read(inventory / shard["path"], shard["sha256"])
        table = pq.read_table(pa.BufferReader(block), columns=COLUMNS)
        add_partition(table, part, unpack(scope, part), eligible, excluded)
    if partition is None:
        historical = {
            r["primary_knowledge_source"]: r["incomplete_node_occurrences"]
            for r in data["profile"]
            if r["incomplete_node_occurrences"]
        }
        if (
            dict(eligible.sources + excluded.sources) != historical
            or (eligible.population, excluded.population)
            != (selected["eligible"], selected["excluded"])
            or len(eligible.nodes | excluded.nodes) != 79_573
        ):
            raise ValueError("Full result does not reconcile to the original triage")
    return {
        "inventory_sha256": INVENTORY,
        "scope_sha256": SELECTED_MANIFESTS["full"],
        "scope_replay_sha256": REPLAY,
        "release_manifest_sha256": selected["release_manifest_sha256"],
        "node_member_sha256": data["nodes_sha256"],
        "partition": partition,
        "partitions_read": len(pairs),
        "eligible": eligible.summary(),
        "excluded": excluded.summary(),
        "distinct_nodes_in_both_groups": len(eligible.nodes & excluded.nodes),
        "scientific_review_credit": 0,
        "production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inventory", "scope", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--partition", type=int, help="one zero-based shard, default all")
    args = parser.parse_args()
    encoded = json_bytes(report(args.inventory, args.scope, args.partition))
    with TemporaryDirectory(dir=args.output.parent) as staging:
        temp = Path(staging) / "receipt"
        temp.touch(mode=0o600)
        temp.write_bytes(encoded)
        os.link(temp, args.output)
    if args.output.read_bytes() != encoded:
        raise ValueError("Saved report readback failed")


if __name__ == "__main__":
    main()
