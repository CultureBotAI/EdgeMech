"""Trace collection and assembly accession fields for the #727 residual (2026-12-10).

Inputs are the deployed 191-case citation reports, physical September eligibility
shards, raw BacDive records, #712/#720 source routes and retained NCBI pairs.
The output contains private source locators and bibliographic identities only.
"""

import argparse
import gzip
import json
import re
from bisect import bisect_left
from collections import Counter
from pathlib import Path

from authored_doi_library_20261210 import CASES_191, INDEX_191
from authored_field_library_20261210 import INPUTS
from bacdive_occurrence_doi_identities_20261210 import attach_identities, load_identities
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from replay_authored_bacdive_citations_20261210 import encoded
from verify_bacdive_citation_sidecars_20261208 import (
    accession_slug,
    accession_tokens,
    iter_records,
    nested_entries,
    raw_accessions,
    require,
)
from verify_bacdive_doi_catalog_20261209 import reference_id

SOURCE = "370ac93655b73728f822c27c28897777a7dfc4973e656c68e39b8eb2282b3c75"
PILOT_SHA = "c505bfe20e93c20697f1305511c0773fa494240f003c9cfbafe7e1bb634b00f2"
ASSEMBLY_PILOT_SHA = "c19f77a888bdc88094c7e7e06af59ff7db1c9261372a21dcb80ae130af9a1506"
DATASETS_PILOT_SHA = "3b84d2a902081663416cb01fae8c0025665e36ede302cb1a9b254ef42f6885a5"
DATASETS_INPUTS = "4ac93ca216edb1a24aa1c5a52106c02ded8598b9d7f4c86ddf3b0b17bb58adb2"
NATIVE_SHA = "2f70b936cce43de680e5c3cffd631afeaccaa84bc05ff474f7bf023a2ea8f5bf"
ASSEMBLY_REPORT_SHA = "c0a62afe18c05918bd418c6e13d055ede1c6b56e91b1a2281b6acee6185bff8a"
ASSEMBLY_NAME = re.compile(r"GC[AF]_[0-9]+(?:\.[0-9]+)?")
ID = ("ordinal", "occurrence_id", "row_sha256")
STRAIN = "kgmicrobe.strain:"


def enroll(root):
    previous = json.loads(
        checked(root / "authored-field-source-availability-20261210/full-729.json", SOURCE)
    )
    index = json.loads(checked(root / CASES_191 / "index-191.json", INDEX_191))
    prior = {r["ordinal"]: r for r in previous["rows"]}
    indexed = {r["ordinal"]: r for r in index["rows"]}
    require(
        prior.keys() == indexed.keys()
        and len(prior) == len(index["rows"]) == len(previous["rows"]) == 191,
        "Invalid occurrence population",
    )
    rows = []
    for n, r in sorted(prior.items()):
        require(all(r[k] == indexed[n][k] for k in ID), "Prior occurrence identity changed")
        if not r["bindings"]:
            rows.append(indexed[n])
    require(len(rows) == 51, "Unexpected unchecked population")
    return rows


def collection_owner(raw_record, idx, obj, case_record):
    matches = [
        (p, token, parent)
        for p, text, parent in raw_accessions(raw_record, idx)
        for token in accession_tokens(text)
        if STRAIN + accession_slug(token) == obj
    ]
    if len(matches) != 1:
        return {
            "disposition": "ambiguous_or_no_matching_native_collection_token",
            "matching_field_count": len(matches),
        }
    path, token, parent = matches[0]
    owner = path.rsplit("/", 1)[0]
    return {
        "raw_record_index": idx,
        "token": token,
        "field_pointer": path,
        "owner_pointer": owner,
        **own_references(raw_record, idx, parent, owner, case_record),
    }


def own_references(raw_record, idx, parent, owner, case_record):
    ids = parent.get("@ref", [])
    ids = ids if isinstance(ids, list) else [ids]
    resolved = []
    for ref in ids:
        key = reference_id(ref)
        require(key is not None, "Unrecognized raw @ref")
        candidates = [
            (p, r)
            for p, r in nested_entries(raw_record, "Reference", f"/{idx}")
            if reference_id(r.get("@id")) == key
        ]
        items = []
        for p, item in candidates:
            mentions = [
                m
                for m in case_record["doi_occurrences"]
                if m["role"] == "reference_doi" and m["reference_pointer"] == p
            ]
            require(
                all(reference_id(m["reference_id"]) == key for m in mentions), "Wrong citation item"
            )
            items.append(
                {
                    "reference_pointer": p,
                    "doi_or_url": item.get("doi/url"),
                    "pmid_fields": {k: item[k] for k in ("pubmed", "Pubmed-ID") if k in item},
                    "typed_doi_mentions": mentions,
                }
            )
        resolved.append({"reference_id": ref, "items": items})
    state = (
        "bound_with_unique_own_reference"
        if resolved and all(len(r["items"]) == 1 for r in resolved)
        else "matching_field_without_unique_reference"
    )
    return {
        "disposition": state,
        "reference_locator": owner + "/@ref" if "@ref" in parent else None,
        "references": resolved,
    }


