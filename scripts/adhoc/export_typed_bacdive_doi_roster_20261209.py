"""Export #402's unique typed DOI keys for #321 handoff, 2026-12-09.

Inputs are the independently verified mention Parquet, frozen SQLite catalogue and
#393 accession roster. Output is deterministic gzip over sorted UTF-8, one key
per LF-terminated line, with a private source/persistence verification receipt.
"""

import argparse
import gzip
import io
import json
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from lookup_release_bacdive_citations_20261209 import CATALOG, checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

DOI = "10.1099/ijsem.0.000893"
TYPED = ("reference_doi", "bibliography_doi")
ACCESSIONS = "44d1a5516aa27295764d52a8ff3b651d188dcc902eac8ce31214b3e0836d1a06"
PINS = {
    "pilot": (
        "515883fb3cd763eedd9a39d7454dd2978851161b53480a4572ce982f3f3e2f92",
        "48595b0626fd67900d570a60102b013077b2e0305dd062d4685871b115b57c8d",
    ),
    "full": (
        "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa",
        "1bf2800aa286b647b0ea364477506a8389d52b4737afb174ca4b0fb7afa9b70d",
    ),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def line_bytes(keys):
    values = set(keys)
    require(
        all(isinstance(k, str) and k and not any(c.isspace() for c in k) for k in values),
        "Unexpected empty or whitespace-bearing DOI key",
    )
    return b"".join(k.encode("utf-8") + b"\n" for k in sorted(values))


def gzip_bytes(data):
    stream = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=stream, mode="wb", compresslevel=9, mtime=0) as target:
        target.write(data)
    return stream.getvalue()


def mention_keys(data):
    rows = pq.ParquetFile(pa.BufferReader(data))
    found = set()
    for batch in rows.iter_batches(columns=["role", "normalized_doi"]):
        roles = batch.column(0).unique().to_pylist()
        require(
            all(role in TYPED for role in roles),
            "Unexpected source role in reference/bibliography DOI table",
        )
        found.update(batch.column(1).unique().to_pylist())
    return found


def accession_comparison(keys, previous, full):
    if full:
        require(
            previous <= keys, "An accession-derived bibliographic DOI is absent from the complete roster"
        )
    additions = keys - previous
    return {
        "accession_keys": len(previous),
        "full_containment_verified": full,
        "exported_also_in_accession": len(keys & previous),
        "exported_outside_accession": len(additions),
        "outside_accession_plain_sha256": digest(line_bytes(additions)),
    }


def run(args):
    parquet_sha, verification_sha = PINS[args.phase]
    proof = json.loads(checked(args.verification, verification_sha))
    require(
        proof["phase"] == args.phase and proof["verification"] == "passed", "Invalid input receipt"
    )
    keys = mention_keys(checked(args.mentions, parquet_sha))
    require(len(keys) == proof["typed_doi_keys"], "Source key count differs")
    full = args.phase == "full"
    source = json.loads(checked(args.accessions, ACCESSIONS))["result"]
    roles = source["identifiers_by_role"]
    previous = set(roles[TYPED[0]]) | set(roles[TYPED[1]])
    require(
        len(previous) == source["distinct_record_bibliographic_dois"] == 83013,
        "Wrong accession key source",
    )
    overlap = accession_comparison(keys, previous, full)
    plain = line_bytes(keys)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        query = (
            "SELECT DISTINCT normalized_doi COLLATE BINARY FROM doi_occurrences WHERE role IN (?,?)"
            + ("" if full else " AND normalized_doi=?")
            + " ORDER BY normalized_doi COLLATE BINARY"
        )
        rows = db.execute(query, TYPED if full else (*TYPED, DOI))
        independent = b"".join(k.encode("utf-8") + b"\n" for (k,) in rows)
    require(plain == independent, "Independent SQLite source keys or ordering differ")
    packed = gzip_bytes(plain)
    require(len(packed) <= 1024**2, "Gzip exceeds 1 MiB handoff limit")
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = args.output / "typed-doi-keys.txt.gz"
    save_once(path, packed)
    saved = path.read_bytes()
    require(
        saved == packed and gzip.decompress(saved) == independent, "Persisted gzip readback differs"
    )
    result = {
        "phase": args.phase,
        "source_roles": list(TYPED),
        "lines": len(keys),
        "plaintext_bytes": len(plain),
        "plaintext_sha256": digest(plain),
        "gzip_bytes": len(saved),
        "gzip_sha256": digest(saved),
        "zlib_version": zlib.ZLIB_RUNTIME_VERSION,
        "catalog_sha256": CATALOG,
        "mentions_sha256": parquet_sha,
        "independent_readback_sha256": verification_sha,
        "accession_source_sha256": ACCESSIONS,
        "accession_comparison": overlap,
        "scientific_review_credit": 0,
        "production_credit": 0,
    }
    receipt = encoded(result)
    target = args.output / "verification.json"
    save_once(target, receipt)
    require(target.read_bytes() == receipt, "Persisted receipt differs")
    print(digest(receipt), result["lines"], result["gzip_bytes"], result["gzip_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("pilot", "full"), required=True)
    for name in ("mentions", "verification", "catalog", "accessions", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    run(parser.parse_args())
