"""Join two measured library inventories to frozen BacDive mentions and eligible release witnesses.

2026-12-09. Inputs are two outputs of find_cached_bacdive_publications_20261209.py
and the verified complete #402 mentions table. Print a private, record-level JSON index.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from find_cached_bacdive_publications_20261209 import PUBLICATION_KINDS, ROSTER_SHA256, SHA256

MENTIONS_SHA256 = "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa"
LPSN_DATABASE_ARTICLE = "10.1099/ijsem.0.004332"


def load_measurement(path, host, expected_sha256):
    """Keep only verified publication bytes registered to one DOI, retaining every version."""
    data = path.read_bytes()
    measured_sha256 = hashlib.sha256(data).hexdigest()
    if measured_sha256 != expected_sha256:
        raise ValueError(f"Unexpected {host} measurement digest")
    receipt = json.loads(data)
    selection = receipt["only_doi"]
    if (receipt["host"], receipt["roster_sha256"], receipt["selected_roster_keys"]) != (
        host,
        ROSTER_SHA256,
        84671 if selection is None else 1,
    ):
        raise ValueError("Unexpected host, source roster or selection")
    objects = {}
    seen_records = set()
    for item in receipt["objects"]:
        if item["state"] != "verified_local_bytes":
            continue
        if (
            not all(
                isinstance(item[k], str) and SHA256.fullmatch(item[k])
                for k in ("record_sha256", "object_sha256")
            )
            or type(item["size_bytes"]) is not int
            or item["size_bytes"] <= 0
            or item["record_sha256"] in seen_records
        ):
            raise ValueError("Invalid verified object descriptor")
        seen_records.add(item["record_sha256"])
        aliases = item["doi_alias_count"]
        matches = item["matching_dois"]
        if (
            type(aliases) is not int
            or not isinstance(matches, list)
            or not matches
            or any(not isinstance(k, str) or not k for k in matches)
            or sorted(set(matches)) != matches
            or len(matches) > aliases
        ):
            raise ValueError("Invalid measured DOI aliases")
        if aliases != 1:
            continue
        (doi,) = item["matching_dois"]
        if item["kind"] not in PUBLICATION_KINDS or (selection is not None and doi != selection):
            raise ValueError("Unexpected publication kind or DOI in measured result")
        objects.setdefault(doi, []).append(
            {k: item[k] for k in ("kind", "record_sha256", "object_sha256", "size_bytes")}
        )
    return selection, measured_sha256, objects


def build(m1_path, m5_path, mentions_path, m1_sha256, m5_sha256):
    """Index each original mention once even when both machines have the same publication."""
    selection, m1_hash, m1 = load_measurement(m1_path, "m1", m1_sha256)
    other_selection, m5_hash, m5 = load_measurement(m5_path, "m5", m5_sha256)
    if selection != other_selection:
        raise ValueError("Cannot combine different DOI selections")
    data = mentions_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != MENTIONS_SHA256:
        raise ValueError("Unexpected September release witness table")
    keys = sorted(m1.keys() | m5.keys())
    resources = {doi: {"m1": m1.get(doi, []), "m5": m5.get(doi, [])} for doi in keys}
    columns = ["normalized_doi", "record_index", "occurrence_id"]
    summary = pq.read_table(
        pa.BufferReader(data),
        columns=columns,
        filters=[("normalized_doi", "in", pa.array(keys, type=pa.string()))],
    )
    if set(summary["normalized_doi"].unique().to_pylist()) != set(keys):
        raise ValueError("A measured DOI is absent from the source mentions")
    for doi in keys:
        matches = summary.filter(pc.equal(summary["normalized_doi"], doi))
        resources[doi]["typed_mentions"] = len(matches)
        resources[doi]["distinct_raw_records"] = pc.count_distinct(matches["record_index"]).as_py()
    # The database-article rows are already accessible in the pinned table. Retain
    # their counts here and include exact locators for material from the other DOIs.
    lookup = pa.array([key for key in keys if key != LPSN_DATABASE_ARTICLE], type=pa.string())
    details = pq.read_table(
        pa.BufferReader(data), filters=[("normalized_doi", "in", lookup)]
    ).to_pylist()
    body_keys = {
        doi
        for doi, hosts in resources.items()
        if any(item["kind"] in {"pdf", "fulltext"} for host in ("m1", "m5") for item in hosts[host])
    }
    return {
        "source_roster_sha256": ROSTER_SHA256,
        "source_mentions_sha256": MENTIONS_SHA256,
        "m1_measurement_sha256": m1_hash,
        "m5_measurement_sha256": m5_hash,
        "only_doi": selection,
        "distinct_dois": len(keys),
        "dois_on_both_hosts": len(m1.keys() & m5.keys()),
        "dois_with_pdf_or_fulltext_bytes": len(body_keys),
        "raw_mentions": len(summary),
        "distinct_raw_records": pc.count_distinct(summary["record_index"]).as_py(),
        "distinct_record_level_witnesses": pc.count_distinct(summary["occurrence_id"]).as_py(),
        "database_article_doi": LPSN_DATABASE_ARTICLE,
        "other_doi_mentions": len(details),
        "other_doi_distinct_raw_records": len({row["record_index"] for row in details}),
        "other_doi_distinct_record_level_witnesses": len({row["occurrence_id"] for row in details}),
        "resources": resources,
        "other_doi_locators": details,
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


def main():
    """Print a single-DOI or full comparison determined by the matching supplied receipts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m1", required=True, type=Path)
    parser.add_argument("--m5", required=True, type=Path)
    parser.add_argument(
        "--m1-sha256", required=True, help="independently retained M1 measurement digest"
    )
    parser.add_argument(
        "--m5-sha256", required=True, help="independently retained M5 measurement digest"
    )
    parser.add_argument("--mentions", required=True, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(build(args.m1, args.m5, args.mentions, args.m1_sha256, args.m5_sha256), indent=2)
    )


if __name__ == "__main__":
    main()
