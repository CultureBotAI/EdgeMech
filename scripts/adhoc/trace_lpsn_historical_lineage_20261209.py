"""Trace one November transform assessment to compatible September bytes (#224, 2026-12-09).

Reads the #76 merge, historical generation receipts, authenticated producer,
release member and #315 scope. Saves one private, immutable provenance receipt.
"""

import argparse
import hashlib
import json
import subprocess
import zlib
from pathlib import Path

from attest_historical_bundle_cutoff_20261209 import CUTOFF, SCOPE, check_time, doc
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from reconcile_historical_candidate_origins_20261209 import SAMPLES, TRANSFORM_GENERATOR_SHA
from verify_historical_quote_release_20261209 import MEMBER_SHA, SOURCE_SHA, pinned, require

MERGE = "2cd14ccaf6e922e30942252006d7e319b123b19d"
SAMPLE = "edge-sample-review-20261112"
TARGET = "urn:kg-microbe:occurrence:v1:19e2ddca6ca134b436e72828fc92a461a8aa2cebe79fa4ee1d0e1f62a20b564a"
PR_RECEIPT = "782bd863f0c5d33a932fe8c28d7af1975579c16e3cbcf391793bf5ba7aea1b11"
SCIENCE = "eeb17905979a2447fbef23f5f8b2c008fdb8dcc5a2b194b9edcc5671682fcb0f"
META = "54c38337b8d8b101be762dfbf2685b985d9833ae8593fbb4aec55792e155a125"
MATERIALIZATION = "9f51973af3eca8e7422024ede97c7ddfcea4e07f8ae1b120de2189a2957e0784"
TRANSFORM_PROFILE = "ca6d3dc99077e904e63dc94f8b5c25823d73cabf18808b00d87450688a4eec17"
NEXT_DAY = "ad7404ac81cdd99912ce519fda5bdd615a7f7e8122aaee691da0588f0a0b4c54"
RUN = "1d67f1061b9edb4cfca88c78e97402e36776e9ab46ec22240e90bf9d0e6bffc5"
AUDITED_INPUTS = "28c76640ac793f69b33c389241bb4f1ecd80dd98c05e2f5de0a85e1b7ba34d77"
PRIOR = "fca3e85205a765c635f064e5030b5b646532dc8ef3330d121ba29e1a3bfe65b1"
MEMBER = "merged-kg_edges.tsv"
PRODUCER_REL = "data/transformed/lpsn/edges.tsv"


def only(items):
    values = list(items)
    require(len(values) == 1, "Expected exactly one record")
    return values[0]


def git_file(repo, name, expected):
    raw = subprocess.check_output(["git", "-C", str(repo), "show", f"{MERGE}:artifacts/{SAMPLE}/{name}"])
    require(digest(raw) == expected, f"Dated source mismatch: {name}")
    return raw


def selected_jsonl(raw):
    return only(row for row in map(json.loads, raw.splitlines()) if row["occurrence_id"] == TARGET)


