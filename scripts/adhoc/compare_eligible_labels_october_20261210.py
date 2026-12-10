"""Compare #549's eligible missing endpoint labels to the retained October 18 graph, 2026-12-10.

Inputs are frozen September inventory/eligibility, the #549 aggregate and the October archive.
Output is a private gzip JSON with exact original identities and all matching October node locators.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import stat
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from eligible_endpoint_gaps_20261210 import COLUMNS, INVENTORY, REPLAY, ROLES, Totals, add_partition
from select_release_review_scope_20261209 import SELECTED_MANIFESTS, read, unpack

BASE = "eb74b01dd3443ef4f2fb1bfb0903db3f631e58d7978fb7559a3765d8dad5ffa6"
ARCHIVE = "3d529dd0024843f9278ecfbfc8703413061ef9c4c7474805ecec03aa8cfdfd4c"
MANIFEST = "20f6113edd39e29ff99787d545686411b74e3be7c9e167ea5f4b4d73249850c1"
NODE_MEMBER = "merged-kg_nodes.tsv"
STATES = ("one_named", "one_blank", "absent", "multiple")


class SelectedLabels(Totals):
    """Extend the original #549 population accounting with exact occurrence identities."""

    def __init__(self, ordinal):
        super().__init__()
        self.ordinal = ordinal
        self.rows = []

    def add(self, row):
        number = row["row_number"]
        if self.ordinal is not None and number != self.ordinal:
            return
        super().add(row)
        if any(not (row[role + "_category"] or "").strip() for role in ROLES):
            raise ValueError("September gap includes a missing category")
        endpoints = [
            None if (row[role + "_label"] or "").strip() else row[role] for role in ROLES
        ]
        if not any(endpoints):
            raise ValueError("Missing September endpoint ID")
        self.rows.append((number, row["occurrence_id"], row["row_sha256"], *endpoints))


def september(inventory, scope, base, ordinal):
    inventory_manifest = json.loads(read(inventory / "manifest.json", INVENTORY))
    selected = json.loads(read(scope / "selected-scope-manifest.json", SELECTED_MANIFESTS["full"]))
    replay = json.loads(read(scope / "verification-receipt.json", REPLAY))
    if (
        not replay["compared_every_ordinal_to_source"]
        or replay["selected_manifest_sha256"] != base["scope_sha256"]
        or inventory_manifest["source"]["manifest_sha256"] != base["release_manifest_sha256"]
        or inventory_manifest["nodes_sha256"] != base["node_member_sha256"]
        or selected["edge_member_sha256"] != inventory_manifest["source"]["edge_member_sha256"]
    ):
        raise ValueError("September release or scope authority differs")
    eligible, excluded = SelectedLabels(ordinal), Totals()
    shards_read = 0
    for shard, part in zip(inventory_manifest["partitions"], selected["partitions"], strict=True):
        if ordinal is not None and not part["first"] <= ordinal <= part["last"]:
            continue
        data = read(inventory / shard["path"], shard["sha256"])
        table = pq.read_table(pa.BufferReader(data), columns=[*COLUMNS, "occurrence_id", "row_sha256"])
        add_partition(table, part, unpack(scope, part), eligible, excluded)
        shards_read += 1
    if ordinal is None:
        if eligible.summary() != base["eligible"] or excluded.summary() != base["excluded"]:
            raise ValueError("Full September populations differ from #549")
    elif len(eligible.rows) != 1 or shards_read != 1:
        raise ValueError("Ordinal has no eligible September label gap")
    return eligible, shards_read


def scan_nodes(stream, requested):
    hits = {node.encode(): [] for node in requested}
    header = stream.readline()
    columns = header.rstrip(b"\r\n").split(b"\t")
    if columns[0] != b"id" or len(set(columns)) != len(columns) or b"name" not in columns:
        raise ValueError("Unexpected node header")
    name_index = columns.index(b"name")
    sha = hashlib.sha256(header)
    offset = len(header)
    rows = 0
    for rows, raw in enumerate(stream, 1):
        sha.update(raw)
        hit = hits.get(raw.partition(b"\t")[0])
        if hit is not None:
            cells = raw.rstrip(b"\r\n").split(b"\t")
            if len(cells) != len(columns):
                raise ValueError("Malformed matched node row")
            label = cells[name_index].decode()
            hit.append([rows + 1, offset, hashlib.sha256(raw).hexdigest(), bool(label.strip())])
        offset += len(raw)
    return {key.decode(): value for key, value in hits.items()}, {
        "rows": rows, "bytes": offset, "sha256": sha.hexdigest()
    }


