"""Verify a one-original authored retrospective using caller-supplied files, 2026-12-12.

Pass the local report root, the expected new ordinal, and two sets of headerless
physical TSV, authored TSV and citation-index JSON. Authenticate the six input
files against the source owner's receipts before invoking this read-only check.
The JSON result reports verified coverage counts. It does not confer review credit.
"""

import argparse
import hashlib
import json
from pathlib import Path


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def ledger(path, columns):
    """Preserve the original line bytes so removal detects formatting changes."""
    result = {}
    for line in path.read_bytes().splitlines(keepends=True):
        fields = line.rstrip(b"\r\n").decode().split("\t")
        require(len(fields) == columns, "Unexpected ledger width")
        ordinal = int(fields[0])
        require(ordinal > 0 and ordinal not in result, "Duplicate or invalid ledger ordinal")
        result[ordinal] = (fields, line)
    return result


def read_snapshot(exact, authored, index):
    physical, reviewed = ledger(exact, 4), ledger(authored, 3)
    authored_roles = {"authored", "authored_and_historical"}
    roles = authored_roles | {"historical_only", "reported_only"}
    require(all(row[3] in roles for row, _ in physical.values()), "Unknown census role")
    expected = {n: row[:3] for n, (row, _) in physical.items() if row[3] in authored_roles}
    require(expected == {n: row for n, (row, _) in reviewed.items()}, "Authored projection differs")
    entries = json.loads(index.read_bytes())["originals"]
    ordinals = [entry["ordinal"] for entry in entries]
    require(all(type(n) is int for n in ordinals), "Index ordinal must be an integer")
    require(
        len(entries) == len(physical) and set(ordinals) == physical.keys(),
        "Index membership differs",
    )
    for item in entries:
        fields = physical[item["ordinal"]][0]
        require(
            fields[1:] == [item["occurrence_id"], item["row_sha256"], item["census_role"]],
            "Indexed physical identity or role differs",
        )
    return physical, reviewed, entries


def verify(root, ordinal, previous, current):
    before, before_authored, old_index = read_snapshot(*previous)
    after, after_authored, new_index = read_snapshot(*current)
    for old, new in ((before, after), (before_authored, after_authored)):
        require(new.keys() - old.keys() == {ordinal}, "Unexpected added physical identity")
        recovered = [line for n, (_, line) in new.items() if n != ordinal]
        require(recovered == [line for _, line in old.values()], "Predecessor ledger bytes differ")
    require(after[ordinal][0][3] == "authored", "New original lacks the ordinary authored role")
    recovered_index = [e for e in new_index if e["ordinal"] != ordinal]
    require(
        json.dumps(recovered_index, sort_keys=True) == json.dumps(old_index, sort_keys=True),
        "Predecessor index differs",
    )

    root = root.resolve(strict=True)
    for item in new_index:
        relative = Path(item["report_path"])
        require(not relative.is_absolute(), "Report locator must be relative to the supplied root")
        path = (root / relative).resolve(strict=True)
        require(path.is_relative_to(root) and path.is_file(), "Report outside root or not a file")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        require(
            digest == item["report_sha256"],
            f"Report checksum differs for ordinal {item['ordinal']}",
        )
    return {
        "physical_originals": len(after),
        "authored_originals": len(after_authored),
        "reports_verified": len(new_index),
        "newly_enrolled": 1,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("ordinal", type=int)
    for name in ("previous", "current"):
        cli.add_argument(
            f"--{name}",
            nargs=3,
            required=True,
            type=Path,
            metavar=("PHYSICAL_TSV", "AUTHORED_TSV", "INDEX_JSON"),
        )
    args = cli.parse_args()
    print(json.dumps(verify(args.root, args.ordinal, args.previous, args.current), sort_keys=True))