def historical(args):
    pr = doc(args.evidence / "historical-transform-lineage-224/github-pr76-merge.json", PR_RECEIPT)
    require(pr["repo"] == "CultureBotAI/EdgeMech" and pr["merged"] and pr["number"] == 76
            and pr["merge_commit_sha"] == MERGE, "Unexpected historical merge")
    check_time(pr["merged_at"])
    sample = selected_jsonl(git_file(args.repo, "canary.jsonl", SAMPLES[SAMPLE]))
    reviewed = selected_jsonl(git_file(args.repo, "scientific-ledger.jsonl", SCIENCE))
    meta = json.loads(git_file(args.repo, "sampling-metadata.json", META))
    curated = sample["curated_source_record"]
    require(reviewed["canary_ordinal"] == sample["canary_ordinal"] == 14 and curated["occurrence_id"] == TARGET
            and sample["disposition"] == "retained" and curated["curation_action"] == "kept_unchanged",
            "Canary or decision identity mismatch")
    core = ("subject", "predicate", "object", "primary_knowledge_source")
    cols = ("subject", "predicate", "object", "relation", "primary_knowledge_source", "knowledge_level", "agent_type")
    require(all(sample[c] == curated[c] for c in cols), "Original and curated source differ")
    local = sample["transform_row_number"]
    require((sample["origin_transform"], local, sample["row_number"]) ==
            (curated["origin_transform"], curated["transform_row_number"], curated["global_row_number"]),
            "Local numbering mismatch")
    identity = sample["origin_transform"] + ":" + str(local) + ":" + "\t".join(sample[k] for k in core)
    require("urn:kg-microbe:occurrence:v1:" + digest(identity.encode()) == TARGET, "Historical ID mismatch")
    pinned(args.generator, TRANSFORM_GENERATOR_SHA)
    materialized = doc(args.history / "phase1-materialization-receipt.json", MATERIALIZATION)
    profile = doc(args.history / "phase1-transform-summary.json", TRANSFORM_PROFILE)
    source = only(p for p in profile["transform_profiles"] if p["edge_file"] == sample["origin_transform"])
    observed = doc(args.history / "m5-metatraits-prego-and-mtimes.json", NEXT_DAY)["transformed_edges_mtimes"][PRODUCER_REL]
    prior = doc(args.evidence / "historical-transforms-full-v2.json", PRIOR)
    previous = only(p for p in prior["rows"] if p["transform_id"] == TARGET)
    require((previous["origin"], previous["transform_number"], previous["global_number"]) ==
            (sample["origin_transform"], local, sample["row_number"]), "Prior locator mismatch")
    return curated, source, {
        "historical_occurrence_id": TARGET, "historical_global_number": sample["row_number"],
        "historical_transform_number": local, "historical_origin": sample["origin_transform"],
        "historical_numbering": "Unordered window after the ontology anti-join",
        "canary_ordinal": sample["canary_ordinal"], "scientific_verdict_in_original_ledger": reviewed["verdict"],
        "historical_merge": MERGE, "historical_merge_time": pr["merged_at"], "proposed_cutoff": CUTOFF,
        "input_identity_limitation_as_recorded": meta["input_identity_limitation"],
        "materialization_rows": materialized["total_strict_non_ontology_rows"],
        "following_day_same_path_observation": observed,
        "previous_same_triple_release_rows": previous["same_triple_release_rows"],
    }


def matching_rows(path, member, triple):
    """Hash the same open stream that supplies row counts, locations and exact row bytes."""
    hasher = hashlib.sha256()
    rows = size = 0
    matched = []
    prefix = ("\t".join(triple) + "\t").encode()
    with path.open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        size += len(header)
        fields = header.rstrip(b"\r\n").decode().split("\t")
        require(fields[:3] == ["subject", "predicate", "object"] and len(set(fields)) == len(fields),
                "Unexpected edge columns")
        for rows, line in enumerate(stream, 1):
            size += len(line)
            hasher.update(line)
            if line.startswith(prefix):
                data = dict(zip(fields, line.rstrip(b"\r\n").decode().split("\t"), strict=True))
                matched.append((rows, digest(line), data))
    require(size == member["bytes"] and hasher.hexdigest() == member["sha256"], "TSV byte identity mismatch")
    if "rows" in member:
        require(rows == member["rows"], "TSV row count mismatch")
    return fields, rows, matched


def admission(args):
    run = doc(args.attempt / "run-receipt.json", RUN)
    envelope = doc(args.attempt / "source-admission.json", AUDITED_INPUTS)
    manifest = doc(args.kg / "data/merged/20260929/manifest.json", SOURCE_SHA)
    require(run["terminal_guards_passed"] and envelope["guards_unchanged"]
            and run["candidate"]["manifest"] == manifest and run["candidate"]["manifest_identity"]["sha256"] == SOURCE_SHA
            and run["source_admission_envelope"]["sha256"] == AUDITED_INPUTS,
            "Candidate merge does not bind these exact release and admission records")
    config = manifest["provenance"]["merge_config"]["sha256"]
    pinned(args.attempt.parent / "merge.yaml", config)
    require(envelope["candidate_configuration"]["sha256"] == config, "Merge configuration mismatch")
    suffix = "/" + PRODUCER_REL
    before = envelope["admission_before"]["identities"]
    key = only(k for k in before if k.endswith(suffix))
    after = envelope["admission_after"]["identities"]
    final_key = str(Path(key).with_name("source_finalization.json"))
    require(before[key] == after[key] and before[final_key] == after[final_key], "Source identity changed during merge")
    final = doc(args.kg / Path(PRODUCER_REL).with_name("source_finalization.json"), before[final_key]["sha256"])
    require(final["source"] == "lpsn" and final["members"]["edges.tsv"] == before[key], "Finalization mismatch")
    require(manifest["members"][MEMBER]["sha256"] == MEMBER_SHA, "Release member identity mismatch")
    return before[key], manifest["members"][MEMBER], before[final_key]["sha256"], config


