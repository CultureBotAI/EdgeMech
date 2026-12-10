"""Join existing eligible BacDive witnesses, field links and DOI identity reports, 2026-12-10.

Read frozen M1 evidence, return a private direct-witness lookup or a role/identity cross-tab.
An eligible record-level subject witness does not identify the field that produced a graph claim.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from bacdive_occurrence_doi_identities_20261210 import (
    DOI_CENSUS,
    PMID_DISPOSITIONS,
    citation_identity,
    load_identities,
)
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup

MANIFEST = "all-bacdive-doi-locators/full/manifest.json"
RAW_AUDIT = "all-bacdive-doi-locators/full-raw-release-readback.json"
ELIGIBLE = "eligible-bacdive-full.json"
FIELDS = "roster-field-attribution-20261210/full.json"
COMPARISON = "roster-field-attribution-20261210/verified-full-736.json"
IDENTITIES = "bacdive-99-reuse-check-20261210/integrated-full.json.gz"
DISPOSITIONS = "bacdive-nlm-deleted-pmids-20261210/full-700.json"
EXCEPTIONS = "bacdive-med-exceptions-20261210/full-audited.json"
SOURCES = {
    MANIFEST: "89b8c8ecf7001752a3b79f6e5ce720922f6dc2d80895bfae226a29b3120251a6",
    RAW_AUDIT: "1bf2800aa286b647b0ea364477506a8389d52b4737afb174ca4b0fb7afa9b70d",
    ELIGIBLE: "dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24",
    FIELDS: "800c089357544b24c0b72c6dc7838cff0e640653c59f4976aeb4d502e862eb5c",
    COMPARISON: "5c4f01bed57b4ac97c2c34ec39dfea6cd476d31d99c5472cfa2e1d4856429857",
    IDENTITIES: DOI_CENSUS,
    DISPOSITIONS: PMID_DISPOSITIONS,
    EXCEPTIONS: "22dda315e30d31ab2aa4b3a3316d158b46614f22939b5e4e5fecdd03b0c75903",
}
PILOT_SHA256 = "7e54ff9363bdb88d8a900c8cad4b5e3fadcb800acf1e160bfb920620fb9b8bda"


def count_crossings(vectors, ids, extra_types):
    if vectors.keys() != ids.keys():
        raise ValueError("The attribution and identity rosters differ")
    result = Counter()
    for key, counts in vectors.items():
        entry = ids[key]
        bibliographic = counts.get("bibliography", 0)
        expected = {
            "reference_doi": sum(counts.values()) - bibliographic,
            "bibliography_doi": bibliographic,
        }
        if entry["typed_mentions"] != expected:
            raise ValueError("Typed roles or multiplicities differ for a literal key")
        role_combo = "+".join(sorted(counts))
        basis = entry["identification"]
        source_type = entry.get("registry_type") or extra_types.get(key)
        result[(role_combo, basis, source_type)] += 1
    return [
        {"raw_roles": k[0], "identity_basis": k[1], "registry_type": k[2], "distinct_keys": count}
        for k, count in sorted(result.items(), key=lambda pair: tuple(s or "" for s in pair[0]))
    ]


def field_links(db, m):
    if m["role"] == "bibliography_doi":
        return {"field_status": "bibliography", "field_links": []}
    query = (m["record_index"], m["reference_id"])
    siblings = [
        p
        for (p,) in db.execute(
            "SELECT pointer FROM reference_entries WHERE record_index=? AND reference_id IS ? ORDER BY pointer",
            query,
        )
    ]
    if m["reference_pointer"] not in siblings:
        raise ValueError("The exact reference-item pointer is missing")
    links = [
        dict(owner_pointer=p, field_ref_pointer=r)
        for p, r in db.execute(
            "SELECT owner_pointer,ref_pointer FROM field_reference_links WHERE record_index=? AND reference_id=? "
            "ORDER BY owner_pointer,ref_pointer",
            query,
        )
    ]
    status = (
        "unlinked_reference"
        if not links
        else "unique_field_link"
        if len(siblings) == 1
        else "ambiguous_field_link"
    )
    return {"field_status": status, "reference_item_candidates": siblings, "field_links": links}


def lookup(mentions, key, ordinal, reader, ids, exceptions):
    selected = mentions.filter(pc.equal(mentions["normalized_doi"], key))
    if ordinal is not None:
        selected = selected.filter(pc.equal(selected["release_ordinal"], ordinal))
    if not selected.num_rows:
        raise ValueError("No canonical direct-strain witness for this key and selection")
    rows = selected.to_pylist()
    if ordinal is not None:
        first = rows[0]
        original = reader.lookup(ordinal, first["occurrence_id"])
        if (
            original["scope_disposition"] != "eligible"
            or original["row_sha256"] != first["row_sha256"]
            or not any(
                r["release_field"] == "subject" and r["bacdive_id"] == first["bacdive_id"]
                for r in original["release_locators"]
            )
        ):
            raise ValueError("Canonical witness does not match the eligible physical original")
    for m in rows:
        if m["locator_role"] != "subject" or m[
            "locator_token"
        ] != "kgmicrobe.strain:bacdive_" + str(m["bacdive_id"]):
            raise ValueError("Canonical witness lacks the exact BacDive subject")
        m.update(field_links(reader.db, m))
        m["identity"] = citation_identity(m["bacdive_id"], m, ids, exceptions)
    return rows


def run(args):
    b = args.root
    manifest, audit, eligible, fields, comparison = [
        json.loads(checked(b / path, SOURCES[path]))
        for path in (MANIFEST, RAW_AUDIT, ELIGIBLE, FIELDS, COMPARISON)
    ]
    if (
        audit["manifest_sha256"] != SOURCES[MANIFEST]
        or audit["verification"] != "passed"
        or eligible["graph_occurrences"]["excluded"]["any_explicit_locator"]
        or manifest["witnesses"]["role_counts"] != {"subject": audit["original_strains"]}
        or comparison["exactly_matching_doi_vectors"] != audit["typed_doi_keys"]
    ):
        raise ValueError("Independent direct witness, field or scope receipt mismatch")
    vectors = fields["doi_mention_counts"]
    ids, exceptions = load_identities(b / IDENTITIES, b / DISPOSITIONS)
    registry = json.loads(checked(b / EXCEPTIONS, SOURCES[EXCEPTIONS]))
    extra_types = {
        r["registry_by_raw_doi"]["result"]["doi"]: r["registry_by_raw_doi"]["result"]["type"]
        for r in registry["rows"]
    }
    if extra_types.keys() != exceptions.keys():
        raise ValueError("Registry exception keys differ from the pinned PMID dispositions")
    table_path = b / "all-bacdive-doi-locators/full/mentions.parquet"
    mentions = pq.read_table(pa.BufferReader(checked(table_path, manifest["mentions"]["sha256"])))
    with open_lookup(
        args.census,
        b / "selected-review-scope-v1",
        b / "doi-full.sqlite",
        b / "doi-full-readback-v2.json",
    ) as reader:
        pilot = (
            json.loads(checked(args.full_after_pilot, PILOT_SHA256))
            if args.full_after_pilot
            else None
        )
        key = pilot["doi"] if pilot else args.doi
        ordinal = pilot["canonical_witness_ordinal_filter"] if pilot else args.witness_ordinal
        rows = lookup(mentions, key, ordinal, reader, ids, exceptions)
        result = {
            "doi": key,
            "canonical_witness_ordinal_filter": ordinal,
            "mentions": rows,
            "provenance": SOURCES,
            "scientific_reviews_added": 0,
        }
        if pilot:
            if pilot != result:
                raise ValueError("The single direct original did not reproduce")
            observed = Counter(
                zip(
                    mentions["normalized_doi"].to_pylist(),
                    mentions["role"].to_pylist(),
                    strict=True,
                )
            )
            expected = {
                (key, role): n
                for key, entry in ids.items()
                for role, n in entry["typed_mentions"].items()
                if n
            }
            if observed != expected:
                raise ValueError("Release-linked DOI mention roles differ from the typed roster")
            role_overlap = reader.db.execute("""
                WITH masks AS (
                    SELECT normalized_doi, MAX(role IN ('reference_doi','bibliography_doi')) AS typed,
                           MAX(role='record_doi') AS version, MAX(role='text_candidate') AS untyped
                    FROM doi_occurrences GROUP BY normalized_doi
                ) SELECT typed,version,untyped,COUNT(*) FROM masks GROUP BY typed,version,untyped
                ORDER BY typed,version,untyped
            """).fetchall()
            result = dict(
                provenance=SOURCES,
                verified_pilot_sha256=PILOT_SHA256,
                mentions_parquet_sha256=manifest["mentions"]["sha256"],
                witnesses_parquet_sha256=manifest["witnesses"]["sha256"],
                direct_subject_witnesses=audit["original_strains"],
                eligible_occurrences=eligible["graph_occurrences"]["eligible"],
                prior_field_summary=fields["summary"],
                identity_cross_tab=count_crossings(vectors, ids, extra_types),
                raw_role_overlap=[
                    dict(typed=bool(t), record_version=bool(v), untyped=bool(u), keys=n)
                    for t, v, u, n in role_overlap
                ],
                scientific_reviews_added=0,
            )
    data = (
        json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    publish(args.out, data, allow_identical=True)
    print(digest(data), len(data))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--doi", help="Normalized literal key in the typed roster")
    mode.add_argument("--full-after-pilot", type=Path)
    cli.add_argument("--witness-ordinal", type=int, help="Filter to this canonical subject witness")
    opts = cli.parse_args()
    if opts.full_after_pilot and opts.witness_ordinal is not None:
        cli.error("Only the DOI lookup accepts a canonical witness ordinal")
    run(opts)
