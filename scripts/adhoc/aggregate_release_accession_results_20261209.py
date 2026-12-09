"""Reconcile saved #321 factored reports to #385 candidate rows, 2026-12-09.

Inventory mode freezes report/receipt hashes. Audit mode requires that independent
roster digest, the pinned release and BacDive inputs, and emits aggregate counts.
"""

import argparse
import hashlib
from collections import Counter
from functools import lru_cache
from pathlib import Path

import measure_release_accession_coverage_20261209 as original
from bacdive_citation_json_20261208 import load_artifact_json
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import checked, locate, open_lookup
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_release_accession_coverage_20261209 import require, same
from verify_release_accession_factored_20261209 import reopen_v3_route, resolve_source

from edgemech.evidence_campaign import REFERENCE_FIELDS, references

PREFILTER = "92506a7bfcd08032a23d6d663f14aaf847bc8f5354a627dc5b08e449344c6c2d"
INDEX = "eed7c10103e5c81929520d6d0e06d75294d6505e32376bc94eca7f8fd1c8c4bc"
LINEAGE = {
    "index_producer_sha256": "885b4bc3144c28d25d192b74d786fbc47dcab9e5a854e11fab9d1e973fc2403c",
    "index_verifier_sha256": "b08b6c8c5bd29e7097ddaf185ed0b073b2e03feed509ed6e8fa913230a61b339",
    "index_readback_sha256": "98ad1d47a0dea8fc40109adb8e5e36c18319200ca49528fd0a4c6c056d031c4b",
}
WRITER = "70fa0fc26ab267714b10c7a58b3a63d5f8572940b5f4f72e11dd771647502f3f"
VERIFIER = "bf2d2338c808c18c9ae757762435aea8e9081c579c3598986f733a58b2cb27a6"
BINDINGS = {
    "release_manifest_sha256": original.RELEASE,
    "edge_member_sha256": original.MEMBER,
    "census_manifest_sha256": original.CENSUS,
    "scope_manifest_sha256": original.SCOPE,
    "catalog_sha256": original.CATALOG,
    "catalog_verifier_sha256": original.CATALOG_READBACK,
    "raw_sha256": original.RAW,
    "index_sha256": INDEX,
}
GROUPS = ("no_explicit_locator", "explicit_without_record_doi", "explicit_with_record_doi")
GRAPH_FIELDS = (
    *REFERENCE_FIELDS,
    "source_citation_base64",
    "primary_knowledge_source",
    "value_encoding",
)


def selection(path, phase):
    data = load_artifact_json(checked(path, PREFILTER))
    result = {}
    for row in data["partitions"]:
        i, counts = row["partition"], row["counts"]
        supported = counts["supported"]
        exclusive = supported - counts["supported_with_explicit_locator"]
        if (
            (phase == "canary" and i == 150)
            or (phase == "nonoverlap" and exclusive)
            or (phase == "overlap" and supported and not exclusive)
            or (phase == "all" and supported)
        ):
            result[i] = row
    require(
        len(result) == {"canary": 1, "nonoverlap": 48, "overlap": 206, "all": 254}[phase],
        "Incomplete prefilter selection",
    )
    return result


def filenames(root, i):
    return root / f"partition-{i}.json", root / f"partition-{i}-readback.json"


def roster_bytes(parts, root):
    lines = []
    for i in parts:
        report, receipt = filenames(root, i)
        with report.open("rb") as stream:
            sha = hashlib.file_digest(stream, "sha256").hexdigest()
        raw = receipt.read_bytes()
        obj = load_artifact_json(raw)
        require(
            (obj.get("partition"), obj.get("verification"), obj.get("report_sha256"))
            == (i, "passed", sha),
            "Incomplete or incorrect saved pair",
        )
        lines.append(f"{i}\t{sha}\t{digest(raw)}\n")
    return "".join(lines).encode()


def flags_for_links(links):
    doi = pmid = False
    for link in links:
        if link["resolution"] == "unique_reference":
            (entry,) = link["reference_candidates"]
            doi |= bool(entry["literal_reference_dois"])
            pmid |= bool(entry["pmid"])
    return doi, pmid


