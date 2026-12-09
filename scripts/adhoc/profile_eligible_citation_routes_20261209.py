"""Count citation routes for the eligible September release (EdgeMech review, 2026-12-09).

Read the original edge member and released scope bitmaps. Publish aggregate
counts by source without exposing assertions, paper excerpts or field values.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from intersect_bacdive_review_scope_20261209 import DOI_BITS, checked, verified_coverage
from prepare_bacdive_citation_20261208 import save_once

from edgemech import evidence_campaign, literature_probe

REFERENCE_FIELDS = ("publications", "source_citation", "prego_evidence", "prego_evidence_url")
PARSER_SHA = "a8390a3b407a71927dba6316b197afcd0fe98fc3de581d94e13a2b5d670f91e2"
NORMALIZER_SHA = "cfd4d1839b90a66af234e1aa774782eefb6f899cf6244857517dc34e5ee94ea3"
FIELDS = (*REFERENCE_FIELDS, "source_citation_base64", "primary_knowledge_source", "value_encoding")
ROUTES = ("doi_only", "pmid_only", "doi_and_pmid", "other_reference_text", "no_reference_text")
CROSS = ("graph_only", "record_only", "both", "neither")


def verify_extractor():
    extractor = evidence_campaign.references
    normalizer = evidence_campaign.identifier
    if (extractor.__globals__ is not vars(evidence_campaign)
            or normalizer is not literature_probe.identifier
            or normalizer.__globals__ is not vars(literature_probe)
            or evidence_campaign.REFERENCE_FIELDS != REFERENCE_FIELDS):
        raise ValueError("Unexpected citation extractor, normalizer or fields")
    checked(Path(extractor.__code__.co_filename), PARSER_SHA)
    checked(Path(normalizer.__code__.co_filename), NORMALIZER_SHA)


def classify(fields):
    if not any(fields[name] for name in (*REFERENCE_FIELDS, "source_citation_base64")):
        return "no_reference_text", {}, []
    found, warnings = evidence_campaign.references(fields)
    doi = any(key.startswith("doi:") for key in found)
    pmid = any(key.startswith("pmid:") for key in found)
    route = {
        (True, True): "doi_and_pmid", (True, False): "doi_only",
        (False, True): "pmid_only", (False, False): "other_reference_text",
    }[doi, pmid]
    return route, found, warnings


def profile(release_dir, scope_dir, bridge, catalog, gross, partition):
    verify_extractor()
    mask, flags, summary = verified_coverage(scope_dir, bridge, catalog, gross, partition)
    release_sha = summary["release_manifest_sha256"]
    member_sha = summary["edge_member_sha256"]
    release = json.loads(checked(release_dir / "manifest.json", release_sha))
    member = "merged-kg_edges.tsv"
    if release["members"][member]["sha256"] != member_sha:
        raise ValueError("Scope and graph release differ")
    first, last = summary["first_row"], summary["last_row"]
    raw_bibliography = flags & (DOI_BITS["reference_doi"] | DOI_BITS["bibliography_doi"])
    grouped = defaultdict(Counter)
    crossed = defaultdict(Counter)
    source_keys = defaultdict(set)
    warnings_by_source = defaultdict(Counter)
    excluded = Counter()
    source_digest = hashlib.sha256()
    all_rows = 0
    with (release_dir / member).open("rb") as stream:
        header = stream.readline()
        source_digest.update(header)
        columns = header.rstrip(b"\r\n").decode("utf-8").split("\t")
        positions = [columns.index(k) for k in FIELDS]
        source_position = columns.index("primary_knowledge_source")
        for all_rows, raw in enumerate(stream, 1):
            source_digest.update(raw)
            if not first <= all_rows <= last:
                continue
            cells = raw.rstrip(b"\r\n").split(b"\t")
            if len(cells) != len(columns):
                raise ValueError("Unexpected original column count")
            source = cells[source_position].decode("utf-8")
            offset = all_rows - first
            if not mask[offset]:
                excluded[source] += 1
                continue
            fields = {name: cells[pos].decode("utf-8") for name, pos in zip(FIELDS, positions, strict=True)}
            route, identifiers, warnings = classify(fields)
            grouped[source][route] += 1
            if raw_bibliography[offset]:
                cross = "both" if identifiers else "record_only"
            else:
                cross = "graph_only" if identifiers else "neither"
            crossed[source][cross] += 1
            source_keys[source].update(identifiers)
            warnings_by_source[source].update(warnings)
        if all_rows != release["members"][member]["rows"] or source_digest.hexdigest() != member_sha:
            raise ValueError("Original release row count or digest differs")
    by_source = {}
    totals = Counter()
    overlap = Counter(dict.fromkeys(CROSS, 0))
    union = set()
    for source in sorted(grouped.keys() | excluded.keys()):
        counts = {k: grouped[source][k] for k in ROUTES}
        totals.update(counts)
        overlap.update(crossed[source])
        keys = source_keys[source]
        union.update(keys)
        by_source[source] = {
            "eligible": sum(counts.values()), "excluded": excluded[source], "routes": counts,
            "overlap": {k: crossed[source][k] for k in CROSS},
            "distinct_doi_candidates": sum(key.startswith("doi:") for key in keys),
            "distinct_pmid_candidates": sum(key.startswith("pmid:") for key in keys),
            "parser_warnings_by_occurrence": dict(warnings_by_source[source]),
        }
    yes, no = sum(totals.values()), sum(excluded.values())
    expected = summary["graph_occurrences"]
    if ((yes, no) != (expected["eligible"]["input_rows"], expected["excluded"]["input_rows"])
            or sum(overlap.values()) != yes
            or overlap["both"] + overlap["record_only"] != expected["eligible"]["any_bibliographic_locator"]
            or overlap["both"] + overlap["graph_only"] != sum(totals[k] for k in ROUTES[:3])):
        raise ValueError("Source dispositions do not exhaust the selected scope")
    return {
        "phase": "full" if partition is None else "single_partition", "partition": partition,
        "release_manifest_sha256": release_sha, "edge_member_sha256": member_sha,
        "scope_manifest_sha256": summary["scope_manifest_sha256"], "eligible": yes, "excluded": no,
        "catalog_sha256": summary["catalog_sha256"], "bridge_sha256": summary["bridge_sha256"],
        "gross_join_sha256": summary["gross_join_sha256"], "overlap": dict(overlap),
        "routes": dict(totals), "by_source": by_source,
        "distinct_doi_candidates": sum(key.startswith("doi:") for key in union),
        "distinct_pmid_candidates": sum(key.startswith("pmid:") for key in union),
        "parser_sha256": PARSER_SHA, "normalizer_sha256": NORMALIZER_SHA,
        "scientific_review_credit": 0,
        "interpretation": "Recognition in release citation fields by the EdgeMech citation parser; identifiers may "
                          "refer to datasets. External record bibliographies and paper support are assessed separately.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("release", "scope", "bridge", "catalog", "gross", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--partition", type=int, help="Select one complete zero-based scope partition")
    args = parser.parse_args()
    result = profile(args.release, args.scope, args.bridge, args.catalog, args.gross, args.partition)
    data = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    save_once(args.output, data)
    if args.output.read_bytes() != data:
        raise ValueError("Aggregate output readback differs")
    print(result["phase"], result["eligible"], result["excluded"], hashlib.sha256(data).hexdigest())