def paired_accessions(raw, endpoint):
    pairs = {}
    for tag in (
        "GenBank assembly accession",
        "RefSeq assembly accession",
        "RefSeq assembly and GenBank assemblies identical",
    ):
        values = [
            line.split(": ", 1)[1]
            for line in raw.decode().splitlines()
            if line.startswith("# " + tag + ": ")
        ]
        require(len(values) == 1, "Assembly report has missing or duplicate labels")
        pairs[tag] = values[0]
    genbank, refseq = pairs["GenBank assembly accession"], pairs["RefSeq assembly accession"]
    require(
        re.fullmatch(r"GCA_[0-9]+\.[0-9]+", genbank)
        and re.fullmatch(r"GCF_[0-9]+\.[0-9]+", refseq)
        and pairs["RefSeq assembly and GenBank assemblies identical"] == "yes"
        and endpoint in (genbank, refseq),
        "Assembly report is not an identical pair including the released endpoint",
    )
    return [other for other in (genbank, refseq) if other != endpoint]


def datasets_pair(data):
    require(
        type(data["total_count"]) is int and data["total_count"] == len(data["reports"]) == 1,
        "Expected one NCBI assembly record",
    )
    source = data["reports"][0]
    accession, paired = source["accession"], source["paired_accession"]
    info = source["assembly_info"]["paired_assembly"]
    require(
        all(
            isinstance(a, str) and ASSEMBLY_NAME.fullmatch(a) and "." in a
            for a in (accession, paired)
        )
        and accession[:3] != paired[:3]
        and info["accession"] == paired
        and info["status"] in ("current", "suppressed"),
        "Ambiguous or invalid NCBI accession pairing",
    )
    return accession, paired, info["status"]


def datasets_pairs(root, manifest):
    pairs = {}
    for line in checked(manifest, DATASETS_INPUTS).decode().splitlines():
        sha, path = line.split("  ", 1)
        data = json.loads(checked(root / path, sha))
        accession, paired, status = datasets_pair(data)
        require(accession not in pairs, "Duplicate NCBI assembly record")
        pairs[accession] = {
            "other": paired,
            "status": status,
            "source_sha256": sha,
            "source_file": path,
        }
    return pairs


def assembly_fields(raw, idx, endpoint, aliases, rec):
    require(
        ASSEMBLY_NAME.fullmatch(endpoint) and "." in endpoint, "Released assembly is unversioned"
    )
    possibilities = {
        endpoint: "exact_released_versioned_accession",
        **{a: "externally_paired_versioned_accession" for a in aliases},
    }
    matches = []
    section = raw.get("Sequence information", {})
    if not isinstance(section, dict):
        return []
    for p, entry in nested_entries(section, "Genome sequences", f"/{idx}/Sequence information"):
        acc = entry.get("accession")
        if (
            entry.get("database") != "ncbi"
            or not isinstance(acc, str)
            or not ASSEMBLY_NAME.fullmatch(acc)
        ):
            continue
        label = possibilities.get(acc)
        if label is None and "." not in acc:
            if acc == endpoint.rsplit(".", 1)[0]:
                label = "same_namespace_base_version_unrecorded"
            elif any(acc == other.rsplit(".", 1)[0] for other in aliases):
                label = "externally_paired_base_version_unrecorded"
        if label is not None:
            matches.append(
                {
                    "field_pointer": p + "/accession",
                    "owner_pointer": p,
                    "raw_accession": acc,
                    "accession_evidence": label,
                    **own_references(raw, idx, entry, p, rec),
                }
            )
    return matches


