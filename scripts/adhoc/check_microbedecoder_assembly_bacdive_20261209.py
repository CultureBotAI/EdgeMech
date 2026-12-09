"""Check one September assembly occurrence against its native CSV and BacDive bibliography.

EdgeMech citation coverage, 2026-12-09. Inputs are the original census/scope,
raw files and verified DOI catalogue. Output is a private bibliographic receipt.
"""

import argparse
import csv
import io
import json
import re
from bisect import bisect_left
from itertools import islice
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from measure_release_accession_coverage_20261209 import endpoints
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records

from edgemech.evidence_campaign import references

ORDINAL = 8_143_194
CSV_SHA = "0c6ff730a108720a5d6972400f2bccf2eca8621713b62736abdf5df0fb188c95"
SOURCE_RECORD = f"sha256:{CSV_SHA}#record=10902"
GTDB_TOKEN = "RS_GCF_027571405.1"
BACDIVE_ID = 168903
RECORD_INDEX = 91996
RAW_ASSEMBLY = "GCF_027571405.1"
NCBI_REPORT_SHA = "f479cd2d08e73ea5aba5f93efb8ac7644dd2e12dd6af2c3e8e33a34e875fae42"
NCBI_FTP_SHA = "a77310952344de9681932b657cce878205ba3941d599d8382057393f82c64b3e"


def csv_identity(path):
    # Match the producer's one-based logical records and RFC-style quoted newlines.
    data = checked(path, CSV_SHA)
    reader = csv.DictReader(
        io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="surrogateescape", newline="")
    )
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("Duplicate MicrobeDecoder header")
    row = next(islice(reader, 10901, 10902))
    if (
        None in row
        or row["LPSN_ID"] != "12054"
        or row["BacDive_ID"] != str(BACDIVE_ID)
        or row["GTDB_ID"] != GTDB_TOKEN
    ):
        raise ValueError("Source record identity changed")
    return {k: row[k] for k in ("LPSN_ID", "Genus", "Species", "Strain", "GTDB_ID", "BacDive_ID")}


def raw_pointer(raw, index, pointer):
    tokens = pointer.split("/")
    if tokens[:2] != ["", str(index)]:
        raise ValueError("DOI source pointer outside the chosen record")
    value = raw
    for token in tokens[2:]:
        token = token.replace("~1", "/").replace("~0", "~")
        value = value[int(token)] if isinstance(value, list) else value[token]
    return value


def typed_mentions(db, raw, index=RECORD_INDEX):
    entries = []
    query = (
        "SELECT pointer,role,raw_token,normalized_doi,start_char,end_char,reference_pointer,reference_id "
        "FROM doi_occurrences WHERE record_index=? AND role IN "
        "('record_doi','reference_doi','bibliography_doi') ORDER BY pointer,start_char"
    )
    for ptr, role, token, key, start, end, ref, ref_id in db.execute(query, (index,)):
        if raw_pointer(raw, index, ptr)[start:end] != token:
            raise ValueError("DOI substring differs from original BacDive JSON")
        entry = raw_pointer(raw, index, ref) if ref else {}
        if ref and str(entry["@id"]) != ref_id:
            raise ValueError("Reference ID differs from source")
        entries.append(
            dict(
                pointer=ptr,
                role=role,
                literal=token,
                normalized_doi=key,
                span=[start, end],
                reference_pointer=ref,
                reference_id=ref_id,
                reference_title=entry.get("title"),
            )
        )
    return entries


def exact_assembly_pointers(data, path, accession=RAW_ASSEMBLY):
    if isinstance(data, dict):
        for key, child in data.items():
            yield from exact_assembly_pointers(
                child, path + "/" + key.replace("~", "~0").replace("/", "~1"), accession
            )
    elif isinstance(data, list):
        for i, child in enumerate(data):
            yield from exact_assembly_pointers(child, path + "/" + str(i), accession)
    elif isinstance(data, str) and accession in re.findall(
        r"(?<![A-Za-z0-9_])GC[AF]_[0-9]+\.[0-9]+(?![A-Za-z0-9_.])", data
    ):
        yield path


def assembly_designation(report, ftp):
    native = json.loads(checked(report, NCBI_REPORT_SHA))["reports"]
    (entry,) = native
    strain = entry["organism"]["infraspecific_names"]["strain"]
    paired = entry["paired_accession"]
    lines = checked(ftp, NCBI_FTP_SHA).decode().splitlines()
    if (
        entry["accession"] != RAW_ASSEMBLY
        or paired != "GCA_027571405.1"
        or strain != "OBBP"
        or lines[2].strip() != "# Infraspecific name:  strain=" + strain
        or lines[17].strip() != "# GenBank assembly accession: " + paired
        or lines[18].strip() != "# RefSeq assembly accession: " + RAW_ASSEMBLY
    ):
        raise ValueError("Two NCBI assembly records do not corroborate the selected strain")
    return strain


