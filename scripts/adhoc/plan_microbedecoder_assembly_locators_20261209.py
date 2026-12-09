"""Count source-ID candidates for the September taxon-to-versioned-assembly route.

EdgeMech, 2026-12-09. Read the authenticated TSV, scope bitmaps and source CSV.
The standalone canary identifies its verified row. The full plan reports counts.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import zlib
from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from pathlib import Path

from check_microbedecoder_assembly_bacdive_20261209 import BACDIVE_ID, CSV_SHA, ORDINAL
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import SCOPE, checked, locate
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from summarize_bacdive_locator_join_20261209 import MEMBER, RELEASE, RELEASE_ROWS

from edgemech.evidence_campaign import references

POLICY = "51c802a0650833d92d43707fd3705f1bba8d7b90f1e2a9a34b68b9562acab044"
ASSEMBLY = re.compile(r"ncbi\.assembly:(GC[AF]_[0-9]+\.[0-9]+)")
RECORD = re.compile(rf"sha256:{CSV_SHA}#record=([1-9][0-9]*)")
FR12_ORDINAL = 16788016
NRRL_ORDINAL = 7702178
K24_ORDINAL = 16880055
CANARY_SOURCES = {
    ORDINAL: (10902, str(BACDIVE_ID)),
    FR12_ORDINAL: (1084, "411"),
    NRRL_ORDINAL: (339, "13192"),
    K24_ORDINAL: (16674, "167350"),
}


def add_plan_selection(parser):
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument(
        "--canary-ordinal", type=int, choices=tuple(CANARY_SOURCES), default=ORDINAL
    )


def source_fields(path):
    data = checked(path, CSV_SHA)
    fields = {}
    with io.TextIOWrapper(
        io.BytesIO(data), encoding="utf-8", errors="surrogateescape", newline=""
    ) as stream:
        for num, row in enumerate(csv.DictReader(stream), 1):
            fields[num] = row["LPSN_ID"], row["GTDB_ID"], row["BacDive_ID"], row["Strain"]
    return fields


def direct_token(cell, accession):
    # GTDB records mark NCBI references as RS_ or GB_. Only admit the matching namespace/version.
    prefix = "RS_" if accession.startswith("GCF_") else "GB_"
    return bool({s.strip() for s in cell.split(",")} & {accession, prefix + accession})


def id_disposition(cell):
    if cell in ("", "NA"):
        return "empty_bacdive_id"
    if re.fullmatch(r"[1-9][0-9]*", cell) is None:
        return "non_single_decimal_bacdive_id"
    return "single_decimal_bacdive_id"


def plan(args, *, on_candidate=None, include_canary_binding=False):
    canary_ordinal = getattr(args, "canary_ordinal", ORDINAL)
    observed = None
    source = source_fields(args.microbedecoder)
    policy = json.loads(checked(args.join_policy, POLICY))
    if policy["source_sha256"] != CSV_SHA or policy["source_records"] != len(source):
        raise ValueError("BacDive join policy is for another native snapshot")
    holds = {
        (r["ordinal"], r["bacdive_id"])
        for r in policy["decisions"]
        if r["disposition"] == "quarantine_contradicted_record_join"
    }
    manifest = json.loads(checked(args.scope / "selected-scope-manifest.json", SCOPE))
    if (
        manifest["release_manifest_sha256"],
        manifest["edge_member_sha256"],
        manifest["occurrences"],
    ) != (RELEASE, MEMBER, RELEASE_ROWS):
        raise ValueError("Unexpected release scope")
    parts = manifest["partitions"]
    ends = [p["last"] for p in parts]

    @lru_cache(maxsize=1)
    def bitmap(i):
        p = parts[i]
        bits = zlib.decompress(checked(args.scope / p["file"], p["sha256"]))
        if (
            p["index"] != i
            or digest(bits) != p["bitmap_sha256"]
            or len(bits) != (p["last"] - p["first"] + 8) // 8
        ):
            raise ValueError("Eligibility bitmap differs")
        return bits

    counts = Counter()
    dispositions = Counter()
    candidates = set()
    rows = set()
    with args.edges.open("rb") as handle:
        header = handle.readline()
        hasher = hashlib.sha256(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        for ordinal, raw in enumerate(handle, 1):
            hasher.update(raw)
            if args.phase == "canary" and ordinal != canary_ordinal:
                continue
            if not raw.startswith(b"lpsn:") or b"\tbiolink:close_match\tncbi.assembly:" not in raw:
                continue
            edge = dict(zip(columns, raw.decode().rstrip("\r\n").split("\t"), strict=True))
            assembly = ASSEMBLY.fullmatch(edge["object"])
            if (
                not assembly
                or edge["predicate"] != "biolink:close_match"
                or not re.fullmatch(r"lpsn:[1-9][0-9]*", edge["subject"])
                or edge["primary_knowledge_source"] != "infores:microbedecoder"
            ):
                continue
            counts["matching_release_rows"] += 1
            part = bisect_left(ends, ordinal)
            offset = ordinal - parts[part]["first"]
            if not bitmap(part)[offset // 8] & (1 << (offset % 8)):
                counts["excluded_ontology"] += 1
                continue
            counts["eligible"] += 1
            record = RECORD.fullmatch(edge["source_record"])
            n = int(record[1]) if record else None
            if n not in source:
                dispositions["no_exact_native_row"] += 1
                continue
            lpsn, gtdb, cell, strain = source[n]
            if "lpsn:" + lpsn != edge["subject"] or not direct_token(gtdb, assembly[1]):
                dispositions["taxon_or_assembly_literal_not_exact"] += 1
                continue
            state = id_disposition(cell)
            if state == "single_decimal_bacdive_id" and (n, cell) in holds:
                state = "held_by_retained_join_policy"
            dispositions[state] += 1
            if state != "single_decimal_bacdive_id":
                continue
            candidates.add(cell)
            rows.add(n)
            graph, warnings = references(edge)
            direct, unparsed = locate(raw, columns)
            if graph or warnings or direct or unparsed:
                counts["single_id_with_prior_graph_or_locator_signal"] += 1
            if on_candidate is not None:
                on_candidate(ordinal, raw, n, lpsn, assembly[1], int(cell), strain)
            if args.phase == "canary" and (n, cell) != CANARY_SOURCES[canary_ordinal]:
                raise ValueError("Single real canary differs")
            if args.phase == "canary" and include_canary_binding:
                row_hash = digest(raw)
                observed = {
                    "ordinal": ordinal,
                    "row_sha256": row_hash,
                    "release_manifest_sha256": RELEASE,
                    "occurrence_id": occurrence_id(
                        manifest_sha256=RELEASE,
                        member="merged-kg_edges.tsv",
                        member_sha256=MEMBER,
                        row_number=ordinal,
                        row_sha256=row_hash,
                    ),
                    "source_record": edge["source_record"],
                    "native_row": n,
                    "reported_bacdive_id": int(cell),
                    "lpsn": edge["subject"],
                    "assembly": edge["object"],
                }
    if (ordinal, hasher.hexdigest()) != (RELEASE_ROWS, MEMBER):
        raise ValueError("Original release member differs")
    if sum(dispositions.values()) != counts["eligible"] or (
        args.phase == "canary" and len(candidates) != 1
    ):
        raise ValueError("Inconsistent candidate counts")
    result = dict(
        phase=args.phase,
        original_edge_member_sha256=MEMBER,
        selected_scope_sha256=SCOPE,
        native_csv_sha256=CSV_SHA,
        later_quarantine_policy_sha256=POLICY,
        native_rows=len(source),
        counts=dict(counts),
        eligible_dispositions=dict(dispositions),
        candidate_distinct_native_rows=len(rows),
        candidate_distinct_bacdive_ids=len(candidates),
        role="source-row BacDive IDs pending verification of each raw strain and assembly",
        papers_examined=0,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )
    if observed is not None:
        result["observed_occurrence"] = observed
    return result


def argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("scope", "edges", "microbedecoder", "join-policy", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    add_plan_selection(parser)
    return parser


if __name__ == "__main__":
    args = argument_parser().parse_args()
    data = encoded(plan(args, include_canary_binding=True))
    save_once(args.out, data)
    if args.out.is_symlink() or args.out.read_bytes() != data or args.out.stat().st_mode & 0o077:
        raise ValueError("Private persisted plan differs")
    print(digest(data), args.phase)