def assembly_summary(rows):
    states = Counter()
    for row in rows:
        route = row.get("assembly_source")
        if route is None:
            continue
        if not route["candidates"]:
            states["source_record_withheld"] += 1
            continue
        fields = [field for c in route["candidates"] for field in c["matching_fields"]]
        if not fields:
            states["no_matching_accession_field"] += 1
        elif len(fields) != 1 or fields[0]["disposition"] != "bound_with_unique_own_reference":
            states["multiple_fields_or_unresolved_owner"] += 1
        else:
            states[fields[0]["accession_evidence"]] += 1
    return dict(states)


def load_physical(reader, member):
    n = member["ordinal"]
    report = reader.lookup(n, member["occurrence_id"])
    require(
        report["row_sha256"] == member["row_sha256"] and report["scope_disposition"] == "eligible",
        "Incorrect release identity",
    )
    i = bisect_left(reader.ends, n)
    table, _ = reader.shard(i)
    raw = table.slice(n - reader.census["partitions"][i]["first_row"], 1).to_pylist()[0][
        "source_row"
    ]
    require(digest(raw) == member["row_sha256"], "Release bytes changed")
    f = dict(
        zip(reader.census["source"]["header"], raw.decode().rstrip("\r\n").split("\t"), strict=True)
    )
    return report, {
        key: f[key]
        for key in (
            "subject",
            "predicate",
            "object",
            "relation",
            "primary_knowledge_source",
            "source_record",
        )
        if f[key]
    }


