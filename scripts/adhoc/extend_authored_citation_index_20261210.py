"""Attach frozen BacDive citations to 19 additional authored originals, December 10, 2026.

Uses the deployed 167-case index, a portable identity list, three verified field
inventories and the existing release lookup. Writes private relative-path reports
and a cumulative index. Original assessments and publication texts are never read.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_occurrence_doi_identities_20261210 import attach_identities, load_identities
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from reconcile_authored_morphology_fields_20261210 import (
    DIRECT_INDEX,
    GRAM,
    INPUTS,
    normalized_fields,
    ownership,
    physical,
    require,
)
from replay_authored_bacdive_citations_20261210 import (
    ENROLLMENT_SHA,
    encoded,
    prepare_output_directory,
)

OBSERVED = "native-local-unreconciled-finals-20261210/authorship-nineteen-verified-443.json"
GRAM_SOURCE = "signed-gram-field-coverage-20261210/full-620.json.gz"
UTILIZATION = "wei-gu-publication-utilization-20261210/full-fixed.json"
ARGININE = "long-gu-pickle-11-20261210/arginine-field-and-producer/full-post661.json"
SOURCES = {
    DIRECT_INDEX: INPUTS[DIRECT_INDEX],
    OBSERVED: "6150a833a4f8bab66f0f4e5ed202740bebb87eb08a373e4645cb8d050aa146a3",
    GRAM_SOURCE: INPUTS[GRAM_SOURCE],
    UTILIZATION: "0fa45ddf1eb19627563ee92655fe60b709c571f2e87607343280b1738a1bceeb",
    ARGININE: "1427add6388d5646d58ca2d9713ed355dfe80f8589b1dcb000897f7276620e7d",
}
ENROLLMENT = "a4b2363c825fe160df39462c0db9cc1c94b533e5308fc80a558b73fe18cbd76f"
PILOT = "f3601598bb14fe2fc8bc45f1066637966c7fb1af08b83debe8a4d34410b3a25d"
IDENTITY = ("ordinal", "occurrence_id", "row_sha256")


def enroll(root, portable):
    if portable:
        data = checked(portable, ENROLLMENT)
    else:
        receipt = json.loads(checked(root / OBSERVED, SOURCES[OBSERVED]))
        require(
            receipt["observed_authored_across_hosts"] == 186
            and all(
                r["eligible"] is True and r["already_observed"] is False for r in receipt["rows"]
            ),
            "Unexpected enrollment",
        )
        data = "".join(
            f"{r['ordinal']}\t{r['occurrence_id']}\t{r['row_sha256']}\n" for r in receipt["rows"]
        ).encode()
        require(digest(data) == ENROLLMENT, "Nineteen identities differ")
    rows = []
    for line in data.decode().splitlines():
        n, oid, row_sha = line.split("\t")
        rows.append(dict(zip(IDENTITY, (int(n), oid, row_sha), strict=True)))
    return data, rows


def match_utilization(record, source_fields):
    """Bind original item, its reference ID/path and exact typed mention in the catalogue."""
    output = []
    for field in source_fields:
        owner = field["observation_pointer"]
        raw_ids = field["raw_ref"]
        candidates = field["candidate_reference_items"]
        require(
            field["ambiguous_or_missing_reference"] is False
            and len(raw_ids) == len(candidates)
            and len(raw_ids) > 0,
            "Unresolved utilization ownership",
        )
        refs = []
        for raw_id, items in zip(raw_ids, candidates, strict=True):
            require(
                len(items) == 1 and items[0] in field["matched_doi_items"],
                "Different reference item",
            )
            links = [
                x
                for x in record["record_internal_field_reference_links"]
                if x["owner_pointer"] == owner and str(x["reference_id"]) == str(raw_id)
            ]
            require(len(links) == 1, "Wrong raw owner or reference ID")
            mentions = [
                m
                for m in record["doi_occurrences"]
                if m["role"] == "reference_doi"
                and m["reference_pointer"] == items[0]
                and str(m["reference_id"]) == str(raw_id)
            ]
            require(bool(mentions), "Reference lacks a typed literal")
            refs.extend(
                dict(
                    field_pointer=owner, reference_locator=links[0]["ref_pointer"], source_mention=m
                )
                for m in mentions
            )
        output.append(
            dict(
                field_pointer=owner,
                raw_activity=field["raw_activity"],
                source_property=field["source_property"],
                raw_references=raw_ids,
                paths=refs,
            )
        )
    return output


def field_sources(root, ordinals):
    gram = json.loads(gzip.decompress(checked(root / GRAM_SOURCE, SOURCES[GRAM_SOURCE])))
    sources = {}
    for path, rows in (
        (GRAM_SOURCE, gram["occurrences"]),
        (UTILIZATION, json.loads(checked(root / UTILIZATION, SOURCES[UTILIZATION]))["rows"]),
        (ARGININE, json.loads(checked(root / ARGININE, SOURCES[ARGININE]))["rows"]),
    ):
        for row in rows:
            n = row["ordinal"]
            if n in ordinals:
                require(n not in sources, "Multiple independently selected field inventories")
                sources[n] = (path, row)
    require(sources.keys() == ordinals, "Field inventory coverage differs")
    return sources, gram["records_by_bacdive_id"]


def field_result(physical_edge, report, source, gram_records):
    path, row = source
    require(
        row["row_sha256"] == report["row_sha256"]
        and row["ordinal"] == report["ordinal"]
        and row.get("occurrence_id", report["occurrence_id"]) == report["occurrence_id"]
        and physical_edge["primary_knowledge_source"] == "infores:bacdive",
        "Field source and release row differ",
    )
    (strain,) = report["strains"]
    (record,) = strain["records"]
    require(
        strain["resolution"] == "unique_raw_record"
        and physical_edge["subject"] == f"kgmicrobe.strain:bacdive_{strain['bacdive_id']}",
        "Different release subject",
    )
    if path == GRAM_SOURCE:
        require(
            row["bacdive_id"] == strain["bacdive_id"]
            and physical_edge["predicate"] == "biolink:has_phenotype"
            and physical_edge["object"] == GRAM[row["sign"]],
            "Signed Gram endpoint differs",
        )
        (source_record,) = gram_records[str(row["bacdive_id"])]
        fields = source_record["observations"][row["sign"]]
        require(
            [f["field_pointer"] for f in fields] == row["fields"], "Signed field selection differs"
        )
        observations = normalized_fields("signed_gram", fields)
        paths = ownership(observations, record["doi_occurrences"])
        require(
            sorted({r["source_mention"]["normalized_doi"] for r in paths})
            == sorted(row["direct_doi_keys"]),
            "Signed Gram DOI keys differ",
        )
    else:
        edge = row if path == UTILIZATION else row["edge"]
        require(
            all(edge[k] == physical_edge[k] for k in ("subject", "predicate", "object")),
            "Utilization endpoint or predicate differs",
        )
        if path == UTILIZATION:
            fields = row["raw_items"]
        else:
            (source_record,) = row["raw_records"]
            require(
                record["record_pointer"] == f"/{source_record['record_index']}",
                "Different raw record",
            )
            fields = source_record["fields"]
        observations = match_utilization(record, fields)
        paths = [p for item in observations for p in item["paths"]]
    return dict(
        source=path,
        release=physical_edge,
        observations=observations,
        paths=paths,
        field_doi_keys=sorted({p["source_mention"]["normalized_doi"] for p in paths}),
    )


def role_keys(report):
    keys = defaultdict(set)
    for strain in report["strains"]:
        for record in strain["records"]:
            for m in record["doi_occurrences"]:
                if m["role"] in ("record_doi", "reference_doi", "bibliography_doi"):
                    keys[m["role"]].add(m["normalized_doi"])
                for name, value in m.get("identity", {}).items():
                    if name in ("acquisition_doi", "dataset_doi"):
                        keys[name].add(value)
    return keys


def add_keys(total, report):
    for role, keys in role_keys(report).items():
        total[role].update(keys)


def compare_keys(prior, added):
    return {
        k: dict(
            previous=len(prior[k]),
            addition=len(added[k]),
            shared=len(prior[k] & added[k]),
            new=len(added[k] - prior[k]),
            combined=len(prior[k] | added[k]),
        )
        for k in sorted(set(prior) | set(added))
    }


def run(args):
    root, out = args.evidence, args.out
    enroll_bytes, new = enroll(root, args.enrollment)
    ancestor = checked(root / DIRECT_INDEX, SOURCES[DIRECT_INDEX])
    old = json.loads(ancestor)["rows"]
    all_rows = old + new
    require(
        len(old) == 167
        and len(new) == 19
        and len({x["ordinal"] for x in all_rows})
        == len({x["occurrence_id"] for x in all_rows})
        == 186,
        "Enrollment overlap or duplicate",
    )
    if args.pilot:
        pilot = json.loads(checked(args.pilot, PILOT))
        select = new
    else:
        select = [x for x in new if x["ordinal"] == args.ordinal]
        require(len(select) == 1, "Canary is outside enrollment")
    sources, grams = field_sources(root, {x["ordinal"] for x in select})
    identifiers = load_identities(
        root / "bacdive-99-reuse-check-20261210/integrated-full.json.gz",
        root / "bacdive-nlm-deleted-pmids-20261210/full-700.json",
    )
    prepare_output_directory(out)
    publish(out / "enrollment-19.tsv", enroll_bytes, allow_identical=True)
    additions = []
    added_keys = defaultdict(set)
    with open_lookup(
        args.census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        for entry in select:
            edge, report = physical(reader, entry)
            attach_identities(report, *identifiers)
            field = field_result(edge, report, sources[entry["ordinal"]], grams)
            add_keys(added_keys, report)
            report["matched_observation_fields"] = field
            payload = encoded(report)
            filename = f"case-{entry['ordinal']}.json"
            publish(out / filename, payload, allow_identical=True)
            additions.append(
                dict(
                    **entry,
                    file=filename,
                    report_sha256=digest(payload),
                    record_resolution=report["record_resolution"],
                    field_source=field["source"],
                    field_doi_keys=field["field_doi_keys"],
                )
            )
    common = dict(
        format="edgemech-authored-bacdive-citation-extension/v1",
        sources=SOURCES,
        enrollment_file="enrollment-19.tsv",
        enrollment_sha256=ENROLLMENT,
        scientific_review_credit=0,
    )
    if args.ordinal is not None:
        result = dict(**common, added=additions)
        name = "pilot.json"
    else:
        require(
            pilot
            == dict(
                **common,
                added=[x for x in additions if x["ordinal"] == pilot["added"][0]["ordinal"]],
            ),
            "Genuine pilot differs from full lookup",
        )
        prior_keys = defaultdict(set)
        for row in old:
            require(row["file"] == f"case-{row['ordinal']}.json", "Invalid predecessor report path")
            data = checked((root / DIRECT_INDEX).parent / row["file"], row["report_sha256"])
            report = json.loads(data)
            require(
                all(row[k] == report[k] for k in IDENTITY), "Predecessor report identity differs"
            )
            publish(out / row["file"], data, allow_identical=True)
            add_keys(prior_keys, report)
        publish(out / "predecessor-167.json", ancestor, allow_identical=True)
        old_enrollment = checked(
            (root / DIRECT_INDEX).parent / "enrollment-167.json", ENROLLMENT_SHA
        )
        publish(out / "enrollment-167.json", old_enrollment, allow_identical=True)
        publish(out / "pilot.json", encoded(pilot), allow_identical=True)
        field_keys = {k for row in additions for k in row["field_doi_keys"]}
        result = dict(
            **common,
            predecessor_file="predecessor-167.json",
            predecessor_enrollment_file="enrollment-167.json",
            predecessor_enrollment_sha256=ENROLLMENT_SHA,
            canary_sha256=PILOT,
            previous=167,
            selected=19,
            total=186,
            rows=old + additions,
            addition_field_keys=sorted(field_keys),
            addition_field_keys_already_in_previous_acquisition=sorted(
                field_keys & prior_keys["acquisition_doi"]
            ),
            addition_field_source_counts=dict(Counter(r["field_source"] for r in additions)),
            key_counts=compare_keys(prior_keys, added_keys),
        )
        name = "index-186.json"
    data = encoded(result)
    publish(out / name, data, allow_identical=True)
    if args.pilot:
        pins = {r["file"]: r["report_sha256"] for r in result["rows"]}
        pins.update(
            {
                "pilot.json": PILOT,
                "enrollment-19.tsv": ENROLLMENT,
                "enrollment-167.json": ENROLLMENT_SHA,
                "predecessor-167.json": SOURCES[DIRECT_INDEX],
                name: digest(data),
            }
        )
        manifest = "".join(f"{sha}  {file}\n" for file, sha in sorted(pins.items())).encode()
        publish(out / "SHA256SUMS", manifest, allow_identical=True)
    return digest(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("evidence", "census", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--enrollment", type=Path, help="Optional portable ordinal/occurrence/row TSV"
    )
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--ordinal", type=int)
    phase.add_argument("--pilot", type=Path)
    print(run(parser.parse_args()))