def evidence_reader(reader, index):
    # #316's explicit-BacDive baseline admits these two DOI roles for any linked record.
    by_record = dict(
        reader.db.execute(
            "SELECT DISTINCT r.record_index,r.bacdive_id FROM records r JOIN doi_occurrences d USING(record_index) "
            "WHERE d.role IN ('reference_doi','bibliography_doi')"
        )
    )

    @lru_cache(maxsize=150000)
    def field_flags(source_json, field_pointer):
        source = load_artifact_json(source_json)
        record = {key: source[key] for key in ("record_index", "record_pointer", "bacdive_id")}
        links = resolve_source(
            source, "field_owner_references", record, reader, index, field_pointer
        )
        return flags_for_links(links)

    def route_flags(ref, nodes):
        route = reopen_v3_route(ref, nodes, set())
        state = route["resolution"]
        if state != "unique_exact_accession":
            return state, False, False, False
        (record,) = route["candidate_records"]
        require(
            route["selected_record_pointer"] == record["record_pointer"], "Selected source missing"
        )
        literal = by_record.get(record["record_index"]) == record["bacdive_id"]
        has_doi = has_pmid = False
        for f in record["matched_collection_fields"]:
            d, p = field_flags(
                encoded(f["field_owner_references_source"]), f["collection_field_pointer"]
            )
            has_doi |= d
            has_pmid |= p
        return state, literal, has_doi, has_pmid

    return set(by_record.values()), route_flags


def stats_one(record_doi, field_doi, field_pmid, unique, graph_doi, graph_pmid, explicit_doi):
    field = field_doi or field_pmid
    lead = record_doi or field
    graph = graph_doi or graph_pmid
    return {
        "supported": 1,
        "unique_accession": int(unique),
        "accession_record_context_doi": int(record_doi),
        "field_doi": int(field_doi),
        "field_pmid": int(field_pmid),
        "field_doi_and_pmid": int(field_doi and field_pmid),
        "field_publication": int(field),
        "accession_record_or_field_publication": int(lead),
        "graph_doi": int(graph_doi),
        "graph_pmid": int(graph_pmid),
        "graph_doi_or_pmid": int(graph),
        "accession_lead_with_graph_identifier": int(lead and graph),
        "accession_lead_without_graph_identifier": int(lead and not graph),
        "accession_lead_without_graph_or_explicit_record_bibliography": int(
            lead and not graph and not explicit_doi
        ),
    }


