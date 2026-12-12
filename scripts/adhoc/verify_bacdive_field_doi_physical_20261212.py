"""Verify the September physical rows behind the inverse field-DOI index, #321, 2026-12-12.

Run pilot then full with --release (merged release directory), --scope (selected-scope-v1)
and --out (directory holding the immutable SQLite indexes). Each pass hashes the precise
release byte stream used for row checks. Only physical and bibliographic metadata is saved.
"""

import argparse
import hashlib
import json
import re
import sqlite3
import zlib
from bisect import bisect_left
from contextlib import closing
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE, RULE, SCOPE
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

from edgemech.literature_probe import identifier

MEMBER_NAME = "merged-kg_edges.tsv"
INDEX = {
    "pilot": ("flat.sqlite", "3022bc9ff0f774126ad8a8cbce7bbc4e0c1c75ec1503bc3df1a0938b2743a332"),
    "full": ("full.sqlite", "a667c2d78427cd005f4ff153f79494b19c0ad85b1e4e367e23e3c71a11a5b4d5"),
}
PILOT_ORDINAL = 4391464
PILOT_WORK = "10.1099/ijsem.0.001930"
ELIGIBILITY_RECEIPT = "3ee8ffc808f8fb08f31943bf59bc5af6244d95ecd6415d5baf6828d3a7108028"
DOI_START = ("10.", "doi:", "https://doi.org/", "https://dx.doi.org/")


def release_keys(cell):
    """Use the released DOI roster's pipe-token and explicit DOI rules."""
    keys = set()
    for token in cell.decode().split("|"):
        value = token.strip()
        if value.lower().startswith(DOI_START):
            keys.add(identifier(value)[1])
        else:
            require(not re.search(r"10\.[0-9]{4,9}/\S", value), "Unsupported embedded release DOI")
    return keys


def bitmaps(directory, scope):
    require(
        scope["phase"] == "full"
        and scope["rule"] == RULE
        and scope["release_manifest_sha256"] == RELEASE
        and scope["edge_member_sha256"] == MEMBER,
        "Unexpected release or scope rule",
    )
    previous = eligible = 0
    ends, segments = [], []
    for i, shard in enumerate(scope["partitions"]):
        start, end = shard["first"], shard["last"]
        count = end - start + 1
        require(shard["index"] == i and start == previous + 1 and count > 0, "Invalid scope bounds")
        raw = zlib.decompress(checked_file(directory / shard["file"], shard["sha256"]))
        require(
            digest(raw) == shard["bitmap_sha256"] and len(raw) == (count + 7) // 8,
            "Invalid scope bitmap",
        )
        ones = int.from_bytes(raw, "little").bit_count()
        require(
            (not count % 8 or not raw[-1] >> (count % 8))
            and ones == shard["eligible"]
            and count - ones == shard["excluded"],
            "Invalid eligibility counts or padding",
        )
        ends.append(end)
        segments.append((start, raw))
        previous = end
        eligible += ones
    require(
        previous == scope["occurrences"]
        and eligible == scope["eligible"]
        and previous - eligible == scope["excluded"],
        "Incomplete scope bitmaps",
    )
    return ends, segments


