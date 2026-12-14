"""Independently count #333's exact release-field filter with SQL, 2026-12-09.

Read the frozen TSV and the aggregate scope proof; emit one private counts-only
receipt for original ordinals 640001–660000 or the entire release.
"""
import argparse
import hashlib
import json
from pathlib import Path

import duckdb
from prepare_bacdive_citation_20261208 import save_once

MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
PROFILE = "e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc"
SQL = """
WITH numbered AS (
    SELECT row_number() OVER () AS ordinal, primary_knowledge_source, predicate, object, has_percentage
    FROM read_csv(?, delim='\t', header=true, quote='', escape='', parallel=false, all_varchar=true)
), selected AS (
    SELECT ordinal, primary_knowledge_source = 'infores:metatraits' AS source_matches,
           predicate = 'biolink:has_phenotype' AND object = 'METPO:1000666' AS header_matches,
           has_percentage = '0.0' AS literal_zero
    FROM numbered WHERE ordinal BETWEEN ? AND ?
)
SELECT count(*) AS input_rows, count(*) FILTER (WHERE source_matches) AS source_rows,
       count(*) FILTER (WHERE source_matches AND header_matches) AS generic_shape,
       count(*) FILTER (WHERE source_matches AND header_matches AND literal_zero) AS literal_zero,
       count(*) FILTER (WHERE source_matches AND header_matches AND literal_zero IS NOT TRUE) AS other_percentage,
       count(*) FILTER (WHERE ordinal = 649340 AND source_matches AND header_matches AND literal_zero) AS anchor_rows
FROM selected
"""


def measure(tsv, profile, phase):
    source_proof = profile.read_bytes()
    if hashlib.sha256(source_proof).hexdigest() != PROFILE:
        raise ValueError("Unexpected scope profile")
    source = json.loads(source_proof)["by_source"]["infores:metatraits"]
    if source["excluded"] != 0:
        raise ValueError("Source eligibility must be checked per ordinal")
    before = tsv.stat()
    with tsv.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != MEMBER:
            raise ValueError("Release digest mismatch")
    first, last = (640_001, 660_000) if phase == "canary" else (1, 17_637_435)
    with duckdb.connect(config={"threads": "1", "preserve_insertion_order": "true"}) as db:
        result = db.execute(SQL, [str(tsv), first, last])
        counts = dict(zip((col[0] for col in result.description), result.fetchone(), strict=True))
    after = tsv.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise ValueError("Release changed during replay")
    if (counts["input_rows"] != last - first + 1 or counts["anchor_rows"] != 1
            or counts["generic_shape"] != counts["literal_zero"] + counts["other_percentage"]
            or (phase == "full" and counts["source_rows"] != source["eligible"])):
        raise ValueError("Independent ordinal or source reconciliation failed")
    return dict(phase=phase, first=first, last=last, release_member_sha256=MEMBER, scope_profile_sha256=PROFILE,
                counts=counts, scientific_review_credit=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tsv", "profile", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    report = measure(args.tsv, args.profile, args.phase)
    encoded = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.output, encoded)
    if args.output.read_bytes() != encoded:
        raise ValueError("Saved SQL readback differs")
    print(hashlib.sha256(encoded).hexdigest(), report["counts"])
