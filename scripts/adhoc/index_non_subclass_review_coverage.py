"""Index September release eligibility and dated physical review coverage, 2026-12-14.

Inputs are the edge member, signed eligibility manifest and shards, and sealed
cohort SQLite file. Output is a ZIP with one status byte per tested ordinal,
group counts and input digests. See docs/validation/non-subclass-ordinal-index.md.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import zlib
from collections import Counter
from contextlib import closing
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from kg_microbe_curation.identity import occurrence_id

COHORTS = ("combined", "public_m5", "registered_m5")
BITS = {
    "eligible": 1,
    "non_subclass": 2,
    "combined_documented": 4,
    "combined_authored": 8,
    "public_m5_documented": 16,
    "public_m5_authored": 32,
    "registered_m5_documented": 64,
    "registered_m5_authored": 128,
}
AUTHORED = {"authored", "authored_and_historical", "m1_only_six_axis"}
ROLES = AUTHORED | {"historical_only", "reported_only"}


def checked(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Input digest differs from {expected}")
    return data


def memberships(path, digest, staging):
    # SQLite reads only the authenticated main file, independently of live WAL files.
    snapshot = staging / "cohort.sqlite"
    snapshot.write_bytes(checked(path.read_bytes(), digest))
    rows = {}
    m1_only = set()
    with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        for ordinal, occ, sha, role, pred, src in db.execute(
            "SELECT o,occ,h,role,pred,src FROM ph"
        ):
            if ordinal in rows or role not in ROLES:
                raise ValueError("Duplicate physical ordinal or unknown combined role")
            if role == "m1_only_six_axis":
                m1_only.add(ordinal)
            mask = BITS["combined_documented"] | (
                BITS["combined_authored"] if role in AUTHORED else 0
            )
            rows[ordinal] = (occ, sha, pred, src, mask)
        for table, name in (("pub", "public_m5"), ("reg", "registered_m5")):
            for ordinal, occ, sha, role in db.execute(f"SELECT o,occ,h,role FROM {table}"):
                if ordinal not in rows or role not in ROLES - {"m1_only_six_axis"}:
                    raise ValueError(f"Invalid {table} cohort member")
                bound_occ, bound_sha, pred, src, mask = rows[ordinal]
                parent = "combined" if table == "pub" else "public_m5"
                if (
                    ordinal in m1_only
                    or (occ, sha) != (bound_occ, bound_sha)
                    or mask & BITS[f"{name}_documented"]
                    or not mask & BITS[f"{parent}_documented"]
                    or (role in AUTHORED and not mask & BITS[f"{parent}_authored"])
                ):
                    raise ValueError(f"Conflicting {table} cohort identity or role")
                mask |= BITS[f"{name}_documented"]
                if role in AUTHORED:
                    mask |= BITS[f"{name}_authored"]
                rows[ordinal] = (occ, sha, pred, src, mask)
    return rows


def scope_shards(path, scope):
    first = 1
    eligible = 0
    for index, part in enumerate(scope["partitions"]):
        n = part["last"] - first + 1
        filename = part["file"]
        if (
            part["first"] != first
            or part["index"] != index
            or n < 1
            or Path(filename).name != filename
        ):
            raise ValueError("Invalid eligibility partition")
        packed = checked((path.parent / filename).read_bytes(), part["sha256"])
        bits = checked(zlib.decompress(packed), part["bitmap_sha256"])
        count = int.from_bytes(bits, "little").bit_count()
        if (
            len(bits) != (n + 7) // 8
            or (n % 8 and bits[-1] >> (n % 8))
            or count != part["eligible"]
            or n - count != part["excluded"]
        ):
            raise ValueError("Eligibility bitmap and partition counts disagree")
        yield first, n, bits
        first += n
        eligible += count
    if (
        first - 1 != scope["occurrences"]
        or eligible != scope["eligible"]
        or scope["excluded"] != first - 1 - eligible
    ):
        raise ValueError("Eligibility partition totals disagree")


def group_table(counts):
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(
        [
            "source",
            "predicate",
            "eligible_non_subclass",
            *[
                f"{cohort}_{stat}"
                for cohort in COHORTS
                for stat in ("documented", "authored", "outside_documented", "without_authored")
            ],
        ]
    )
    for (source, pred), flags in sorted(counts.items()):
        total = flags.total()
        row = [source.decode(), pred.decode(), total]
        for name in COHORTS:
            doc, authored = (
                sum(n for mask, n in flags.items() if mask & BITS[f"{name}_{s}"])
                for s in ("documented", "authored")
            )
            row.extend((doc, authored, total - doc, total - authored))
        writer.writerow(row)
    return output.getvalue()


def run(edges, scope_path, scope_digest, cohort, cohort_digest, out, ordinal=None):
    scope = json.loads(checked(scope_path.read_bytes(), scope_digest))
    if scope["format"] != "edgemech-release-eligibility/v1":
        raise ValueError("Unknown eligibility format")
    if ordinal is not None and not 1 <= ordinal <= scope["occurrences"]:
        raise ValueError("Ordinal outside release")
    if os.path.lexists(out):
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as name:
        staging = Path(name).resolve()
        members = memberships(cohort, cohort_digest, staging)
        member_count = len(members)
        status = bytearray()
        groups = {}
        digest = hashlib.sha256()
        with edges.open("rb") as stream:
            header = stream.readline()
            digest.update(header)
            columns = header.rstrip(b"\r\n").split(b"\t")
            source = columns.index(b"primary_knowledge_source")
            predicate = columns.index(b"predicate")
            split_limit = max(source, predicate) + 1
            for first, size, bits in scope_shards(scope_path, scope):
                for offset in range(size):
                    o = first + offset
                    raw = stream.readline()
                    if not raw:
                        raise ValueError("Release is shorter than eligibility bitmap")
                    digest.update(raw)
                    member = members.pop(o, None)
                    selected = ordinal is None or o == ordinal
                    eligible = (bits[offset >> 3] >> (offset & 7)) & 1
                    mask = eligible
                    if member or (eligible and selected):
                        cells = raw.split(b"\t", split_limit)
                        src, pred = cells[source].rstrip(b"\r\n"), cells[predicate].rstrip(b"\r\n")
                        if member:
                            occ, sha, saved_pred, saved_src, roles = member
                            row_sha = hashlib.sha256(raw).hexdigest()
                            identity = occurrence_id(
                                manifest_sha256=scope["release_manifest_sha256"],
                                member=edges.name,
                                member_sha256=scope["edge_member_sha256"],
                                row_number=o,
                                row_sha256=row_sha,
                            )
                            if not eligible or (
                                occ,
                                sha,
                                saved_pred.encode(),
                                saved_src.encode(),
                            ) != (identity, row_sha, pred, src):
                                raise ValueError(f"Release identity mismatch at {o}")
                        if eligible and pred != b"biolink:subclass_of":
                            mask |= BITS["non_subclass"]
                            if member:
                                mask |= roles
                            if selected:
                                key = src, pred
                                if key not in groups:
                                    groups[key] = Counter()
                                groups[key][mask] += 1
                    if selected:
                        status.append(mask)
            if stream.read(1) or digest.hexdigest() != scope["edge_member_sha256"] or members:
                raise ValueError("Release digest, length or remaining cohort membership differs")
        meta = {
            "format": "edgemech-non-subclass-review-index/v1",
            "first_ordinal": ordinal or 1,
            "status_bytes": len(status),
            "bits": BITS,
            "source_eligibility_sha256": scope_digest,
            "release_member": edges.name,
            "release_sha256": digest.hexdigest(),
            "verified_cohort_originals": member_count,
            "cohort_sha256": cohort_digest,
            "status_sha256": hashlib.sha256(status).hexdigest(),
        }
        tmp = staging / "review.zip"
        with ZipFile(tmp, "x", compression=ZIP_DEFLATED) as archive:
            for member, content in (
                ("status.bin", status),
                ("groups.tsv", group_table(groups)),
                ("manifest.json", json.dumps(meta, indent=2) + "\n"),
            ):
                archive.writestr(ZipInfo(member), content, compress_type=ZIP_DEFLATED)
        os.link(tmp, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("edges", "scope", "cohort", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--scope-sha256", required=True)
    parser.add_argument("--cohort-sha256", required=True)
    parser.add_argument("--ordinal", type=int, help="Pilot a single one-based release ordinal")
    args = parser.parse_args()
    run(
        args.edges,
        args.scope,
        args.scope_sha256,
        args.cohort,
        args.cohort_sha256,
        args.out,
        args.ordinal,
    )
