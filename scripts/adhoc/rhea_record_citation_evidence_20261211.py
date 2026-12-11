"""Validate citation owners in a pinned Rhea RDF excerpt and a public case receipt (2026-12-11).

Used by the manifest-driven census appender. Returns source roles and reader extent.
"""

import gzip
import json
import re
from pathlib import Path

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import digest, encoded, triple

SCHEMA = "rhea-record-census-append/v1"


def case_identity(final, task, *, compact=False):
    case = final["case"]
    source = case["source_owner_public_readback"]
    identity = case["identity"]
    ident = triple({**identity, "ordinal": case["ordinal"]})
    exit_code = case["outer"]["exit_code"]
    require(
        final["visibility"] == "PUBLIC"
        and all(
            type(value) is int
            for value in (final["task"], source["task"], task, source["original"])
        )
        and final["task"] == source["task"] == task
        and type(case["ordinal"]) is int
        and (
            set(identity) == {"occurrence_id", "row_sha256"}
            if compact
            else str(case["ordinal"]) == identity["row_number"] and identity["physical_sha"] == ident[2]
        )
        and case["ordinal"] == source["original"] == ident[0]
        and case["status"] == "SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_LIMITS"
        and source["disposition"] == "PASS_BOUNDED_COMPLETED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and source["independent_runtime_receipt"]["sha256"] == case["runtime_independent"]["sha256"]
        and type(exit_code) is int
        and exit_code == 0,
        "Public case identity or final completion differs",
    )
    return ident


def reaction_pmids(fragment, reaction):
    owner = None
    pmids = []
    for line in fragment.decode().splitlines():
        line = line.strip()
        if line.startswith("<rdf:Description"):
            node = re.fullmatch(r'<rdf:Description rdf:about="([^"]+)">', line)
            require(node is not None, "Unexpected RDF description")
            owner = node[1]
        elif line == "</rdf:Description>":
            owner = None
        elif line.startswith("<rh:citation"):
            citation = re.fullmatch(
                r'<rh:citation rdf:resource="http://rdf\.ncbi\.nlm\.nih\.gov/pubmed/([1-9][0-9]*)"/>',
                line,
            )
            require(
                citation is not None and owner == "http://rdf.rhea-db.org/" + reaction,
                "Citation belongs to another RDF node or has unexpected form",
            )
            pmids.append(citation[1])
    require(pmids and len(set(pmids)) == len(pmids), "Missing or repeated reaction PMID")
    return pmids


def bibliography_pairs(rows):
    """Require both identifiers on the same raw bibliography item."""
    items = {}
    for row in rows:
        path = row["path"]
        require(
            type(path) is list
            and len(path) in (4, 5)
            and type(path[0]) is int
            and path[0] >= 0
            and path[1:3] == ["External links", "literature"]
            and (len(path) == 4 or type(path[3]) is int and path[3] >= 0)
            and path[-1] in ("DOI", "Pubmed-ID"),
            "Expected a native bibliography path",
        )
        item = items.setdefault(tuple(path[:-1]), {})
        require(path[-1] not in item, "Duplicate bibliography identifier")
        item[path[-1]] = row["value"]
    require(
        all(item.keys() == {"DOI", "Pubmed-ID"} for item in items.values()),
        "PMID and DOI do not share an item",
    )
    return [
        {"item_path": list(path), "pmid": item["Pubmed-ID"], "doi": item["DOI"]}
        for path, item in items.items()
    ]


def product_evidence(staged, read, pmids):
    def json_lines(data):
        return [json.loads(line) for line in data.splitlines()]

    comparison = json.loads(staged("native_comparison", "NATIVE-CITATION-COMPARISON.json"))
    bib = bibliography_pairs(
        json_lines(staged("same_item_bibliography", "BACDIVE-BIBLIOGRAPHY.jsonl"))
    )
    staged_med = json_lines(staged("staged_med", "EPMC-IDENTIFIERS.jsonl"))
    later_med = []
    for key in ("additional_med_one", "additional_med_two"):
        response = json.loads(read(key))
        (item,) = response["resultList"]["result"]
        require(
            type(response["hitCount"]) is int and response["hitCount"] == 1,
            "Expected one retained MED item",
        )
        later_med.append(item)
    rows = json.loads(read("metadata_join"))
    pairs = {(r["pmid"], r["doi"]) for r in rows}
    direct = {(r["pmid"], r["doi"]) for r in bib}
    med = staged_med + later_med
    require(
        len(pmids) == len(rows) == len(med) == len(pairs)
        and set(pmids) == {p for p, _ in pairs}
        and all(item["source"] == "MED" for item in med)
        and pairs == {(r["id"], r["doi"]) for r in med}
        and direct == {(r["id"], r["doi"]) for r in staged_med}
        and sorted(pmids) == comparison["pmids"]
        and comparison["other_citation_values"] == []
        and sorted({doi for _, doi in direct}) == comparison["same_item_exact_dois"],
        "Native, staged and later bibliographic identities differ",
    )
    roster_data = read("typed_doi_roster")
    require(
        digest(roster_data) == "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0",
        "Wrong frozen typed DOI roster",
    )
    roster = set(gzip.decompress(roster_data).decode().splitlines())
    matched = {doi for _, doi in pairs if doi in roster}
    require(
        len(roster) == 84671 and matched == {doi for _, doi in direct},
        "Exact roster overlap differs from saved bibliography items",
    )
    return rows, {"matches": sorted(matched), "frozen_literal_keys": len(roster)}, bib


