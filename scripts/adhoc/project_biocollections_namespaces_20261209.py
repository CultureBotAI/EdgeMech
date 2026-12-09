"""Project public NCBI collection-code authority for #321, 2026-12-09.

Input is a fixed Ccode_dump.txt. Output contains only unique registered culture
collection prefixes, numeric registry IDs and source row hashes, with no contact
or specimen metadata. Membership authenticates a prefix, never a specimen.
"""

import argparse
import re
from collections import defaultdict
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

REGISTRY = "0918993581c8d4b354915484092883ea68faeb7c09799adb2b37bc067d2c246b"


def projection(data):
    header, *rows = data.splitlines(keepends=True)
    assert header.split(b"\t|\t")[3] == b"coll_code"
    candidates = defaultdict(list)
    for line_number, row in enumerate(rows, 2):
        if not row.strip():
            continue
        values = [field.strip() for field in row.decode("utf-8").split("\t|")]
        code = values[3]
        if not re.fullmatch(r"[A-Z][A-Z0-9]{1,15}", code, re.ASCII):
            continue
        relevant = values[5] == "culture collection" and "culture-collection" in values[8].split(
            ","
        )
        candidates[code].append(
            (
                relevant,
                {
                    "coll_id": int(values[0]),
                    "inst_id": int(values[1]),
                    "source_line": line_number,
                    "source_row_sha256": digest(row),
                },
            )
        )
    return {
        "registry_sha256": digest(data),
        "prefixes": {
            code: entries[0][1]
            for code, entries in candidates.items()
            if len(entries) == 1 and entries[0][0]
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save_once(args.output, encoded(projection(checked(args.source, REGISTRY))))