def october(path, requested):
    # Parse only the SHA-256-verified bytes; never reopen an independently hashed path.
    snapshot = read(path, ARCHIVE)
    members = {}
    with tarfile.open(fileobj=io.BytesIO(snapshot), mode="r|gz") as archive:
        for entry in archive:
            if entry.name not in (NODE_MEMBER, "manifest.json"):
                continue
            if not entry.isfile() or entry.name in members:
                raise ValueError("Missing regular, unique October member")
            stream = archive.extractfile(entry)
            if entry.name == NODE_MEMBER:
                hits, members[entry.name] = scan_nodes(stream, requested)
            else:
                raw = stream.read()
                if hashlib.sha256(raw).hexdigest() != MANIFEST:
                    raise ValueError("Wrong October manifest")
                members[entry.name] = json.loads(raw)
    if set(members) != {NODE_MEMBER, "manifest.json"}:
        raise ValueError("Required October archive members missing")
    measured = members[NODE_MEMBER]
    if measured != members["manifest.json"]["members"][NODE_MEMBER]:
        raise ValueError("October node digest, row count or size differs")
    return hits, measured


def state(matches):
    if not matches:
        return "absent"
    if len(matches) > 1:
        return "multiple"
    return "one_named" if matches[0][3] else "one_blank"


def comparison(rows, hits):
    states = {key: state(values) for key, values in hits.items()}
    node_counts = Counter(states.values())
    role_counts = {role: Counter() for role in ROLES}
    patterns = Counter()
    rows_with = Counter()
    self_loops = 0
    for _, _, _, subject, obj in rows:
        affected = set()
        for role, node in zip(ROLES, (subject, obj), strict=True):
            if node is not None:
                role_counts[role][states[node]] += 1
                affected.add(states[node])
        patterns["+".join(sorted(affected))] += 1
        rows_with.update(affected)
        self_loops += subject is not None and subject == obj
    return {
        "nodes_by_state": {s: node_counts[s] for s in STATES},
        "occurrences_by_disjoint_state_set": dict(patterns),
        "occurrences_touching_each_state": {s: rows_with[s] for s in STATES},
        "roles_by_state": {r: {s: role_counts[r][s] for s in STATES} for r in ROLES},
        "both_affected_roles_same_id": self_loops,
        "all_affected_roles_have_one_named_match": patterns["one_named"],
        "at_least_one_affected_role_unresolved": len(rows) - patterns["one_named"],
    }


def publish(path, payload):
    # Link a completed private inode exclusively and verify that exact inode through readback.
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        temp = Path(staging) / "receipt"
        with os.fdopen(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600), "w+b") as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
            os.link(temp, path)
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as saved:
                info = os.fstat(saved.fileno())
                if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                        or not os.path.samestat(info, os.fstat(out.fileno())) or saved.read() != payload
                        or not os.path.samestat(info, path.lstat())):
                    raise ValueError("Private readback mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inventory", "scope", "baseline", "archive", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    base = json.loads(read(args.baseline, BASE))
    eligible, shards = september(args.inventory, args.scope, base, args.ordinal)
    hits, measured = october(args.archive, eligible.nodes)
    data = {
        "schema": "september-eligible-labels-october-v1",
        "september_release_manifest": base["release_manifest_sha256"],
        "september_node_member": base["node_member_sha256"],
        "september_inventory_manifest": INVENTORY, "scope_manifest": base["scope_sha256"],
        "scope_replay": REPLAY, "september_full_gap_receipt": BASE,
        "october_archive": ARCHIVE, "october_manifest": MANIFEST, "october_node_member": measured,
        "ordinal_control": args.ordinal, "september_partitions_read": shards,
        "complete_eligible_denominator": base["eligible"]["population"],
        "occurrence_columns": ["original_ordinal", "occurrence_id", "row_sha256", "gap_subject", "gap_object"],
        "october_hit_columns": ["physical_line", "byte_offset", "row_sha256", "has_nonblank_name"],
        "occurrences": sorted(eligible.rows), "october_exact_id_rows": hits,
        "summary": comparison(eligible.rows, hits),
        "scientific_credit": 0, "calibration_credit": 0, "production_credit": 0,
    }
    payload = gzip.compress((json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode(),
                            compresslevel=5, mtime=0)
    publish(args.out, payload)
    print(hashlib.sha256(payload).hexdigest(), len(eligible.rows), len(hits))


if __name__ == "__main__":
    main()
