"""Trace a dataset mention in a case report to the owning BacDive scalar and numbered item.

EdgeMech, 2026-12-12. Read the frozen Task179 census, saved case reports, direct
citation ledgers and verified native StrainInfo rows. Write a private control
and a case–dataset crosswalk. No queries to providers or live schedulers.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require
from verify_straininfo_record_citations_20261212 import KEY

NATIVE = "straininfo-deposit-identifiers-777-20261212/full.json.gz"
INDEX = "task179-citation-attachment-287-20261212/index-778.tsv"
CENSUS = "task179-census-287-20261212/handoff/exact-778.tsv"
AUTHORED = "task179-citation-attachment-287-20261212/case-to-work.tsv"
HISTORICAL = "historical-direct-citation-intake-772-20261212/historical-pairs.tsv"
BRIDGE = "bridge-full/locators.parquet"
PINS = {
    BRIDGE: "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b",
    NATIVE: "d0fedf29fb5f4e707314e7151e51b027369d504e9361ebce66b6f7eba109e3a9",
    INDEX: "f0f47e611c85384dcdc87d4bcbb06e13cd8647e4e2c46f39588bfcb442cae194",
    CENSUS: "2765fcea723e15fce4cb20bbc0a3da06180c7d85490e82a7889dbaee1afeaf76",
    AUTHORED: "4bcce9ddb3c83fc43220e12566f5a0b2c76c99870a6222f65515246dd67510e3",
    HISTORICAL: "20f6fee4124e132e7efbfd2450d121bb768823c699434a4acff43dcfa4ecc9e1",
}
CONTROL = 7094954
CONTROL_SHA = "0683862174e80744f3365e74ac6c14ccbc2ba7a105b57a5059cb297d1f08ec6b"
ROLE_COLUMNS = {
    "authored": "authored_any_saved_link",
    "authored_and_historical": "authored_any_saved_link",
    "historical_only": "historical_only_any_saved_link",
    "reported_only": "reported_only_any_saved_link",
}


def table(root, name, header=False):
    stream = io.StringIO(checked_file(root / name, PINS[name]).decode())
    return (csv.DictReader if header else csv.reader)(stream, delimiter="\t")


def sources(root):
    cases = sorted(table(root, INDEX, header=True), key=lambda case: int(case["ordinal"]))
    columns = ("ordinal", "occurrence_id", "row_sha256", "census_role")
    require(
        [list(case[c] for c in columns) for case in cases] == list(table(root, CENSUS)),
        "Case-report identities or census roles differ",
    )
    direct = defaultdict(set)
    for ordinal, literal, _ in table(root, AUTHORED):
        direct[int(ordinal)].add(literal)
    for ordinal, literal in table(root, HISTORICAL):
        direct[int(ordinal)].add(literal)
    native = {}
    for record in json.loads(gzip.decompress(checked_file(root / NATIVE, PINS[NATIVE])))["rows"]:
        for citation in record["citations"]:
            doi = citation["doi"]
            require(doi not in native, "Repeated dataset DOI")
            native[doi] = (record["bacdive_id"], record["index"], citation)
    return cases, direct, native


def release_locators(snapshot, cases):
    rows = pq.read_table(
        pa.BufferReader(snapshot),
        columns=["row_number", "occurrence_id", "bacdive_id", "locator_role"],
        filters=[("row_number", "in", [int(c["ordinal"]) for c in cases])],
    )
    locators = defaultdict(set)
    for row in rows.to_pylist():
        key = row["row_number"], row["occurrence_id"], row["bacdive_id"]
        locators[key].add(row["locator_role"])
    return {key: sorted(roles) for key, roles in locators.items()}


def report_items(report, projection):
    if projection:
        for item in report["raw_mentions"]:
            yield item, None, None
    else:
        for strain in report["strains"]:
            for record in strain["records"]:
                for item in record["doi_occurrences"]:
                    yield item, strain["bacdive_id"], record


def trace_item(item, bacdive, record, native):
    source_id, source_index, citation = native[item["normalized_doi"]]
    (owner,) = citation["owners"]
    require(
        item["role"] == "reference_doi"
        and item["reference_pointer"] == citation["item"]
        and item["pointer"] == citation["item"] + "/doi~1url"
        and item["character_span"] == citation["span"]
        and item["raw_doi"] == citation["literal"]
        and item["reference_id"] == citation["ref_id"]
        and owner["equal_numeric_id"]
        and owner["unique_numbered_item"],
        "Case report differs from the verified dataset item",
    )
    case_ref = None
    native_ref = owner["owner"] + "/@ref"
    if record is not None:
        require(
            bacdive == source_id and record["record_pointer"] == f"/{source_index}",
            "Case report points to a different native record",
        )
        (case_ref,) = [
            link["ref_pointer"]
            for link in record["record_internal_field_reference_links"]
            if link["owner_pointer"] == owner["owner"]
            and link["reference_id"] == citation["ref_id"]
        ]
        require(case_ref == native_ref, "Case reference pointer differs from its native owner")
    return {
        "dataset_doi": citation["doi"],
        "bacdive_id": source_id,
        "numbered_doi_pointer": item["pointer"],
        "numbered_reference_id": citation["ref_id"],
        "straininfo_id": owner["raw_id"],
        "straininfo_id_pointer": owner["field"],
        "native_owner_reference_pointer": native_ref,
        "case_report_owner_reference_pointer": case_ref,
        "registered_url": citation["registry_url"],
    }


def trace_case(root, case, direct, native, bridge):
    report = json.loads(checked_file(root / case["report_path"], case["report_sha256"]))
    ordinal = int(case["ordinal"])
    require(
        report["ordinal"] == ordinal
        and report["occurrence_id"] == case["occurrence_id"]
        and report["row_sha256"] == case["row_sha256"],
        "Case report cites a different release row",
    )
    rows = []
    projection = case["record_resolution"] == "predecessor_field_projection"
    for item, bacdive, record in report_items(report, projection):
        if not KEY.fullmatch(item["normalized_doi"]):
            continue
        witness = trace_item(item, bacdive, record, native)
        roles = bridge.get((ordinal, case["occurrence_id"], witness["bacdive_id"]))
        require(roles, "No matching physical release locator")
        if not projection:
            observed = {
                r["release_field"] for r in report["release_locators"] if r["bacdive_id"] == bacdive
            }
            require(observed == set(roles), "Release locator roles differ")
        rows.append(
            dict(
                ordinal=ordinal,
                occurrence_id=case["occurrence_id"],
                release_row_sha256=case["row_sha256"],
                census_role=case["census_role"],
                primary_knowledge_source=case["primary_knowledge_source"],
                release_locator_roles=roles,
                report_path=case["report_path"],
                report_sha256=case["report_sha256"],
                report_format=case["record_resolution"],
                documented_direct_literal_dois_on_original=sorted(direct.get(ordinal, set())),
                **witness,
            )
        )
    require(len({r["dataset_doi"] for r in rows}) == len(rows), "Duplicate case/dataset pair")
    return rows


def run(root, output, verified_pilot):
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if verified_pilot is not None:
        saved = protected(output / "pilot.json")
        require(digest(saved) == verified_pilot == CONTROL_SHA, "Saved pilot digest differs")
    cases, direct, native = sources(root)
    snapshot = checked_file(root / BRIDGE, PINS[BRIDGE])
    (case,) = [c for c in cases if int(c["ordinal"]) == CONTROL]
    (control,) = trace_case(root, case, direct, native, release_locators(snapshot, [case]))
    require(
        control["dataset_doi"] == "10.60712/si-id354323.1"
        and control["numbered_reference_id"] == "69760"
        and control["documented_direct_literal_dois_on_original"] == ["10.1099/ijs.0.65385-0"],
        "Positive dataset/direct-field control differs",
    )
    pilot = encode(dict(inputs=PINS, case_dataset=control))
    if verified_pilot is None:
        publish(output / "pilot.json", pilot, allow_identical=True)
        return
    require(pilot == saved, "Saved pilot differs from the independently reopened case")
    bridge = release_locators(snapshot, cases)
    rows = [r for c in cases for r in trace_case(root, c, direct, native, bridge)]
    by_record = defaultdict(set)
    for doi, (bacdive, _, _) in native.items():
        by_record[bacdive].add(doi)
    expected = {
        (ordinal, urn, doi) for ordinal, urn, bacdive in bridge for doi in by_record[bacdive]
    }
    require(
        {(r["ordinal"], r["occurrence_id"], r["dataset_doi"]) for r in rows} == expected,
        "Case reports and physical bridge differ on individual pairs",
    )
    counts = Counter((r["dataset_doi"], ROLE_COLUMNS[r["census_role"]]) for r in rows)
    for doi, (_, _, citation) in native.items():
        for column in set(ROLE_COLUMNS.values()):
            require(
                counts[doi, column] == citation["coverage"][column], "Dataset role count differs"
            )
    publish(output / "case-datasets.jsonl", b"".join(encode(r) for r in rows), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verified-pilot-sha256")
    args = parser.parse_args()
    run(args.root, args.output, args.verified_pilot_sha256)
