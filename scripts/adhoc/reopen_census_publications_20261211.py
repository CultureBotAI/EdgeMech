"""Reopen the literal publications cell on enrolled September originals, 2026-12-11.

Inputs are the pinned physical member, enrollment and a chosen control ordinal.
The output is an ID-only case table with the complete publication cell. A separate
column identifies any explicit PubMed tokens in PREGO's own evidence field.
"""

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_ledger(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, "Enrollment digest differs")
    result = {}
    for line in data.decode().splitlines():
        ordinal, identity, row_sha, role = line.split("\t")
        n = int(ordinal)
        require(n > 0 and str(n) == ordinal and n not in result, "Invalid or duplicate release ordinal")
        urn = occurrence_id(manifest_sha256=MANIFEST, member="merged-kg_edges.tsv",
                            member_sha256=MEMBER, row_number=n, row_sha256=row_sha)
        require(urn == identity, "Enrollment identity differs")
        result[n] = (identity, row_sha, role)
    return result


def cell(n, raw, header, ident):
    require(digest(raw) == ident[1], "Release row digest differs")
    fields = dict(zip(header, raw.decode().removesuffix("\n").split("\t"), strict=True))
    return {"ordinal": n, "occurrence_id": ident[0], "row_sha256": ident[1], "census_role": ident[2],
            "primary_source": fields["primary_knowledge_source"], "publications": fields["publications"],
            "prego_evidence_pmids": re.findall(r"(?i)\bPMID:([1-9][0-9]*)\b", fields["prego_evidence"])}


def run(args):
    ledger = load_ledger(args.enrollment, args.enrollment_sha256)
    require(args.control in ledger, "Control absent from enrollment")
    inputs = {"release_member_sha256": MEMBER, "enrollment_sha256": args.enrollment_sha256}
    control = None
    if args.pilot:
        data = args.pilot.read_bytes()
        require(digest(data) == args.pilot_sha256, "Pilot file digest differs")
        control = json.loads(data)
        require(control["inputs"] == inputs and len(control["rows"]) == 1
                and type(control["rows"][0]["ordinal"]) is int
                and control["rows"][0]["ordinal"] == args.control, "Pilot is outside the requested scope")
    selected = ledger if control else {args.control: ledger[args.control]}
    found = []
    with args.member.open("rb") as stream:
        raw_header = next(stream)
        hasher = hashlib.sha256(raw_header)
        header = raw_header.decode().removesuffix("\n").split("\t")
        for n, raw in enumerate(stream, 1):
            hasher.update(raw)
            if n in selected:
                row = cell(n, raw, header, ledger[n])
                if control and n == args.control:
                    require(encode({"inputs": inputs, "rows": [row]}) == data, "Control did not reproduce")
                found.append(row)
    require(hasher.hexdigest() == MEMBER and len(found) == len(selected), "Physical member or scope differs")
    payload = encode({"inputs": inputs, "rows": found})
    with tempfile.NamedTemporaryFile(dir=args.out.parent) as tmp:
        tmp.write(payload)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, args.out)
    require(args.out.read_bytes() == payload, "Persisted output differs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("member", "enrollment", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--control", type=int, required=True)
    parser.add_argument("--enrollment-sha256", required=True)
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--pilot-sha256")
    args = parser.parse_args()
    if bool(args.pilot) != bool(args.pilot_sha256):
        parser.error("--pilot and --pilot-sha256 must be supplied together")
    run(args)
