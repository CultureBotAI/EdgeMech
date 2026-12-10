"""Check native TSV differences on four verified runs for assay-metadata #22 and KG #2157.

Inputs are one-well or complete-kit run directories. Output is a private count receipt.
2026-12-10.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_bacdive_citation_20261208 import save_once  # noqa: E402
from replay_valine_well_20261210 import (  # noqa: E402
    ASSAY,
    EC,
    GO,
    SIGN,
    SUBJECT,
    previous,
    read_private,
)

PINS = {
    "one-well": [
        "b8653066bc339446a768ccfc9393ae3967839ba1d1d2bc602c14ae0e4f8ad229",
        "d436b3102c82b19ce8834943667f59e313f572fce804ec8066076967bec38420",
        "ffb480e023dc291826b5ab6900c3a9cbbfc78285895d8e62431063110fb9316d",
        "3e567d91ae7f6f9a23bec42c873fd35a307e0a38e2cb34ac72ff3736b5285a05",
    ],
    "all-kits": [
        "294ee16b616d746c129bce61763af3dd345cba77e58c56931218f231b6438d52",
        "57b269bfdbf791bf68d80728650450757b4e0f92444394160fec38a48b07be16",
        "9ae09ca3215100b264ee56e18ebf21a461906f0f3af75010a0183db45633de19",
        "69423f59beb0c0d0dcd4d7c3cdbd29fafb97371d40622a276b32d5e75757a192",
    ],
}


def tables(path, pin):
    receipt = json.loads(previous.checked(path / "receipt.json", pin))
    output = {}
    for table, expected in receipt["graph"].items():
        raw = previous.checked(path / "transformed/bacdive" / f"{table}.tsv", expected["sha256"])
        header, *lines = raw.splitlines(keepends=True)
        previous.require(len(lines) == expected["rows"], "Unexpected native row count")
        output[table] = (header, Counter(lines))
    return output


def checked_changes(before, after, expected_removed, expected_added):
    """Compare complete physical rows, then check the multiplicity of each changed identity."""
    header, original = before
    new_header, candidate = after
    previous.require(header == new_header, "Different native TSV headers")
    removed, added = original - candidate, candidate - original
    columns = header.decode().rstrip("\r\n").split("\t")
    keys = (
        [columns.index(name) for name in ("subject", "predicate", "object")]
        if "subject" in columns
        else [columns.index("id")]
    )

    def identities(delta):
        result = Counter()
        for line, count in delta.items():
            values = line.decode().rstrip("\r\n").split("\t")
            result[tuple(values[col] for col in keys)] += count
        return result

    previous.require(identities(removed) == Counter(expected_removed), "Unexpected removed rows")
    previous.require(identities(added) == Counter(expected_added), "Unexpected added rows")
    return {
        "unchanged": (original & candidate).total(),
        "removed": removed.total(),
        "added": added.total(),
    }


def compare(paths, phase):
    old, changed, parent, repaired = [
        tables(path, pin) for path, pin in zip(paths, PINS[phase], strict=True)
    ]
    signed_well = (SUBJECT, SIGN, ASSAY)
    targets = [(ASSAY, "MICRO:0001206", value) for value in (EC, GO)]
    strains = [(SUBJECT, SIGN, value) for value in (EC, GO)]
    removed_nodes = [(EC,), (GO,)] if phase == "one-well" else [(EC,)]
    historical = {
        "nodes": checked_changes(old["nodes"], changed["nodes"], removed_nodes, []),
        "edges": checked_changes(
            old["edges"], changed["edges"], [*targets, *strains, signed_well], []
        ),
    }
    maintained = {
        "nodes": checked_changes(parent["nodes"], repaired["nodes"], [], []),
        "edges": checked_changes(parent["edges"], repaired["edges"], [], [signed_well]),
    }
    return {
        "phase": phase,
        "receipt_sha256_in_cli_order": PINS[phase],
        "historical_kit_change": historical,
        "maintained_producer_change": maintained,
        "strain_count": 1,
        "scientific_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=PINS)
    for name in ("baseline", "candidate", "parent", "repaired", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    data = compare([args.baseline, args.candidate, args.parent, args.repaired], args.phase)
    encoded = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
    save_once(args.output, encoded)
    read_private(args.output, encoded)
    print(previous.digest(encoded))


if __name__ == "__main__":
    main()
