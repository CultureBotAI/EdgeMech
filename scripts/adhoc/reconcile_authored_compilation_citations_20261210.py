"""Reconcile the 16 authored compiler-field citations to Figshare rows and frozen holdings.

Read authenticated #762 field bindings, both family inventories, their qualified
shape overlays, the original v3 table, #723 literal record reports and the 18:00
local-library measurement. Write one private canary or a complete report, 2026-12-10.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import (
    HOSTS,
    ROSTER,
    body_records,
    validate_holdings,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

COMPILER = "10.1128/msphere.00237-17"
INPUTS = {
    "fields": (
        "field-source-access-by-host-20261210/full-765.json",
        "baa412143262639e7404f67e31053ccd8d6065e1eb55c3d7d81ddcbe78f6b6f2",
    ),
    "shape": (
        "compiler-shape-primary-full-v2/occurrences.jsonl",
        "344725c90b4ce5e4c0ebe85a387081aaeec8cc1287367cfd2c06af51ec22fea4",
    ),
    "spelling": (
        "singulisphaera-3221149-primary/overlay-full-v3.json",
        "4fce355c8841d2686806f591205e42b8f9d8d19626ebc4a405f22d048fe3d5f6",
    ),
    "compact": (
        "compact-type-deposit-citations-493/full-post500.json",
        "905dc717d7034cd0453ef59276de32e4eabd99264a4e60fc3d4b8bc1d5bffaf5",
    ),
    "gram": (
        "signed-gram-compilation-article-leads-20261210/full.json.gz",
        "3cc81fef55939a67feab5df73f32f1446dfc543481fa1813fab42595e1ff5c74",
    ),
    "dataset": (
        "gram-opposition-field-references-20261210/IJSEM_pheno_db_v1.0.txt",
        "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26",
    ),
    "index": (
        "authored-task65-citations-191-20261210/final-724/index-191.json",
        "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de",
    ),
    "typed": (
        "roster-field-attribution-20261210/full.json",
        "800c089357544b24c0b72c6dc7838cff0e640653c59f4976aeb4d502e862eb5c",
    ),
    "holdings": (
        "library-bacdive-availability-1800-20261210/bound-full.json",
        "0a3aafcc35e77a6cc8c3c7fcb619e234e44e70ca26f001016cbce638bb45b400",
    ),
    "m1": (
        "library-bacdive-availability-1800-20261210/m1-full.json",
        "30803be751d6fe58a11c96914cabe9fabe51c688ff555dfd6a7b665ada62c41d",
    ),
    "m5": (
        "library-bacdive-availability-1800-20261210/m5-full.json",
        "a749ed6274a1cc6387b806edd89b9b5d3a456b23e2b88268625a28ea7d27ed9a",
    ),
}


def read(root, name):
    path, pin = INPUTS[name]
    return checked_file(root / path, pin)


def select_dataset(table, candidates):
    result = []
    for candidate in candidates:
        n, fields = candidate["data_row"], candidate["fields"]
        require(type(n) is int and 1 <= n <= len(table), "Unsupported data row")
        require(
            all(table[n - 1][k] == v for k, v in fields.items()), "Physical Figshare fields differ"
        )
        result.append({"data_row": n, "fields": fields})
    return result


def holdings_for(key, typed, holdings):
    if key not in typed:
        return {
            "within_measured_roster": False,
            "hosts": {h: {"status": "unmeasured"} for h in HOSTS},
        }
    hosts = {}
    for host in HOSTS:
        records = holdings["resources"].get(key, {}).get(host, [])
        status = (
            "body_verified"
            if body_records(records)
            else ("other_verified_bytes" if records else "no_verified_bytes")
        )
        hosts[host] = {"status": status, "records": records}
    return {"within_measured_roster": True, "hosts": hosts}


def trace_shape(source, compact):
    qualified = source["computed_original_article_doi"]
    disposition = source["disposition"]
    candidates = list(source["compilation_row_candidates"])
    if compact is not None:
        require(
            not qualified
            and compact["occurrence_id"] == source["occurrence_id"]
            and compact["row_sha256"] == source["row_sha256"],
            "Compact overlay occurrence mismatch",
        )
        qualified = compact["doi"]
        disposition = "qualified_compact_deposits"
        if not any(row["data_row"] == compact["dataset_row"] for row in candidates):
            candidates.append(
                {"data_row": compact["dataset_row"], "fields": compact["dataset_fields"]}
            )
    paths = {
        (r["field_pointer"], r["reference_pointer"], r["pointer"], r["reference_id"])
        for r in source["literal_compiler_source_paths"]
        if r["normalized_doi"] == COMPILER
    }
    return source["row_sha256"], paths, candidates, qualified, source["disposition"], disposition


def trace_gram(trace):
    paths = {
        (r["field"], r["reference_item"], m["pointer"], str(r["reference_id"]))
        for r in trace["compilation_links"]
        for m in r["mentions"]
        if m["normalized_doi"] == COMPILER
    }
    return (
        trace["original"]["row_sha256"],
        paths,
        trace["candidates"],
        trace["same_sign_article_lead"],
        trace["identity_status"],
        trace["dataset_gram_comparison"],
    )


def build(root, ordinal):
    field_index = json.loads(read(root, "fields"))["originals"]
    bindings = {
        int(n): entry["bindings_by_doi"][COMPILER]
        for n, entry in field_index.items()
        if COMPILER in entry["bindings_by_doi"]
    }
    require(
        len(bindings) == 16 and (ordinal is None or ordinal in bindings),
        "Unknown compilation-field original",
    )
    selected = set(bindings) if ordinal is None else {ordinal}
    shapes = {
        s["row_number"]: s
        for s in map(json.loads, read(root, "shape").splitlines())
        if s["row_number"] in selected
    }
    grams = {
        r["trace"]["original"]["ordinal"]: r
        for r in json.loads(gzip.decompress(read(root, "gram")))["occurrences"]
        if r["trace"]["original"]["ordinal"] in selected
    }
    compact = {
        r["ordinal"]: r
        for r in json.loads(read(root, "compact"))["leads"]
        if r["ordinal"] in selected
    }
    require(
        not any(r["ordinal"] in selected for r in json.loads(read(root, "spelling"))["leads"]),
        "Spelling overlay requires resolution for this original",
    )
    require(
        set(shapes).isdisjoint(grams) and set(shapes) | set(grams) == selected,
        "Each field must have exactly one source family",
    )
    with io.TextIOWrapper(
        io.BytesIO(read(root, "dataset")), encoding="latin-1", newline=""
    ) as stream:
        table = list(csv.DictReader(stream, delimiter="\t"))
    holdings = json.loads(read(root, "holdings"))
    validate_holdings(holdings)
    roles = json.loads(read(root, "typed"))
    require(
        roles["typed_roster_sha256"] == ROSTER and len(roles["doi_mention_counts"]) == 84671,
        "Different measured DOI universe",
    )
    measurements = {}
    for host in HOSTS:
        observed = json.loads(read(root, host))
        require(
            observed["host"] == host
            and observed["roster_sha256"] == ROSTER
            and holdings[host + "_measurement_sha256"] == INPUTS[host][1],
            "Wrong local library measurement",
        )
        measurements[host] = {
            k: observed[k] for k in ("started", "finished", "selected_roster_keys")
        }
    all_rows = []
    source_keys = {COMPILER}
    case_index = json.loads(read(root, "index"))["rows"]
    for index in case_index:
        n = index["ordinal"]
        if n not in selected:
            continue
        path = Path(INPUTS["index"][0]).parent / index["file"]
        case = json.loads(checked_file(root / path, index["report_sha256"]))
        require(
            case["ordinal"] == n
            and case["scope_disposition"] == "eligible"
            and (case["occurrence_id"], case["row_sha256"])
            == (index["occurrence_id"], index["row_sha256"]),
            "Per-original enrolled identity differs",
        )
        family = "cell_shape" if n in shapes else "signed_gram"
        item = shapes[n] if n in shapes else grams[n]
        require(item["occurrence_id"] == case["occurrence_id"], "Family occurrence differs")
        row_hash, paths, candidates, qualified, original_status, final_status = (
            trace_shape(item, compact.get(n)) if n in shapes else trace_gram(item["trace"])
        )
        actual_paths = {
            (r["field"], r["raw_item"], r["mention_pointer"], str(r["reference_id"]))
            for r in bindings[n]
        }
        require(
            paths == actual_paths
            and row_hash == case["row_sha256"]
            and all(
                r["family"] == family
                and r["occurrence_id"] == case["occurrence_id"]
                and r["source_row_sha256"] == row_hash
                for r in bindings[n]
            ),
            "Field, owner or identity differs",
        )
        records = [r for strain in case["strains"] for r in strain["records"]]
        require(len(records) == 1, "Unresolved BacDive record")
        mentions = records[0]["doi_occurrences"]
        bibliography = [r for r in mentions if r["role"] == "bibliography_doi"]
        for binding in bindings[n]:
            require(
                any(
                    r["role"] == "reference_doi"
                    and r["normalized_doi"] == COMPILER
                    and r["pointer"] == binding["mention_pointer"]
                    and r["reference_pointer"] == binding["raw_item"]
                    for r in mentions
                ),
                "Compiler DOI is absent from the literal reference item",
            )
        real = select_dataset(table, candidates)
        keys = {
            r["fields"]["article doi"].strip().lower()
            for r in real
            if r["fields"]["article doi"].strip()
        }
        require(
            not qualified or qualified in keys, "Qualified DOI differs from the actual table row"
        )
        source_keys.update(keys)
        all_rows.append(
            dict(
                ordinal=n,
                occurrence_id=case["occurrence_id"],
                row_sha256=row_hash,
                family=family,
                compiler_field_bindings=bindings[n],
                original_status=original_status,
                final_status=final_status,
                qualified_primary=qualified,
                figshare_rows=real,
                record_bibliography=bibliography,
                bibliography_for_qualified_primary=[
                    r for r in bibliography if r["normalized_doi"] == qualified
                ],
                candidate_keys_in_own_bibliography=sorted(
                    keys & {r["normalized_doi"] for r in bibliography}
                ),
            )
        )
    require(
        {r["ordinal"] for r in all_rows} == selected and len(all_rows) == len(selected),
        "Incomplete selection",
    )
    qualified_keys = {r["qualified_primary"] for r in all_rows if r["qualified_primary"]}
    return dict(
        inputs={k: v[1] for k, v in INPUTS.items()},
        measurements=measurements,
        rows=all_rows,
        holdings={
            k: holdings_for(k, roles["doi_mention_counts"], holdings) for k in sorted(source_keys)
        },
        summary=dict(
            originals=len(all_rows),
            qualified_originals=sum(bool(r["qualified_primary"]) for r in all_rows),
            qualified_primary_keys=len(qualified_keys),
            families=dict(Counter(r["family"] for r in all_rows)),
            separately_in_own_bibliography=sum(
                bool(r["bibliography_for_qualified_primary"]) for r in all_rows
            ),
        ),
        scientific_review_credit=0,
    )


def encode(report):
    return (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one", type=int)
    mode.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    if args.one is not None:
        result = build(args.root, args.one)
    else:
        retained = args.pilot.read_bytes()
        pilot = json.loads(retained)
        row = pilot["rows"][0]
        require(
            row["qualified_primary"] and retained == encode(build(args.root, row["ordinal"])),
            "Reopen a qualified original from the actual source",
        )
        result = build(args.root, None)
        require(row in result["rows"], "Pilot row differs from complete set")
        result["pilot_sha256"] = digest(retained)
    publish(args.out, encode(result), allow_identical=True)