def compare_identity(source, raw, assembly_strain):
    tax = raw.get("Name and taxonomic classification", {})
    external = raw.get("External links", {})
    if not isinstance(external, dict) or not isinstance(tax, dict):
        raise ValueError("Unexpected identity field structure for this canary")
    deposits = [
        s.strip() for s in external.get("culture collection no.", "").split(",") if s.strip()
    ]
    designations = [s.strip() for s in source["Strain"].split(";") if s.strip()]
    designation = tax.get("strain designation")
    raw_tokens = (
        [] if not isinstance(designation, str) else [s.strip() for s in designation.split(",")]
    )
    assembly_paths = sorted(
        exact_assembly_pointers(
            raw.get("Sequence information"), f"/{RECORD_INDEX}/Sequence information"
        )
    )
    shared_deposits = sorted(set(deposits).intersection(designations))
    if (
        assembly_strain not in designations
        or assembly_strain not in raw_tokens
        or not shared_deposits
    ):
        raise ValueError(
            "Assembly-specific designation or source-to-BacDive deposit corroboration is missing"
        )
    return dict(
        raw_species=tax.get("species"),
        source_species=source["Genus"] + " " + source["Species"],
        raw_deposits=deposits,
        exact_shared_deposits=shared_deposits,
        raw_designation=designation,
        exact_shared_designation_tokens=sorted(set(designations).intersection(raw_tokens)),
        assembly_strain=assembly_strain,
        ncbi_api_report_sha256=NCBI_REPORT_SHA,
        ncbi_api_strain_pointer="/reports/0/organism/infraspecific_names/strain",
        ncbi_assembly_report_sha256=NCBI_FTP_SHA,
        ncbi_report_strain_line=3,
        ncbi_report_accession_lines=[18, 19],
        exact_assembly_in_raw_sequence_information=assembly_paths,
    )


def run(args):
    source = csv_identity(args.microbedecoder)
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        result = reader.lookup(ORDINAL)
        i = bisect_left(reader.ends, ORDINAL)
        shard, _ = reader.shard(i)
        row = shard.slice(ORDINAL - reader.census["partitions"][i]["first_row"], 1).to_pylist()[0]
        header = reader.census["source"]["header"]
        fields = dict(
            zip(header, row["source_row"].decode().rstrip("\r\n").split("\t"), strict=True)
        )
        identifiers, warnings = references(fields)
        tokens, unsupported = endpoints(row["source_row"], header)
        if (
            [
                fields[k]
                for k in (
                    "subject",
                    "predicate",
                    "object",
                    "primary_knowledge_source",
                    "source_record",
                )
            ]
            != [
                "lpsn:12054",
                "biolink:close_match",
                "ncbi.assembly:" + RAW_ASSEMBLY,
                "infores:microbedecoder",
                SOURCE_RECORD,
            ]
            or result["scope_disposition"] != "eligible"
            or result["release_locators"]
            or result["unresolved_release_inputs"]
            or identifiers
            or warnings
            or tokens
            or unsupported
        ):
            raise ValueError("Unexpected release identity or prior locator route")
        if reader.db.execute(
            "SELECT record_index FROM records WHERE bacdive_id=?", (BACDIVE_ID,)
        ).fetchall() != [(RECORD_INDEX,)]:
            raise ValueError("BacDive source mapping is missing, different or ambiguous")
        raw = None
        # Exhaust the maintained iterator: it verifies the complete download digest at EOF.
        for index, record in iter_records(args.raw_bacdive):
            if index == RECORD_INDEX:
                raw = record
        if raw is None or raw["General"]["BacDive-ID"] != BACDIVE_ID:
            raise ValueError("BacDive raw strain differs")
        mentions = typed_mentions(reader.db, raw)
        identity = compare_identity(
            source, raw, assembly_designation(args.ncbi_report, args.ncbi_ftp)
        )
    return dict(
        release=result,
        source_record=SOURCE_RECORD,
        source_identity=source,
        bacdive_record_index=RECORD_INDEX,
        identity=identity,
        doi_mentions=mentions,
        prior_routes=dict(
            graph_identifiers=identifiers,
            explicit_locators=result["release_locators"],
            accession_endpoints=tokens,
            unsupported_strain_endpoints=unsupported,
        ),
        evidence_extent="Source-row strain bibliography; the NCBI assembly designation independently matches this strain",
        paper_support_assessed=False,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "raw-bacdive",
        "microbedecoder",
        "ncbi-report",
        "ncbi-ftp",
        "output",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    data = encoded(run(args))
    save_once(args.output, data)
    if (
        args.output.is_symlink()
        or args.output.read_bytes() != data
        or args.output.stat().st_mode & 0o077
    ):
        raise ValueError("Private persisted canary differs")
    print(digest(data), ORDINAL)
