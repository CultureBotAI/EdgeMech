"""Count only original identity matches in the named nonblind M5 inventories.

Single M1/M5 lookup for the 3451217 preparation, 2026-12-09. The M5 foreground
reader verifies registered hashes, emits only neutral counts, and never opens
the formal-reviewer supplemental file. The paired command saves locally.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys


INDEX = "0521a0b904fa397f1e196b9fdd646248357b16a17bfcc3206ac01fd8b26a61f6"
OCCURRENCE = "urn:kg-microbe:occurrence:v1:3e12e6241ae9a1c02516e3f69462c1e194a971f67e02faec99dd5c7e217725c3"
RELEASE_ROW = "663864866f498986c0c655745d66b389eb9cbc6458c494956af8ec79828fa4fa"
PRODUCER_ROW = "efc219341ae862d0f57c6e3a3b391ca4c820b557d0fe12f180450643904b1e1c"
TRIPLE = ("kgmicrobe.strain:bacdive_133200", "biolink:has_phenotype", "METPO:1000681")


def verify(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Registered identity inventory differs")
    return data


def inspect_value(value, counts):
    if isinstance(value, dict):
        for keys in (("subject", "predicate", "object"), ("subject_id", "predicate_id", "object_id")):
            if tuple(value.get(k) for k in keys) == TRIPLE:
                counts["exact_triple_same_object"] += 1
        source = value.get("origin_transform", value.get("origin", value.get("transform")))
        if source == "bacdive" and any(value.get(k) == 760955 for k in ("transform_row_number", "transform_number")):
            counts["bacdive_producer_ordinal"] += 1
        for key, item in value.items():
            if key in ("ordinal", "row_number", "global_number", "release_ordinal") and item == 3451217:
                counts["ordinal_value_only"] += 1
            inspect_value(key, counts)
            inspect_value(item, counts)
    elif isinstance(value, list):
        for part in value:
            inspect_value(part, counts)
    elif isinstance(value, str):
        for label, target in (("occurrence_id", OCCURRENCE), ("original_row_sha256", RELEASE_ROW),
                              ("producer_row_sha256", PRODUCER_ROW)):
            if value == target:
                counts[label] += 1


def audit(index):
    inventory = json.loads(verify(index, INDEX))
    results = []
    for entry in inventory["checks"].values():
        path = Path(entry["path"])
        if entry["chunk"] == "dc8929":
            if not any("formal-reviewer" in x for x in path.parts):
                raise ValueError("Unexpected historical inventory")
            continue
        if any("formal-reviewer" in x for x in path.parts):
            raise ValueError("Only nonblind historical inputs can be opened")
        data = verify(path, entry["sha256"])
        docs = [json.loads(line) for line in data.splitlines() if line] if path.suffix == ".jsonl" else [json.loads(data)]
        counts = Counter()
        for doc in docs:
            inspect_value(doc, counts)
        results.append({"chunk": entry["chunk"], "source_sha256": entry["sha256"], "documents": len(docs),
                        "match_counts": dict(counts)})
    if len(results) != 10:
        raise ValueError("Changed number of nonblind evidence files")
    return {"occurrence_id": OCCURRENCE, "source_index_sha256": INDEX, "nonblind_inputs": results,
            "empty_match_counts_mean_zero_in_tested_identity_fields": True, "formal_reviewer_input_read": False,
            "formal_queue_assigned_by_this_check": False, "scientific_credit": 0}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "inspect":
        print(json.dumps(audit(Path(sys.argv[2])), sort_keys=True))
    else:
        from prepare_bacdive_citation_20261208 import digest, encoded, save_once
        cli = argparse.ArgumentParser(description=__doc__)
        for option in ("host", "remote-python", "source-index"):
            cli.add_argument("--" + option, required=True)
        cli.add_argument("--output", type=Path, required=True)
        args = cli.parse_args()
        cmd = shlex.join([args.remote_python, "-", "inspect", args.source_index])
        remote = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", args.host, cmd],
                                input=Path(__file__).read_bytes(), stdout=subprocess.PIPE, check=True)
        data = encoded(json.loads(remote.stdout))
        save_once(args.output, data)
        verify(args.output, digest(data))
        print(digest(data))
