"""Bind individually checked September assembly citation routes to the frozen v4 inventory.

EdgeMech #444, 2026-12-09. Read the original GSS, CSV, BacDive JSON, registry
metadata, census/scope and v4 inventory. Persist only reviewed added rows, their
original DOI pointers and the immutable v4 parent. All credits remain zero.
"""

import argparse
import csv
import gzip
import io
import json
import os
import stat
from bisect import bisect_left
from pathlib import Path

from inventory_assembly_bacdive_citations_20261209 import record_witness, strain_context
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from plan_microbedecoder_assembly_locators_20261209 import CSV_SHA, direct_token
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from summarize_bacdive_locator_join_20261209 import CATALOG, MEMBER, RAW, RELEASE
from verify_assembly_bacdive_k24_hold_20261209 import V4
from verify_assembly_citation_correction_20261209 import DATASET, DOI_FIELDS, index, require
from verify_bacdive_citation_sidecars_20261208 import iter_records

from edgemech.evidence_campaign import references

GSS = "31cb2ac2d4eaf965a92a02ad28a39cfece141f703b17815b4223ac091ea603f3"
BASE_READBACK = "57f0ab1d40f6a9f2388726b00c2ed60aeeff9cb7833fc08c9a51051b34405a14"
JW200 = 7773545
SR4 = 7773546
CASES = {
    JW200: dict(
        ordinal=JW200,
        native_row=19969,
        native_lpsn="782503",
        release_lpsn="70447",
        bacdive_id=16832,
        assembly="GCA_000192295.2",
        paired="GCF_000192295.1",
        biosample="SAMN00713592",
        strain="JW 200",
        raw_designation="JW200",
        deposits=("ATCC 31550", "DSM 2246"),
        raw_index=16695,
        conflicting_label="Escherichia coli",
        registry_sha256="07b036eedce448d366eec4c1d3ee4721eb058212b0046e6f571e20ac824702e2",
        occurrence_id="urn:kg-microbe:occurrence:v1:b7b7e67595acfdf1777cc9bd366ee9e7c50ae3e3b79c309ecdf8a3c59ffd2f24",
        row_sha256="29f5675c8556200a327d723381586e53762b9eda60dc2901022db934d277d5ba",
        basis="verified_native_synonym_and_strain_assembly",
    ),
    SR4: dict(
        ordinal=SR4,
        native_row=19976,
        native_lpsn="782509",
        release_lpsn="70447",
        bacdive_id=16844,
        assembly="GCF_000262445.1",
        paired="GCA_000262445.1",
        biosample="SAMN02261414",
        strain="SR4",
        conflicting_label="Mycobacterium tuberculosis",
        raw_designation="SR4",
        deposits=("DSM 12299",),
        raw_index=16674,
        registry_sha256="1b776189935256724ce5890440cc8686a5473fe13caefe61b9410c7a645a0754",
        occurrence_id="urn:kg-microbe:occurrence:v1:41e2e9f17f1cc495b9e96b34c5d100245684224d33dd8f29598b3ca074dca5ef",
        row_sha256="268d611f62ea5c68a0d51924a0a13ee3a15d0d9f4c6ec49d21bc05987f2c1505",
        basis="verified_native_synonym_and_strain_assembly",
    ),
}


def native_rows(path, selected):
    """Use complete pinned native rows; preserve the conflicting source label on reviewed cases."""
    native = {c["native_row"] for c in selected}
    with io.TextIOWrapper(
        io.BytesIO(checked(path, CSV_SHA)), encoding="utf-8", errors="surrogateescape", newline=""
    ) as stream:
        records = {i: r for i, r in enumerate(csv.DictReader(stream), 1) if i in native}
    require(records.keys() == native, "Missing original CSV record")
    return records


def check_taxon(case, gss):
    """Require the native synonym to point directly to the actual original release subject."""
    source = gss[case["native_lpsn"]]
    target = gss[case["release_lpsn"]]
    source_status = {token.strip() for token in source["status"].lower().split(";")}
    require(
        source["record_lnk"] == target["record_no"]
        and "synonym" in source_status
        and not target["record_lnk"]
        and "correct name" in target["status"].lower()
        and bool(target["subsp_epithet"]),
        "The frozen GSS does not support the reviewed synonym-to-subspecies link",
    )
    return {
        "original_record": source["record_no"],
        "original_record_lnk": source["record_lnk"],
        "accepted_record": target["record_no"],
        "target_epithet": target["subsp_epithet"],
    }


def verified_raw_identity(case, raw, native_names):
    """Match literal collection accessions plus the independently attested specific designation spelling."""
    i = case["raw_index"]
    ctx = strain_context(raw, i, case["assembly"], native_names)
    designation = raw["Name and taxonomic classification"]["strain designation"]
    require(
        set(case["deposits"]) <= set(ctx["shared_deposit_tokens"])
        and designation == case["raw_designation"]
        and designation.replace(" ", "") == case["strain"].replace(" ", ""),
        "The BacDive record lacks its reviewed literal deposit or designation",
    )
    ctx["reviewed_designation"] = {
        "pointer": f"/{i}/Name and taxonomic classification/strain designation",
        "literal": designation,
        "original_and_ncbi": case["strain"],
        "comparison": "exact"
        if designation == case["strain"]
        else "documented_space_difference_with_two_exact_deposits",
    }
    return ctx


