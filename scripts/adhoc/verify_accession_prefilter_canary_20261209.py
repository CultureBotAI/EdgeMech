"""Reopen the #321 partition-150 prefilter and compare independent SQL and #383, 2026-12-09."""

import argparse
import json
import zlib
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from lookup_release_bacdive_citations_20261209 import CENSUS, SCOPE, checked, digest
from prepare_bacdive_citation_20261208 import encoded, save_once

FACTORED_SHA = "76bd21f7cfeadf0f59a33a985fb89610f4c57bf3d84fe60a2c85f78de143991e"
PREFILTER_SHA = "2f3c6545f854a44fb2ef00d15ee0db9028948370689a1ca2ea1573d0df365e92"
SQL = """
WITH parsed AS (
  SELECT row_number, string_split(decode(source_row), chr(9)) AS fields FROM src
), endpoints AS (
  SELECT row_number, unnest([fields[$subject], fields[$object]]) AS term FROM parsed
), per_endpoint AS (
  SELECT row_number,
    regexp_full_match(term, 'kgmicrobe[.]strain:[A-Z][A-Z0-9]*-[1-9][0-9]*')
      AND length(term) > length('kgmicrobe.strain:') + 3 AS supported,
    starts_with(term,'kgmicrobe.strain:') AND NOT starts_with(term,'kgmicrobe.strain:bacdive_') AS other_or_supported
  FROM endpoints
), per_row AS (
  SELECT row_number, bool_or(supported) AS s, bool_or(other_or_supported AND NOT supported) AS u
  FROM per_endpoint GROUP BY row_number
)
SELECT count(*), countif(s AND NOT u), countif(s AND u), countif(NOT s AND u), countif(NOT s AND NOT u)
FROM per_row
"""


def verify(census_dir, scope_dir, candidate, original):
    receipt = json.loads(checked(original, FACTORED_SHA))
    data = checked(candidate, PREFILTER_SHA)
    report = json.loads(data)
    (part,) = report["partitions"]
    census = json.loads(checked(census_dir / "census-manifest.json", CENSUS))
    scope = json.loads(checked(scope_dir / "selected-scope-manifest.json", SCOPE))
    source, selected = census["partitions"][150], scope["partitions"][150]
    bits = zlib.decompress(checked(scope_dir / selected["file"], selected["sha256"]))
    if (
        part["partition"] != receipt["partition"]
        or part["partition"] != 150
        or digest(bits) != selected["bitmap_sha256"]
        or (part["census_partition_sha256"], part["eligibility_bitmap_sha256"])
        != (source["sha256"], digest(bits))
        or bits != b"\xff" * 2500
        or report["census_sha256"] != CENSUS
        or report["scope_sha256"] != SCOPE
    ):
        raise ValueError("Different census/scope or partially selected partition")
    src = pq.read_table(
        pa.BufferReader(checked(census_dir / source["path"], source["sha256"])),
        columns=["row_number", "source_row"],
    )
    header = census["source"]["header"]
    with duckdb.connect(":memory:") as db:
        db.register("src", src)
        values = db.execute(
            SQL, {"subject": header.index("subject") + 1, "object": header.index("object") + 1}
        ).fetchone()
    keys = (
        "eligible",
        "supported_only",
        "supported_and_unsupported",
        "unsupported_only",
        "neither",
    )
    counts = report["counts"]
    if (
        report["phase"] != "canary"
        or part["counts"] != counts
        or tuple(counts[k] for k in keys) != values
        or values[0] != receipt["counts"]["eligible_occurrences"]
        or counts["supported"] != values[1] + values[2]
        or counts["supported"] != receipt["counts"]["eligible_with_supported_accession"]
        or counts["with_explicit_locator"]
        != values[0] - receipt["counts"]["eligible_without_explicit_locator"]
        or counts["supported_with_explicit_locator"] != 0
        or values != (20000, 19639, 0, 361, 0)
    ):
        raise ValueError("Saved counts differ from the independent sources")
    return {
        "verified": "partition_150_prefilter",
        "prefilter_sha256": digest(data),
        "factored_readback_sha256": FACTORED_SHA,
        "census_partition_sha256": source["sha256"],
        "eligibility_bitmap_sha256": digest(bits),
        "independent_sql_counts": dict(zip(keys, values, strict=True)),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "candidate", "original", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    data = encoded(verify(args.census, args.scope, args.candidate, args.original))
    save_once(args.output, data)
    if args.output.read_bytes() != data:
        raise ValueError("Saved canary readback differs")
    print(digest(data))