def scope_bit(directory, ordinal):
    manifest = doc(directory / "selected-scope-manifest.json", SCOPE)
    require((manifest["release_manifest_sha256"], manifest["edge_member_sha256"]) == (SOURCE_SHA, MEMBER_SHA),
            "Eligibility is bound to a different graph")
    part = only(p for p in manifest["partitions"] if p["first"] <= ordinal <= p["last"])
    bits = zlib.decompress(pinned(directory / part["file"], part["sha256"]))
    require(digest(bits) == part["bitmap_sha256"], "Wrong eligibility bytes")
    offset = ordinal - part["first"]
    return bool(bits[offset // 8] & (1 << (offset % 8))), part["sha256"]


def compare(curated, producer, released):
    comparable = sorted(curated.keys() & released.keys())
    return {
        "retained_release_source_columns_compared": comparable,
        "retained_release_source_columns_differing": [c for c in comparable if curated[c] != released[c]],
        "producer_release_columns_differing": [c for c in producer if producer[c] != released[c]],
        "retained_producer_columns_differing": [c for c in producer if c not in curated or curated[c] != producer[c]],
        "release_columns_absent_in_retained_record": sorted(released.keys() - curated.keys()),
        "nonempty_release_columns_outside_producer": sorted(c for c in released.keys() - producer.keys() if released[c]),
    }


def audit(args):
    historical_source, source_profile, result = historical(args)
    producer, released, final_sha, config = admission(args)
    triple = [historical_source[c] for c in ("subject", "predicate", "object")]
    cols, producer_count, matches = matching_rows(args.kg / PRODUCER_REL, producer, triple)
    require(cols == source_profile["columns"], "Historical source schema differs")
    pn, ph, pr = only(matches)
    rcols, _, rm = matching_rows(args.kg / "data/merged/20260929" / MEMBER, released, triple)
    rn, rh, rr = only(rm)
    require(len(rm) == result["previous_same_triple_release_rows"], "Earlier triple count differs")
    comparison = compare(historical_source, pr, rr)
    oid = occurrence_id(manifest_sha256=SOURCE_SHA, member=MEMBER, member_sha256=MEMBER_SHA,
                        row_number=rn, row_sha256=rh)
    eligible, shard_sha = scope_bit(args.evidence / "selected-review-scope-v1", rn)
    return result | comparison | {
        "release_ordinal": rn, "release_occurrence_id": oid, "release_row_sha256": rh, "eligible": eligible,
        "producer_physical_ordinal": pn, "producer_row_sha256": ph, "producer_schema": cols,
        "producer_rows": producer_count, "historical_profile_reported_rows": source_profile["total_rows"],
        "historical_observed_size_differs_from_september":
            result["following_day_same_path_observation"]["size"] != producer["bytes"],
        "full_release_column_count": len(rcols), "september_producer_member": producer,
        "transform_to_release_derivation": "unverified", "new_historical_baseline_members": 0,
        "new_scientific_or_production_reviews": 0,
        "pins": {"sample": SAMPLES[SAMPLE], "historical_scientific_ledger": SCIENCE, "historical_sampling": META,
                 "github_merge_record": PR_RECEIPT, "transform_generator": TRANSFORM_GENERATOR_SHA,
                 "materialization_receipt": MATERIALIZATION, "transform_profile": TRANSFORM_PROFILE,
                 "following_day_size_report": NEXT_DAY, "previous_crosswalk": PRIOR, "merge_run": RUN,
                 "source_admission": AUDITED_INPUTS, "source_finalization": final_sha, "merge_configuration": config,
                 "release_manifest": SOURCE_SHA, "release_edges": MEMBER_SHA, "scope_manifest": SCOPE,
                 "eligibility_shard": shard_sha},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "kg", "attempt", "history", "generator", "evidence", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    save_once(args.out, encoded(audit(args)))


if __name__ == "__main__":
    main()