def check_row(n, raw, expected, columns, scope_bits):
    ordinal, saved_urn, saved_hash, saved_pred, saved_doi = expected
    ends, segments = scope_bits
    require(ordinal == n and 1 <= n <= ends[-1], f"Invalid indexed ordinal {n}")
    first, bitmap = segments[bisect_left(ends, n)]
    offset = n - first
    require(bitmap[offset // 8] & (1 << (offset % 8)), f"Excluded ordinal {n}")
    width, pred, source, pubs = columns
    cells = raw.rstrip(b"\r\n").split(b"\t")
    require(
        len(cells) == width
        and cells[pred].decode() == saved_pred
        and cells[source] == b"infores:bacdive",
        f"Producer or predicate differs at {n}",
    )
    row_sha = digest(raw)
    urn = occurrence_id(
        manifest_sha256=RELEASE,
        member=MEMBER_NAME,
        member_sha256=MEMBER,
        row_number=n,
        row_sha256=row_sha,
    )
    require((row_sha, urn) == (saved_hash, saved_urn), f"Physical occurrence differs at {n}")
    require(
        release_keys(cells[pubs]) == ({saved_doi} if saved_doi is not None else set()),
        f"Released DOI set differs at {n}",
    )
    return cells[pubs].decode()


def compare(stream, member, db, scope_bits, *, on_verified=None):
    ordered = iter(
        db.execute(
            "SELECT ordinal,occurrence_id,row_sha256,predicate,release_doi "
            "FROM originals ORDER BY ordinal"
        )
    )
    next_row = next(ordered, None)
    header = stream.readline()
    labels = header.rstrip(b"\r\n").split(b"\t")
    names = (b"predicate", b"primary_knowledge_source", b"publications")
    require(all(labels.count(k) == 1 for k in names), "Missing or repeated release column")
    columns = (len(labels), *(labels.index(k) for k in names))
    sha = hashlib.sha256(header)
    size = len(header)
    n = verified = with_doi = 0
    control = None
    for n, raw in enumerate(stream, 1):
        sha.update(raw)
        size += len(raw)
        if next_row is None or n != next_row[0]:
            continue
        publications = check_row(n, raw, next_row, columns, scope_bits)
        if on_verified is not None:
            on_verified(next_row, publications)
        if n == PILOT_ORDINAL:
            control = dict(
                zip(
                    ("ordinal", "occurrence_id", "row_sha256", "predicate", "release_doi"),
                    next_row,
                    strict=True,
                )
            )
        with_doi += next_row[4] is not None
        verified += 1
        next_row = next(ordered, None)
    require(next_row is None, "Unreached or repeated indexed ordinal")
    require(
        (sha.hexdigest(), size, n) == (member["sha256"], member["bytes"], member["rows"])
        and n == scope_bits[0][-1],
        "Release member bytes, length or scope extent differs",
    )
    return verified, with_doi, control


def verify_distinct_field_keys(db):
    for (key,) in db.execute("SELECT DISTINCT doi FROM works"):
        require(isinstance(key, str) and key and key == key.lower(), "Unnormalized field DOI")
    require(
        db.execute(
            "SELECT 1 FROM works w LEFT JOIN originals o ON o.ordinal=w.ordinal "
            "WHERE o.ordinal IS NULL OR w.doi=o.release_doi LIMIT 1"
        ).fetchone()
        is None,
        "Orphaned or already-released field DOI",
    )


def checked_scope(release, scope_dir):
    source = json.loads(checked_file(release / "manifest.json", RELEASE))
    member = source["members"][MEMBER_NAME]
    require(member["sha256"] == MEMBER, "Different release member")
    scope = json.loads(checked_file(scope_dir / "selected-scope-manifest.json", SCOPE))
    receipt = json.loads(checked_file(scope_dir / "verification-receipt.json", ELIGIBILITY_RECEIPT))
    require(
        receipt["selected_manifest_sha256"] == SCOPE
        and receipt["compared_every_ordinal_to_source"] is True,
        "Unexpected scope receipt",
    )
    return member, scope, bitmaps(scope_dir, scope)


def inspect(mode, release, scope_dir, directory):
    member, scope, bits = checked_scope(release, scope_dir)
    name, index_sha = INDEX[mode]
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked_file(directory / name, index_sha))
        db.execute("PRAGMA query_only=ON")
        with (release / MEMBER_NAME).open("rb") as stream:
            verified, with_doi, control = compare(stream, member, db, bits)
        require(control is not None, "Missing physical control")
        (originals,) = db.execute("SELECT count(*) FROM originals").fetchone()
        (pairs,) = db.execute("SELECT count(*) FROM works").fetchone()
        require(
            verified == originals and (mode != "pilot" or originals == pairs == 1),
            "Incomplete original or pilot coverage",
        )
        require(
            db.execute(
                "SELECT 1 FROM originals o WHERE NOT EXISTS "
                "(SELECT 1 FROM works w WHERE w.ordinal=o.ordinal) LIMIT 1"
            ).fetchone()
            is None,
            "Original lacks a field work",
        )
        verify_distinct_field_keys(db)
        require(
            db.execute("SELECT doi FROM works WHERE ordinal=?", (PILOT_ORDINAL,)).fetchall()
            == [(PILOT_WORK,)],
            "Incorrect field-work control",
        )
    return dict(
        mode=mode,
        index_sha256=index_sha,
        release_manifest_sha256=RELEASE,
        edge_member_sha256=MEMBER,
        edge_member_bytes=member["bytes"],
        release_rows=member["rows"],
        scope_sha256=SCOPE,
        scope_receipt_sha256=ELIGIBILITY_RECEIPT,
        scope_partitions=len(bits[0]),
        scope_eligible=scope["eligible"],
        scope_excluded=scope["excluded"],
        originals_verified=verified,
        without_release_doi=verified - with_doi,
        with_different_release_doi=with_doi,
        indexed_work_pairs=pairs,
        control=control,
    )


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("mode", choices=INDEX)
    for name in ("release", "scope", "out"):
        args.add_argument("--" + name, type=Path, required=True)
    options = args.parse_args()
    pilot_path = options.out / "physical-pilot.json"
    if options.mode == "full":
        pilot = encoded(inspect("pilot", options.release, options.scope, options.out))
        require(pilot_path.read_bytes() == pilot, "Saved physical pilot differs")
    result = inspect(options.mode, options.release, options.scope, options.out)
    if options.mode == "full":
        require(
            result["control"] == json.loads(pilot)["control"], "Full control differs from pilot"
        )
        result["pilot_sha256"] = digest(pilot)
    publish(
        options.out / ("physical-" + options.mode + ".json"), encoded(result), allow_identical=True
    )


if __name__ == "__main__":
    main()