def bind_source(case, raw, reader, registry, sources, gss):
    """Bind native, release, acceptance, assembly and raw DOI owner on the same occurrence."""
    ordinal = case["ordinal"]
    evidence = reader.lookup(ordinal, case["occurrence_id"])
    require(
        evidence["row_sha256"] == case["row_sha256"]
        and evidence["scope_disposition"] == "eligible"
        and not evidence["release_locators"]
        and not evidence["unresolved_release_inputs"],
        "Eligibility or existing BacDive locators differ",
    )
    part = bisect_left(reader.ends, ordinal)
    table, _ = reader.shard(part)
    offset = ordinal - reader.census["partitions"][part]["first_row"]
    original = table.slice(offset, 1).to_pylist()[0]["source_row"]
    header = reader.census["source"]["header"]
    edge = dict(zip(header, original.decode().rstrip("\r\n").split("\t"), strict=True))
    source_id = f"sha256:{CSV_SHA}#record={case['native_row']}"
    require(
        (
            edge["subject"],
            edge["predicate"],
            edge["object"],
            edge["relation"],
            edge["primary_knowledge_source"],
            edge["source_record"],
        )
        == (
            "lpsn:" + case["release_lpsn"],
            "biolink:close_match",
            "ncbi.assembly:" + case["assembly"],
            "skos:closeMatch",
            "infores:microbedecoder",
            source_id,
        ),
        "Released endpoint or native source differs",
    )
    # Prior accession routes require a kgmicrobe.strain endpoint. Both endpoints are bound above.
    publication_keys, warnings = references(edge)
    require(
        not publication_keys and not warnings,
        "Existing graph publication route or unresolved publication",
    )
    native = sources[case["native_row"]]
    lpsn, assembly, reported, names = (
        native[k] for k in ("LPSN_ID", "GTDB_ID", "BacDive_ID", "Strain")
    )
    require(
        native["NCBI_Species"] == case["conflicting_label"],
        "Contradicted native species field changed",
    )
    require(
        lpsn == case["native_lpsn"]
        and direct_token(assembly, case["assembly"])
        and reported == str(case["bacdive_id"])
        and {case["strain"], *case["deposits"]} <= {v.strip() for v in names.split(";")},
        "Native accession, strain, BacDive or LPSN differs",
    )
    taxon = check_taxon(case, gss)
    (ncbi,) = registry["reports"]
    require(
        (
            ncbi["accession"],
            ncbi["paired_accession"],
            ncbi["organism"]["infraspecific_names"]["strain"],
            ncbi["assembly_info"]["biosample"]["accession"],
        )
        == (case["assembly"], case["paired"], case["strain"], case["biosample"]),
        "NCBI strain or assembly differs",
    )
    i, bid = case["raw_index"], case["bacdive_id"]
    indices = [
        r[0]
        for r in reader.db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (bid,))
    ]
    require(
        indices == [i] and raw["General"]["BacDive-ID"] == bid,
        "Reported BacDive record missing or ambiguous",
    )
    ctx = verified_raw_identity(case, raw, names)
    detail = record_witness(reader.db, i, raw, reader.malformed.get((i, bid), []))
    require(
        any(m["role"] in DOI_FIELDS for m in detail["typed_mentions"]),
        "Source contains no typed DOI lead",
    )
    row = dict(
        ordinal=ordinal,
        occurrence_id=case["occurrence_id"],
        row_sha256=case["row_sha256"],
        native_row=case["native_row"],
        source_record=source_id,
        assembly=case["assembly"],
        biosample=case["biosample"],
        bacdive_id=bid,
        original_lpsn=lpsn,
        released_lpsn=case["release_lpsn"],
        gss=taxon,
        assembly_sha256=case["registry_sha256"],
        strain_context=ctx,
        conflicting_source_field={
            "field": "NCBI_Species",
            "literal": native["NCBI_Species"],
            "status": "contradicted_by_strain_deposit_and_versioned_assembly",
            "used_for_citation_owner": False,
        },
        native_row_sha256=digest(
            json.dumps(native, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        ),
        bibliography_scope="matched strain record only; taxon-assembly equivalence and exact subspecies membership require separate scientific assessment",
        citation_record_indices=[i],
        citation_record_basis=case["basis"],
    )
    return row, detail


def differential(base, receipt, additions, records):
    """Join the overlay to exact immutable v4 rows and independently count old and new assignments."""
    rows = index(base["release_occurrences"], "ordinal")
    original = index(base["bacdive_source_records"], "raw_index")
    require(not rows.keys() & additions.keys(), "Addition already has a v4 occurrence")
    for i in records.keys() & original.keys():
        require(original[i] == records[i], "Conflicting source record")
    source = {**original, **records}

    def counts(assignments):
        seen, keys, qualifying = set(), set(), set()
        for n, r in assignments.items():
            for i in r["citation_record_indices"]:
                seen.add(i)
                selected = {
                    m["normalized_doi"]
                    for m in source[i]["typed_mentions"]
                    if m["role"] in DOI_FIELDS
                }
                keys.update(selected)
                if selected:
                    qualifying.add(n)
        return qualifying, seen, keys

    prior, previous_records, previous_keys = counts(rows)
    require(
        (len(rows), len(prior), len(previous_records), len(previous_keys))
        == (
            14061,
            receipt["qualifying_raw_citation_occurrences"],
            receipt["distinct_assigned_records"],
            receipt["distinct_reference_or_bibliography_keys"],
        ),
        "Frozen v4 cardinalities differ",
    )
    joined, used, keys = counts({**rows, **additions})
    require(
        joined - prior == set(additions) and prior <= joined, "A prior or new occurrence changed"
    )
    eligible = receipt["eligible"]
    union = receipt["distinct_route_union"] + len(joined - prior)
    return dict(
        preserved_v4_assignments=len(rows),
        qualifying_assembly_occurrences=len(joined),
        new_qualifying=len(joined - prior),
        considered_assembly_occurrences=len(rows) + len(additions),
        distinct_assigned_records=len(used),
        distinct_typed_doi_keys=len(keys),
        straininfo_dataset_keys=sum(bool(DATASET.fullmatch(k)) for k in keys),
        earlier_independent_routes=receipt["earlier_disjoint_routes"],
        eligible=eligible,
        distinct_raw_or_graph_route_union=union,
        residual=eligible - union,
    )


def run(args):
    selected = [CASES[args.ordinal]] if args.phase == "canary" else list(CASES.values())
    expected = {c["raw_index"] for c in selected}
    found = {i: r for i, r in iter_records(args.raw) if i in expected}
    require(found.keys() == expected, "Selected raw record absent")
    names = {c[k] for c in selected for k in ("native_lpsn", "release_lpsn")}
    gss = index(
        [
            r
            for r in csv.DictReader(
                io.StringIO(checked(args.gss, GSS).decode("utf-8-sig"), newline="")
            )
            if r["record_no"] in names
        ],
        "record_no",
    )
    require(gss.keys() == names, "Selected GSS row absent")
    sources = native_rows(args.microbedecoder, selected)
    rows, records = {}, {}
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        for c in selected:
            registry = json.loads(
                checked(args.registry_dir / (c["assembly"] + ".json"), c["registry_sha256"])
            )
            row, detail = bind_source(c, found[c["raw_index"]], reader, registry, sources, gss)
            rows[c["ordinal"]] = row
            records[c["raw_index"]] = detail
    base = json.loads(gzip.decompress(checked(args.base, V4["full"])))
    receipt = json.loads(checked(args.base_readback, BASE_READBACK))
    require(receipt["v4_sha256"] == V4["full"], "Original v4 readback differs")
    result = dict(
        format="edgemech-assembly-citation-supplement/v1",
        phase=args.phase,
        base_v4_sha256=V4["full"],
        base_readback_sha256=BASE_READBACK,
        release_manifest_sha256=RELEASE,
        edge_member_sha256=MEMBER,
        raw_bacdive_sha256=RAW,
        catalog_sha256=CATALOG,
        source_csv_sha256=CSV_SHA,
        gss_sha256=GSS,
        added_occurrences=list(rows.values()),
        added_source_records=list(records.values()),
        external_papers_counted_as_raw=False,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )
    if args.phase == "full":
        result["full_differential"] = differential(base, receipt, rows, records)
    else:
        require(
            not any(r["ordinal"] in rows for r in base["release_occurrences"]),
            "Canary already in v4",
        )
    return result


def save_verified_private(path, payload):
    """Publish once and verify the bytes and private mode on the same regular-file descriptor."""
    save_once(path, payload)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as saved:
        info = os.fstat(saved.fileno())
        require(
            stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600,
            "Saved output must be a private regular file with mode 0600",
        )
        require(saved.read() == payload, "Saved output differs")
        current = path.lstat()
        require(
            os.path.samestat(info, current) and current.st_mode == info.st_mode,
            "Saved output changed during verification",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in (
        "raw",
        "gss",
        "microbedecoder",
        "registry-dir",
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "base",
        "base-readback",
        "out",
    ):
        parser.add_argument("--" + opt, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--ordinal", choices=tuple(CASES), type=int)
    args = parser.parse_args()
    if (args.phase == "canary") != (args.ordinal is not None):
        parser.error("Exactly one explicit ordinal is required for the canary only")
    payload = encoded(run(args))
    save_verified_private(args.out, payload)
    print(digest(payload))
