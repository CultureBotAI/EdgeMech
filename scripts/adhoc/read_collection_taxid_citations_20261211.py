"""Export one collection assignment and its source records from the verified private lookup."""

import argparse
import json
from pathlib import Path

from bacdive_private_report_20261210 import publish
from trace_collection_taxid_citations_20261211 import one, packed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", required=True, type=Path)
    parser.add_argument(
        "--sha256", required=True, help="Expected full digest from the received manifest"
    )
    parser.add_argument("--ordinal", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = packed(args.full, args.sha256)
    matches = [row for row in report["originals"] if row["ordinal"] == args.ordinal]
    if len(matches) != 1:
        raise ValueError("Ordinal is outside the primary collection source family")
    packet = one(report, matches[0])
    packet.update(
        lookup_sha256=args.sha256, inputs=report["inputs"], scientific_assessments_added=0
    )
    publish(
        args.out, (json.dumps(packet, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    )


if __name__ == "__main__":
    main()
