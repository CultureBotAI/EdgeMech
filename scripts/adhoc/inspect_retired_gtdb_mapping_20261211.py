"""Recover a single September GTDB mapping with a retired source TaxID, 2026-12-11.

Given the two physical ordinals and #787's pinned releases, write a private
source witness with the producer, release, native accession, and normalized TaxID.
"""
import argparse
import gzip
import hashlib
import json
from itertools import islice
from pathlib import Path

from bacdive_private_report_20261210 import publish
from prepare_bacdive_citation_20261208 import encoded
from replay_gtdb_ncbi_mapping_sources_20261210 import (
    MEMBER,
    NCBI,
    RUN,
    SEPT,
    SEPT_EDGE,
    checked,
    eligibility,
    expected,
    native_evidence,
    require,
    scan_table,
)

BASELINE = "c3add64d12ef95e1630ebdc1dc8e793ffe82e9cd34f149a332349d2a04ecd566"
META = ("accession", "ncbi_organism_name", "ncbi_species_taxid", "ncbi_taxid", "gtdb_taxonomy")


def get_row(path, ordinal, opener=open):
    require(ordinal >= 1, "Expected a positive data ordinal")
    with opener(path, "rb") as handle:
        header = handle.readline().decode().rstrip("\r\n").split("\t")
        require(all(header) and len(header) == len(set(header)), "Invalid or repeated column name")
        raw = next(islice(handle, ordinal - 1, ordinal), None)
    require(raw is not None, "Data ordinal outside table")
    return dict(zip(header, raw.decode().rstrip("\r\n").split("\t"), strict=True)), raw


def inspect(args):
    base = json.loads(checked(args.baseline, BASELINE))
    inputs = base["protected_input_hashes"]
    member = json.loads(checked(args.release / "manifest.json", SEPT))["members"][MEMBER]
    run = json.loads(checked(args.generating_run, RUN))
    mask, first, last, scope = eligibility(args.scope, None)
    require(member["sha256"] == SEPT_EDGE == scope["edge_member_sha256"]
            and scope["release_manifest_sha256"] == SEPT
            and (first, last) == (1, member["rows"]), "Wrong scope or release")
    sample, producer_raw = get_row(args.producer, args.producer_ordinal)
    old = sample["original_object"].encode()
    require(old.startswith(NCBI) and old.removeprefix(NCBI).isdigit()
            and old.decode() != sample["object"], "Row lacks a distinct original TaxID")
    sample["transform_row_number"] = args.producer_ordinal
    supports, _, witnesses = native_evidence(args.raw, inputs, sample, False)
    outgoing, incoming, rules = expected(supports)
    producer, _ = scan_table(args.producer, run["producer_edge_member"], rules, sample, False)
    release, _ = scan_table(args.release / MEMBER, member, rules, sample, False, mask, old.decode())
    require(release["ordinal"] == args.release_ordinal
            and producer["row_sha256"] == hashlib.sha256(producer_raw).hexdigest(),
            "Different physical row")
    old_id = old.removeprefix(NCBI)
    subject, target = sample["subject"].encode(), sample["object"].encode().removeprefix(NCBI)
    evidence = witnesses[old_id]
    meta, raw = get_row(args.raw / evidence["metadata_file"], evidence["metadata_line"] - 1, gzip.open)
    require(hashlib.sha256(raw).hexdigest() == evidence["metadata_row_sha256"]
            and meta["accession"] == evidence["accession"] and meta["ncbi_taxid"] == old_id.decode(),
            "Different native metadata witness")
    return {
        "release": release, "producer": producer,
        "producer_fields": {k: v for k, v in sample.items() if k != "transform_row_number"},
        "source": evidence, "metadata_fields": {k: meta[k] for k in META},
        "normalized_ncbi_taxid": target.decode(), "pre_normalization_ncbi_taxid": old_id.decode(),
        "source_accessions_for_original": supports[subject, target, old_id],
        "through_same_normalized_pair": sum(n for (s, t, _), n in supports.items()
                                            if (s, t) == (subject, target)),
        "gtdb_subjects_for_normalized_taxid": incoming[target],
        "normalized_taxids_for_gtdb_subject": outgoing[subject],
        "native_input_sha256": inputs, "release_manifest_sha256": SEPT,
        "release_member_sha256": SEPT_EDGE, "historical_producer_sha256": run["producer_edge_member"]["sha256"],
        "source_replay_sha256": BASELINE, "assessment_count_added": 0,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "generating-run", "raw", "producer", "release", "scope", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    for name in ("producer-ordinal", "release-ordinal"):
        cli.add_argument("--" + name, type=int, required=True)
    args = cli.parse_args()
    data = encoded(inspect(args))
    publish(args.out, data)
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
