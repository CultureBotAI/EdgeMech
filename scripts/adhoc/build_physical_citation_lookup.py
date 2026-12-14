"""Build a September release-ordinal lookup for BacDive citation evidence, 2026-12-14.

Inputs are the sealed native position, locator, eligibility and source comparison
files. The local DuckDB output preserves citation roles and unresolved positions.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
from bacdive_oxygen_citation_paths import verified_database
from bacdive_product_citation_paths import MANIFEST_SHA
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output
from kg_microbe_curation.identity import occurrence_id
from measure_native_record_field_overlap import PINS as PRIOR_INPUTS
from measure_native_record_field_overlap import snapshot_inputs

PINS = {k: PRIOR_INPUTS[k] for k in ("positions", "status", "bridge", "fields", "halophily")}
PINS.update(
    nutrition=(
        "bacdive-trophic-type-citation-coverage-1117-20261214/comparison/full/candidate-pairs.tsv",
        "93248f89246dc0ea1d514929fd714a728b2b966430d19bf2f1b6a18579a4c927",
    ),
    observations=(
        "unresolved-source-observations-1116-20261214/cited-roles/full.tsv.gz",
        "3b39d05b762eb68d9394fc6312bd966253d522c38781bfa5d44a98d8661bf738",
    ),
)


def copy_native(db, path):
    # The frozen SQLite contains no DuckDB extensions or network dependencies.
    integer = {"data_line", "raw_index", "bacdive_id", "start_char", "end_char"}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as source:
        cur = source.execute("""
            SELECT p.*, k.indexed_work FROM positions p
            LEFT JOIN article_keys k USING(doi) ORDER BY p.data_line
        """)
        names = [c[0] for c in cur.description]
        types = [pa.int64() if name in integer else pa.string() for name in names]
        db.execute(
            "CREATE TEMP TABLE all_positions ("
            + ", ".join(name + (" BIGINT" if name in integer else " VARCHAR") for name in names)
            + ")"
        )
        while rows := cur.fetchmany(8192):
            columns = [pa.array(col, type=t) for col, t in zip(zip(*rows), types, strict=True)]
            db.register("batch_in", pa.Table.from_arrays(columns, names=names))
            db.execute("INSERT INTO all_positions SELECT * FROM batch_in")
            db.unregister("batch_in")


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
SCOPE_SHA = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
RELEASE_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"


def review_status(baseline, manifest_path, expected_sha, cohort_path=None):
    if manifest_path is None and expected_sha is None and cohort_path is None:
        return baseline, 1117, []
    if manifest_path is None or expected_sha is None:
        raise ValueError("Supply both the review manifest and its SHA-256")
    payload = manifest_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected_sha:
        raise ValueError("Review manifest digest mismatch")
    manifest = json.loads(payload)
    if (
        manifest["format"] != "edgemech-non-subclass-review-index/v1"
        or manifest["bits"] != BITS
        or manifest["first_ordinal"] != 1
        or manifest["release_sha256"] != RELEASE_SHA
        or manifest["source_eligibility_sha256"] != SCOPE_SHA
        or manifest["status_bytes"] != len(baseline)
    ):
        raise ValueError("Review manifest release, eligibility or encoding mismatch")
    status_path = manifest_path.with_name("coverage.bin")
    current = status_path.read_bytes()
    if hashlib.sha256(current).hexdigest() != manifest["status_sha256"]:
        raise ValueError("Review status digest mismatch")
    eligibility = bytes(i & 3 for i in range(256))
    physical = baseline.translate(eligibility)
    if current.translate(eligibility) != physical:
        raise ValueError("Review snapshot changed physical eligibility")
    cutoff = manifest["verified_cohort_originals"]
    if cohort_path is None:
        cohort_path = manifest_path.with_name("cohort.sqlite")
    expected = bytearray(physical)
    scope_bits = {"combined": 4, "public_origin": 16, "registered": 64}
    authored = {"authored", "authored_and_historical", "m1_only_six_axis"}
    with verified_database(cohort_path, manifest["cohort_sha256"]) as cohort:
        count = cohort.execute(
            "SELECT count(DISTINCT o) FROM cohort WHERE co='combined'"
        ).fetchone()[0]
        if count != cutoff:
            raise ValueError("Complete cohort count disagrees with manifest")
        for scope, ordinal, role in cohort.execute("SELECT co,o,role FROM cohort"):
            if not 1 <= ordinal <= len(expected):
                raise ValueError("Cohort ordinal outside release")
            if physical[ordinal - 1] == 3:
                documented = scope_bits[scope]
                expected[ordinal - 1] |= documented
                if role in authored:
                    expected[ordinal - 1] |= documented << 1
    if current != expected:
        raise ValueError("Review bytes disagree with retained cohort membership")
    dependencies = {8: 4, 16: 4, 32: 16 | 8, 64: 16, 128: 64 | 32}
    if any(
        value & bit and value & parents != parents
        for value in set(current)
        for bit, parents in dependencies.items()
    ):
        raise ValueError("Review cohorts violate documented or authored nesting")
    old = pa.Array.from_buffers(pa.uint8(), len(baseline), [None, pa.py_buffer(baseline)])
    new = pa.Array.from_buffers(pa.uint8(), len(current), [None, pa.py_buffer(current)])
    if not pc.bit_wise_and(new, old).equals(old):
        raise ValueError("Review successor withdraws existing membership")
    return (
        current,
        cutoff,
        [
            ("review_manifest", manifest_path.name, expected_sha),
            ("review_status", status_path.name, manifest["status_sha256"]),
            ("cohort", cohort_path.name, manifest["cohort_sha256"]),
        ],
    )


def add_numbered_fields(db, manifest, expected_sha, ordinal):
    """Add a separately reviewed field worksheet, pinned by its trusted packet manifest."""
    manifest_bytes = manifest.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != expected_sha:
        raise ValueError("Numbered field manifest digest mismatch")
    member = "field-pairs.tsv"
    entries = re.findall(
        r"^([0-9a-f]{64}) [ *](?:\./)?field-pairs\.tsv$", manifest_bytes.decode(), re.MULTILINE
    )
    if len(entries) != 1:
        raise ValueError("Expected exactly one field-pairs.tsv manifest entry")
    data = (manifest.parent / member).read_bytes()
    if hashlib.sha256(data).hexdigest() != entries[0]:
        raise ValueError("Numbered field worksheet digest mismatch")
    rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
    if not rows:
        raise ValueError("Empty numbered field worksheet")
    seen = set()
    for row in rows:
        number = int(row["ordinal"])
        key = (number, row["literal_doi"])
        if not key[1] or key in seen:
            raise ValueError("Empty or duplicated numbered field pair")
        seen.add(key)
        physical = occurrence_id(
            manifest_sha256=MANIFEST_SHA, member="merged-kg_edges.tsv", member_sha256=RELEASE_SHA,
            row_number=number, row_sha256=row["row_sha256"],
        )
        if row["occurrence_id"] != physical or not row["field_reference"].isdigit():
            raise ValueError("Invalid numbered field occurrence or reference")
    db.register("numbered_input", pa.Table.from_pylist(rows))
    db.execute("""
        CREATE TABLE numbered_field_sources AS
        SELECT ordinal::INTEGER AS ordinal, occurrence_id, row_sha256, bacdive_id::BIGINT AS bacdive_id,
               field_pointer, field_reference::BIGINT AS field_reference, numbered_doi_pointer,
               literal_doi, indexed_work FROM numbered_input
        WHERE ? IS NULL OR ordinal::INTEGER=? ORDER BY ordinal::INTEGER,literal_doi
    """, [ordinal, ordinal])
    db.unregister("numbered_input")
    invalid = db.execute("""
        SELECT count(*) FROM numbered_field_sources f WHERE NOT EXISTS (
            SELECT 1 FROM ordinal_status s JOIN record_locators l USING(ordinal)
            JOIN native_positions p ON p.bacdive_id=l.bacdive_id
            WHERE s.ordinal=f.ordinal AND (s.status & 3)=3 AND l.occurrence_id=f.occurrence_id
              AND l.bacdive_id=f.bacdive_id AND p.pointer=f.numbered_doi_pointer
              AND p.native_role='reference_doi' AND p.doi=f.literal_doi
              AND p.indexed_work=f.indexed_work
              AND starts_with(f.field_pointer, '/' || p.raw_index::VARCHAR || '/')
              AND NOT starts_with(f.field_pointer, '/' || p.raw_index::VARCHAR || '/Reference/')
              AND NOT starts_with(f.field_pointer, '/' || p.raw_index::VARCHAR || '/External links/literature')
        )
    """).fetchone()[0]
    if invalid:
        raise ValueError("Numbered field worksheet disagrees with physical or native position")
    db.execute("""
        INSERT INTO field_citations
        SELECT ordinal,occurrence_id,row_sha256,literal_doi,indexed_work,'numbered_native_field'
        FROM numbered_field_sources
    """)
    return [
        ("numbered_field_manifest", manifest.name, expected_sha),
        ("numbered_field_pairs", member, entries[0]),
    ]


def create_lookup(db, paths, ordinal, manifest_path=None, manifest_sha=None, cohort_path=None,
                  numbered_manifest=None, numbered_sha=None):
    raw, cutoff, extra_sources = review_status(
        paths["status"].read_bytes(), manifest_path, manifest_sha, cohort_path
    )
    if ordinal is not None and not 1 <= ordinal <= len(raw):
        raise ValueError("Ordinal outside the release")
    mask = pa.Array.from_buffers(pa.uint8(), len(raw), [None, pa.py_buffer(raw)])
    start = 1 if ordinal is None else ordinal
    if ordinal is not None:
        mask = mask.slice(ordinal - 1, 1)
    ordinals = pa.array(range(start, start + len(mask)), type=pa.int32())
    db.register("mask_in", pa.table({"ordinal": ordinals, "status": mask}))
    db.execute("CREATE TABLE ordinal_status AS SELECT * FROM mask_in ORDER BY ordinal")
    db.execute(
        """
        CREATE TABLE record_locators AS
        SELECT b.row_number::INTEGER AS ordinal, b.occurrence_id, b.bacdive_id,
               list(DISTINCT b.locator_role ORDER BY b.locator_role) AS locator_roles
        FROM read_parquet(?) b JOIN ordinal_status s ON s.ordinal=b.row_number
        WHERE (s.status & 3)=3 GROUP BY ALL ORDER BY ordinal,bacdive_id
    """,
        [str(paths["bridge"])],
    )
    copy_native(db, paths["positions"])
    db.execute(
        """
        CREATE TABLE native_positions AS SELECT * FROM all_positions p
        WHERE ? IS NULL OR EXISTS (FROM record_locators b WHERE b.bacdive_id=p.bacdive_id)
        ORDER BY bacdive_id,data_line
    """,
        [ordinal],
    )
    db.execute(
        """
        CREATE TABLE unresolved_source_reports AS
        SELECT s.* FROM read_csv(?,delim='\t',header=true,all_varchar=true) s
        SEMI JOIN native_positions p ON p.data_line=s.native_data_line::BIGINT
        ORDER BY s.native_data_line::BIGINT
    """,
        [str(paths["observations"])],
    )
    db.execute(
        """
        CREATE TABLE field_citations AS
        SELECT f.ordinal::INTEGER AS ordinal,f.occurrence_id,f.row_sha256,f.literal_doi,
               f.indexed_work,'preceding_field_or_compiler' AS evidence
        FROM read_csv_auto(?,delim='\t',header=true) f JOIN ordinal_status s USING(ordinal)
        WHERE CASE WHEN (f.ordinal_status & 3)=3 AND (s.status & 3)=3 THEN true
              ELSE error('Preceding field eligibility mismatch') END
    """,
        [str(paths["fields"])],
    )
    for family in ("halophily", "nutrition"):
        db.execute(
            """
            INSERT INTO field_citations
            SELECT f.ordinal, f.occurrence_id, f.row_sha256, f.doi, k.indexed_work, ?
            FROM read_csv_auto(?,delim='\t',header=true) f JOIN ordinal_status s USING(ordinal)
            LEFT JOIN (SELECT DISTINCT doi,indexed_work FROM all_positions) k USING(doi)
            WHERE f.reference_status='same_doi_on_all_references' AND
              CASE WHEN k.indexed_work IS NOT NULL AND (s.status & 3)=3 AND f.prior_signed=0
                   THEN true ELSE error('Additional field identity or eligibility mismatch') END
        """,
            [family, str(paths[family])],
        )
    if (numbered_manifest is None) != (numbered_sha is None):
        raise ValueError("Supply the numbered field manifest and its SHA-256 together")
    if numbered_manifest is not None:
        extra_sources.extend(add_numbered_fields(db, numbered_manifest, numbered_sha, ordinal))
    db.execute(Path(__file__).with_suffix(".sql").read_text())
    db.execute(
        "CREATE TABLE build_info AS SELECT ?::INTEGER AS review_cutoff, ?::INTEGER AS pilot_ordinal",
        [cutoff, ordinal],
    )
    db.execute("CREATE TABLE input_digests (source VARCHAR, relative_path VARCHAR, sha256 VARCHAR)")
    db.executemany(
        "INSERT INTO input_digests VALUES (?,?,?)",
        [(key, *pin) for key, pin in PINS.items()] + extra_sources,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--ordinal", type=int, help="Build a one-original pilot")
    parser.add_argument(
        "--review-manifest", type=Path, help="Later sealed review status on the same release"
    )
    parser.add_argument("--manifest-sha256", help="SHA-256 of that review manifest")
    parser.add_argument("--numbered-field-manifest", type=Path,
                        help="Trusted SHA-256 manifest beside a reviewed field-pairs.tsv")
    parser.add_argument("--numbered-field-manifest-sha256", help="SHA-256 of the field packet manifest")
    parser.add_argument(
        "--review-cohort",
        type=Path,
        help="Pinned cohort.sqlite, defaults to the manifest directory",
    )
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.out.parent) as scratch:
        paths = snapshot_inputs(args.evidence.resolve(), Path(scratch), PINS)
        with staged_output(args.out, directory=True) as out:
            with duckdb.connect(str(out / "citations.duckdb"), config={"threads": 2}) as db:
                create_lookup(
                    db,
                    paths,
                    args.ordinal,
                    args.review_manifest,
                    args.manifest_sha256,
                    args.review_cohort,
                    args.numbered_field_manifest,
                    args.numbered_field_manifest_sha256,
                )
                cur = db.execute("FROM coverage_summary")
                measures = dict(zip([v[0] for v in cur.description], cur.fetchone(), strict=True))
            (out / "summary.json").write_text(json.dumps(measures, indent=2) + "\n")


if __name__ == "__main__":
    main()