def check_reading_extent(extent, content_access, pointer_count):
    observed = [extent["native_citation_pointers"], extent["article_or_abstract_contents_read"]]
    require(
        encoded(observed) == encoded([pointer_count, 0]) and content_access is False,
        "Actual publication reading or pointer count differs",
    )


def staged_reader(attestation, read):
    inputs = {row["file"]: row for row in attestation["positive_inputs"]}
    require(len(inputs) == len(attestation["positive_inputs"]), "Repeated staged filename")
    require(
        all(type(row["bytes"]) is int and row["bytes"] >= 0 for row in inputs.values()),
        "Staged byte count must be a nonnegative integer",
    )

    def staged(key, name):
        data = read(key)
        require(
            inputs[name]["sha256"] == digest(data) and inputs[name]["bytes"] == len(data),
            "Staged source differs from independent public pins",
        )
        return data

    return staged


def rhea_evidence(final, report, read, *, product_bibliography=False):
    case = final["case"]
    attestation = case["source_owner_public_readback"]
    staged = staged_reader(attestation, read)
    raw = staged("release_line", "RELEASE-ROW.tsv")
    (release,) = read_tsv(staged("release_header", "RELEASE-HEADER.tsv") + raw)
    subject = release["subject"]
    match = re.fullmatch(r"RHEA:([1-9][0-9]*)", subject)
    producer = staged("producer_line", "PRODUCER-ROW.tsv").decode().rstrip("\r\n").split("\t")
    require(
        match is not None
        and release["primary_knowledge_source"] == "infores:rhea"
        and release["publications"] == ""
        and len(producer) == 11
        and producer == raw.decode().rstrip("\r\n").split("\t")[:11]
        and report["record_resolution"] == "no_explicit_locator"
        and report["release_locators"]
        == report["unresolved_release_inputs"]
        == report["strains"]
        == [],
        "Release, headerless producer prefix or ordinary BacDive locator differs",
    )
    reaction = match[1]
    directions = []
    for version in ("142",) if product_bibliography else ("141", "142"):
        (direction,) = read_tsv(staged("direction_" + version, f"RHEA-{version}-DIRECTION.tsv"))
        require(direction["RHEA_ID_LR"] == reaction, "Native forward direction differs")
        directions.append(direction)
        label = "PRODUCT" if product_bibliography else "RELATION"
        line = staged("relation_" + version, f"RHEA-{version}-{label}.tsv").decode().strip()
        coordinate, native = line.split(":", 1)
        identifier, vocabulary, relation, target_vocab, target = native.split("\t")
        require(
            coordinate.isdecimal()
            and identifier == reaction
            and f"{vocabulary.upper()}:{relation}" == release["relation"]
            and f"{target_vocab.upper()}:{target}" == release["object"],
            "Native relation row differs",
        )
    require(all(d == directions[0] for d in directions), "Masters or directions differ")
    pmids = reaction_pmids(staged("native_rdf", "RHEA-142-RDF-FRAGMENT.txt"), reaction)
    registration = final["source321_registration"]
    if product_bibliography:
        rows, counts, bibliography = product_evidence(staged, read, pmids)
        require(
            registration["status"] == "THREE_REGISTRATIONS_AND_SAME_OWNER_READBACKS_COMPLETE"
            and encoded(attestation["actual_source_access"]["indexed_identifier_pairs"])
            == encoded(len(bibliography)),
            "Public bibliography extent or registration differs",
        )
        registration_keys = (
            "rhea_product_med_join",
            "variable_gram119",
            "library_availability0600",
        )
    else:
        table = json.loads(read("metadata_join"))
        rows, counts = table["rows"], table["counts"]
        dois = [row["normalized_doi"] for row in rows]
        require(
            table["rhea"] == subject
            and [row["pmid"] for row in rows] == pmids
            and all(row["normalized_doi"] == row["reported_doi"].lower() for row in rows)
            and len(set(dois)) == len(pmids)
            and table["new_article_reads"] == 0,
            "Reaction citations disagree with retained bibliographic table",
        )
        require(
            registration["status"] == "TWO_REGISTRATIONS_AND_SAME_OWNER_READBACKS_COMPLETE"
            and registration["rhea_nine_pmids"]["counts"]
            == {"reaction_pmids": len(pmids), "distinct_doi_keys": len(set(dois))},
            "Public bibliographic registration differs",
        )
        registration_keys = ("rhea_nine_pmids", "catalogue503")
    for key in registration_keys:
        for kind in ("registration", "owner_readback"):
            receipt = registration[key][kind]
            require(
                encoded(receipt) == encoded(final["public_receipts"][Path(receipt["path"]).name]),
                "Public registration/readback locator differs",
            )
    extent = attestation["actual_source_access"]
    check_reading_extent(extent, case["actual_reader_extent"]["publication_content_access"], len(pmids))
    evidence = dict(
        native_citation_owner=subject,
        citation_property="rh:citation",
        rdf_version="142",
        master_id=directions[0]["RHEA_ID_MASTER"],
        article_metadata=rows,
        release_publications=release["publications"],
        direct_article_dois=[],
        m1_roster_comparison=counts,
        historical_producer_scope="Headerless 11-position row; matched release prefix.",
    )
    if product_bibliography:
        evidence["separate_bacdive_bibliography"] = bibliography
    else:
        evidence["m1_bibliographic_table_article_reads"] = table["new_article_reads"]
    return (
        evidence,
        registration,
        {"m5_assessor": case["actual_reader_extent"], "m5_independent_source_check": extent},
    )