def analyze(args):
    members = enroll(args.root)
    if args.phase != "full":
        require(args.ordinal is not None, "Select one original from the private input")
        members = [m for m in members if m["ordinal"] == args.ordinal]
        require(len(members) == 1, "Selected original outside the 51-case cohort")
        assembly_report_ordinal = args.ordinal if args.phase == "assembly-canary" else None
    else:
        require(args.ordinal is None, "Full population cannot specify a single ordinal")
        pilot = json.loads(checked(args.pilot, PILOT_SHA))
        assembly_pilot = json.loads(checked(args.assembly_pilot, ASSEMBLY_PILOT_SHA))
        datasets_pilot = json.loads(checked(args.datasets_pilot, DATASETS_PILOT_SHA))
        assembly_report_ordinal = assembly_pilot["rows"][0]["ordinal"]
    p, sha = INPUTS["deposit"]
    accessions = {
        r["ordinal"]: r for r in json.loads(gzip.decompress(checked(args.root / p, sha)))["rows"]
    }
    identities = load_identities(
        args.root / "bacdive-99-reuse-check-20261210/integrated-full.json.gz",
        args.root / "bacdive-nlm-deleted-pmids-20261210/full-700.json",
    )
    native_path = args.root / CASES_191 / "microbedecoder-record-citations.json"
    native = {r["ordinal"]: r for r in json.loads(checked(native_path, NATIVE_SHA))["rows"]}
    paired = (
        datasets_pairs(args.root, args.datasets_manifest)
        if args.phase in ("full", "datasets-canary")
        else {}
    )
    rows = []
    selected = {}
    selected_assemblies = {}
    with open_lookup(
        args.census,
        args.scope,
        args.root / "doi-full.sqlite",
        args.root / "doi-full-readback-v2.json",
    ) as reader:
        for m in members:
            n = m["ordinal"]
            report, graph = load_physical(reader, m)
            attach_identities(report, *identities)
            deployed = json.loads(checked(args.root / CASES_191 / m["file"], m["report_sha256"]))
            require(
                all(k in deployed and deployed[k] == v for k, v in report.items()),
                "Maintained DOI lookup disagrees with deployed case",
            )
            row = {
                **{k: m[k] for k in ID},
                "graph": graph,
                "citation_report": m["file"],
                "citation_report_sha256": m["report_sha256"],
                "record_citations": [
                    {"record_pointer": r["record_pointer"], "doi_occurrences": r["doi_occurrences"]}
                    for s in report["strains"]
                    for r in s["records"]
                ],
                "field": {"disposition": "no_additional_field_bound_by_this_route"},
            }
            rows.append(row)
            direct = [
                (s, r)
                for s in report["strains"]
                for r in s["records"]
                if graph["subject"] == STRAIN + "bacdive_" + str(s["bacdive_id"])
            ]
            if (
                graph["primary_knowledge_source"] == "infores:bacdive"
                and graph["predicate"] == "biolink:close_match"
                and graph["object"].startswith(STRAIN)
                and len(direct) == 1
            ):
                s, r = direct[0]
                idx = int(r["record_pointer"].removeprefix("/"))
                selected.setdefault(idx, []).append((row, s["bacdive_id"], r))
                prior = accessions[n]
                require(all(m[k] == prior[k] for k in ID), "Prior accession identity changed")
                row["earlier_accession_search"] = {
                    "accession_state": prior["accession_state"],
                    "resolutions": [a["route"]["resolution"] for a in prior["accession_routes"]],
                }
            if graph["primary_knowledge_source"] == "infores:microbedecoder" and graph[
                "object"
            ].startswith("ncbi.assembly:"):
                src = native[n]
                require(
                    all(m[k] == src[k] for k in ID)
                    and src["source_record"] == graph["source_record"],
                    "Wrong historical source record",
                )
                row["assembly_source"] = {
                    "native_disposition": src["disposition"],
                    "source_record": src["source_record"],
                    "reported_bacdive_id": src["bacdive_id_cell"],
                    "source_citation_comparison_sha256": NATIVE_SHA,
                    "candidates": [],
                }
                for rec in src["citation_records"]:
                    idx = rec["record_index"]
                    bid = rec["bacdive_id"]
                    candidate = {
                        "record_index": idx,
                        "bacdive_id": bid,
                        "record_doi_occurrences": rec["doi_occurrences"],
                        "matching_fields": [],
                    }
                    row["assembly_source"]["candidates"].append(candidate)
                    selected_assemblies.setdefault(idx, []).append((row, bid, rec, candidate))
    seen = set()
    for idx, raw in iter_records(args.raw):
        if idx in selected or idx in selected_assemblies:
            seen.add(idx)
        for row, bid, rec in selected.get(idx, []):
            require(raw["General"]["BacDive-ID"] == bid, "Wrong raw strain")
            row["field"] = collection_owner(raw, idx, row["graph"]["object"], rec)
        for row, bid, rec, candidate in selected_assemblies.get(idx, []):
            require(raw["General"]["BacDive-ID"] == bid, "Wrong source-record strain")
            endpoint = row["graph"]["object"].split(":", 1)[1]
            aliases = []
            if row["ordinal"] == assembly_report_ordinal:
                aliases = paired_accessions(
                    checked(args.assembly_report, ASSEMBLY_REPORT_SHA), endpoint
                )
                candidate["versioned_external_aliases"] = aliases
                candidate["versioned_external_alias_evidence_sha256"] = ASSEMBLY_REPORT_SHA
            elif endpoint in paired:
                candidate["ncbi_paired_accession"] = paired[endpoint]
                aliases = [paired[endpoint]["other"]]
            candidate["matching_fields"] = assembly_fields(raw, idx, endpoint, aliases, rec)
    require(seen == set(selected) | set(selected_assemblies), "Selected raw record absent")
    if args.phase == "full":
        for saved in (pilot, assembly_pilot, datasets_pilot):
            number = saved["rows"][0]["ordinal"]
            require(
                [r for r in rows if r["ordinal"] == number] == saved["rows"], "Pilot not reproduced"
            )
    property_groups = Counter(
        (
            r["graph"]["primary_knowledge_source"],
            r["graph"]["predicate"],
            r["graph"]["object"].split(":", 1)[0],
        )
        for r in rows
    )
    result = {
        "source_sha256": SOURCE,
        "index_sha256": INDEX_191,
        "selected_phase": args.phase,
        "rows": rows,
        "source_property_groups": [
            {"source": s, "predicate": p, "object_namespace": o, "originals": n}
            for (s, p, o), n in sorted(property_groups.items())
        ],
        "collection_dispositions": dict(Counter(r["field"]["disposition"] for r in rows)),
        "assembly_dispositions": assembly_summary(rows),
        "scientific_credit": 0,
    }
    data = encoded(result)
    publish(args.out, data, allow_identical=True)
    print(len(rows), digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "raw", "census", "scope", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--assembly-report", type=Path, required=True)
    parser.add_argument("--datasets-manifest", type=Path, required=True)
    parser.add_argument(
        "--phase", choices=("canary", "assembly-canary", "datasets-canary", "full"), required=True
    )
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--assembly-pilot", type=Path)
    parser.add_argument("--datasets-pilot", type=Path)
    parser.add_argument("--ordinal", type=int, help="Private original selected for one pilot")
    args = parser.parse_args()
    if args.phase == "full" and (
        not args.pilot or not args.assembly_pilot or not args.datasets_pilot
    ):
        parser.error("Full requires all three saved canaries")
    analyze(args)