def partition(i, authority, report, receipt, reader, explicit_biblio, classify_route):
    require(
        report["format"] == "edgemech-release-accession-coverage/v4-factored-references"
        and report["bindings"] == BINDINGS
        and report["index_lineage"] == receipt["index_lineage"] == LINEAGE
        and receipt["source_producer_sha256"] == report["producer_sha256"] == WRITER
        and receipt["verifier_sha256"] == VERIFIER
        and receipt["index_sha256"] == INDEX
        and receipt["verification"] == "passed"
        and report["partition"] == receipt["partition"] == i
        and (report["first_row"], report["last_row"], report["census_partition_sha256"])
        == (authority["first"], authority["last"], authority["census_partition_sha256"])
        and receipt["counts"] == report["counts"]
        and report["route_counts"] == receipt["route_counts"]
        and report["scientific_review_credit"]
        == receipt["scientific_review_credit"]
        == report["production_credit"]
        == receipt["production_credit"]
        == 0,
        "Partition, source, lineage, or readback binding differs",
    )
    table, bits = reader.shard(i)
    require(digest(bits) == authority["eligibility_bitmap_sha256"], "Eligibility bitmap differs")
    header = reader.census["source"]["header"]
    fields = {name: header.index(name) for name in GRAPH_FIELDS}
    groups = {g: Counter() for g in GROUPS}
    resolutions = Counter()
    flags_cache = {}
    stored = iter(report["bibliographic_provenance"])
    expected_count = authority["counts"]["supported"]
    require(
        len(report["bibliographic_provenance"])
        == receipt["saved_occurrences_replayed"]
        == expected_count,
        "Incomplete supported candidate rows",
    )
    for row in table.to_pylist():
        ordinal = row["row_number"]
        offset = ordinal - authority["first"]
        require(
            0 <= offset <= authority["last"] - authority["first"],
            "Census ordinal outside partition",
        )
        if not bits[offset // 8] & (1 << (offset % 8)):
            continue
        raw = row["source_row"]
        tokens, unsupported = original.endpoints(raw, header)
        if not tokens:
            continue
        observed = next(stored, None)
        sha = digest(raw)
        oid = occurrence_id(
            manifest_sha256=original.RELEASE,
            member="merged-kg_edges.tsv",
            member_sha256=original.MEMBER,
            row_number=ordinal,
            row_sha256=sha,
        )
        direct, rejected = locate(raw, header)
        require(
            observed is not None
            and observed["ordinal"] == ordinal
            and observed["occurrence_id"] == row["occurrence_id"] == oid
            and observed["row_sha256"] == row["row_sha256"] == sha
            and observed["explicit_locators"] == direct
            and observed["unresolved_release_inputs"] == rejected
            and observed["unsupported_strain_endpoint_roles"] == unsupported,
            "Missing, duplicated, or different original identity",
        )
        existing = any(loc["bacdive_id"] in explicit_biblio for loc in direct)
        group = GROUPS[2] if existing else GROUPS[1] if direct else GROUPS[0]
        cell = raw.decode().removesuffix("\n").removesuffix("\r").split("\t")
        graph, _ = references({k: cell[n] for k, n in fields.items()})
        record_doi = field_doi = field_pmid = unique = False
        for (token, roles), route in zip(
            sorted(tokens.items()), observed["accession_routes"], strict=True
        ):
            require(
                (token, roles) == (route["collection_token"], route["endpoint_roles"]),
                "Accession endpoint differs",
            )
            key = route["route_ref"]
            if key not in flags_cache:
                flags_cache[key] = classify_route(key, report["payloads"])
            state, literal, d, p = flags_cache[key]
            require(
                same(route["bibliographic_flags"]["record_context_bibliography"], literal)
                and same(route["bibliographic_flags"]["field_linked_publication"], d or p),
                "Saved bibliographic flags differ",
            )
            resolutions[state] += 1
            unique |= state == "unique_exact_accession"
            record_doi |= literal
            field_doi |= d
            field_pmid |= p
        groups[group].update(
            stats_one(
                record_doi,
                field_doi,
                field_pmid,
                unique,
                any(k.startswith("doi:") for k in graph),
                any(k.startswith("pmid:") for k in graph),
                existing,
            )
        )
    require(
        next(stored, None) is None and resolutions == report["route_counts"],
        "Unverified additional rows or routes",
    )
    counts = sum(groups.values(), Counter())
    original_counts = receipt["counts"]
    pairs = {
        "supported": "eligible_with_supported_accession",
        "unique_accession": "eligible_with_unique_exact_accession",
        "accession_record_context_doi": "eligible_with_record_context_bibliography",
        "field_publication": "eligible_with_field_linked_publication",
    }
    require(
        all(counts[a] == original_counts.get(b, 0) for a, b in pairs.items())
        and groups[GROUPS[0]]["accession_record_or_field_publication"]
        == original_counts.get("additional_distinct_bibliographic_occurrences", 0)
        and sum(groups[g]["accession_record_or_field_publication"] for g in GROUPS[1:])
        == original_counts.get("bibliographic_occurrences_with_explicit_overlap", 0)
        and sum(groups[g]["supported"] for g in GROUPS[1:])
        == authority["counts"]["supported_with_explicit_locator"],
        "Derived group counts do not reconcile",
    )
    return groups


def run(args, parts):
    lines = checked(args.roster, args.roster_sha256).decode().splitlines()
    totals = {g: Counter() for g in GROUPS}
    subreports = []
    with (
        open_lookup(args.census, args.scope, args.catalog, args.catalog_verifier) as reader,
        original.open_index(args.index, INDEX) as index,
    ):
        explicit, route_flags = evidence_reader(reader, index)
        for (i, authority), line in zip(parts.items(), lines, strict=True):
            idx, report_sha, receipt_sha = line.split("\t")
            require(idx == str(i), "Roster selection or ordering differs")
            a, b = filenames(args.reports, i)
            saved = load_artifact_json(checked(a, report_sha))
            receipt = load_artifact_json(checked(b, receipt_sha))
            require(receipt["report_sha256"] == report_sha, "Receipt report hash mismatch")
            groups = partition(i, authority, saved, receipt, reader, explicit, route_flags)
            for g, counts in groups.items():
                totals[g].update(counts)
            subreports.append(
                {
                    "partition": i,
                    "report_sha256": report_sha,
                    "receipt_sha256": receipt_sha,
                    "counts": groups,
                }
            )
    return {
        "phase": args.phase,
        "prefilter_sha256": PREFILTER,
        "roster_sha256": args.roster_sha256,
        "bindings": BINDINGS,
        "partitions": subreports,
        "totals": totals,
        "production_credit": 0,
        "scientific_review_credit": 0,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("inventory", "audit"))
    cli.add_argument("--phase", choices=("canary", "nonoverlap", "overlap", "all"), required=True)
    for name in ("prefilter", "reports", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    for name in ("roster", "census", "scope", "catalog", "catalog-verifier", "index"):
        cli.add_argument("--" + name, type=Path)
    cli.add_argument("--roster-sha256")
    args = cli.parse_args()
    parts = selection(args.prefilter, args.phase)
    if args.mode == "inventory":
        data = roster_bytes(parts, args.reports)
    else:
        if not all(
            (
                args.roster,
                args.roster_sha256,
                args.census,
                args.scope,
                args.catalog,
                args.catalog_verifier,
                args.index,
            )
        ):
            cli.error(
                "Audit requires a separately pinned roster, census, scope, catalogue, verifier and index"
            )
        data = encoded(run(args, parts))
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Persisted aggregate differs")
    print(digest(data))


if __name__ == "__main__":
    main()
