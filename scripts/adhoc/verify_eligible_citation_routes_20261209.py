"""Independently count citation routes in the frozen eligible census, 2026-12-09.

Join each eligible release ordinal to the catalogue using the original locator and
census occurrence IDs. A separate scanner recognizes the graph fields specified
by the frozen evidence_campaign.references contract. Emit only aggregate counts.
"""

import argparse
import base64
import hashlib
import json
import re
import sqlite3
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from prepare_bacdive_citation_20261208 import save_once

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
BRIDGE = "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b"
CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
DOI = re.compile(r'\b10\.[0-9]{4,9}/[^\s<>"|\\]+', re.I)
PMID = re.compile(r"(?:\bPMID\s*:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)([1-9][0-9]*)", re.I)
FIELDS = ("publications", "source_citation", "prego_evidence", "prego_evidence_url")
ROUTES = ("no_reference_text", "other_reference_text", "doi_only", "pmid_only", "doi_and_pmid")
CROSS = ("neither", "record_only", "graph_only", "both")
COMPARE = ("phase", "partition", "eligible", "excluded", "by_source", "overlap", "routes",
           "distinct_doi_candidates", "distinct_pmid_candidates", "catalog_sha256", "bridge_sha256",
           "scope_manifest_sha256", "scientific_review_credit")


def checked(path, sha):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"Unexpected SHA-256 for {path.name}")
    return data


def classify(texts, encoded, source, encoding, keys, warnings):
    if not encoded and not any(texts):
        return 0
    flags = set()
    if encoded:
        try:
            decoded = base64.b64decode(encoded, validate=True)
            if source in {b"infores:microbedecoder-literature", b"infores:bergey-manual"} and encoding == b"backslash":
                decoded = (decoded.decode("utf-8", errors="replace").replace("\\", "\\\\").replace("\t", "\\t")
                           .replace("\r", "\\r").replace("\n", "\\n")).encode()
            else:
                decoded.decode("utf-8")
            if decoded != texts[1]:
                flags.add("citation_base64_plaintext_mismatch")
        except (ValueError, UnicodeError):
            flags.add("invalid_citation_base64")
    doi = pmid = False
    for value in texts:
        if not value:
            continue
        text = value.decode()
        if b"10." in value:
            for found in DOI.finditer(text):
                candidate = found.group().rstrip(";,.")
                for left, right in zip("([{", ")]}", strict=True):
                    while candidate.endswith(right) and candidate.count(right) > candidate.count(left):
                        candidate = candidate[:-1]
                if "@" in candidate or not candidate.split("/", 1)[1]:
                    flags.add("invalid_identifier_candidate")
                else:
                    keys.add("doi:" + candidate.lower())
                    doi = True
        for found in PMID.finditer(text):
            keys.add("pmid:" + found.group(1))
            pmid = True
    warnings.update(flags)
    return 4 if doi and pmid else 3 if pmid else 2 if doi else 1


def audit(census_dir, scope_dir, bridge, catalog, partition):
    census = json.loads(checked(census_dir / "census-manifest.json", CENSUS))
    scope = json.loads(checked(scope_dir / "selected-scope-manifest.json", SCOPE))
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(catalog, CATALOG))
        records = pa.array([r[0] for r in db.execute("""
            SELECT DISTINCT r.bacdive_id FROM records r JOIN doi_occurrences d USING(record_index)
            WHERE d.role IN ('reference_doi','bibliography_doi')""")], type=pa.int64())
    loc = pq.ParquetFile(pa.BufferReader(checked(bridge, BRIDGE)))
    ends = np.array([part["last_row"] for part in census["partitions"]])
    groups = defaultdict(list)
    ordinal_column = loc.schema_arrow.get_field_index("row_number")
    for group in range(loc.num_row_groups):
        stats = loc.metadata.row_group(group).column(ordinal_column).statistics
        for i in range(ends.searchsorted(stats.min), ends.searchsorted(stats.max) + 1):
            groups[i].append(group)
    stats = defaultdict(lambda: (Counter(), Counter(), set(), Counter()))
    excluded = Counter()
    header = census["source"]["header"]
    cols = [header.index(k) for k in (*FIELDS, "source_citation_base64", "primary_knowledge_source", "value_encoding")]
    if partition is not None and not 0 <= partition < len(ends):
        raise ValueError("Unexpected partition")
    for i in range(len(ends)) if partition is None else [partition]:
        part, mask = census["partitions"][i], scope["partitions"][i]
        first, last = part["first_row"], part["last_row"]
        if (mask["index"], mask["first"], mask["last"]) != (i, first, last):
            raise ValueError("Scope and census bounds differ")
        data = pq.read_table(pa.BufferReader(checked(census_dir / part["path"], part["sha256"])),
                             columns=["occurrence_id", "row_number", "source_row"])
        if not np.array_equal(data["row_number"].to_numpy(), np.arange(first, last + 1)):
            raise ValueError("Census ordinal gap")
        raw_mask = zlib.decompress(checked(scope_dir / mask["file"], mask["sha256"]))
        if hashlib.sha256(raw_mask).hexdigest() != mask["bitmap_sha256"]:
            raise ValueError("Scope bitmap differs")
        eligible = np.unpackbits(np.frombuffer(raw_mask, dtype=np.uint8), bitorder="little")[:len(data)]
        if len(eligible) != len(data) or int(eligible.sum()) != mask["eligible"]:
            raise ValueError("Eligibility count differs")
        record = np.zeros(len(data), dtype=bool)
        for group in groups[i]:
            hits = loc.read_row_group(group, columns=["row_number", "occurrence_id", "bacdive_id"])
            ordinal = hits["row_number"].to_numpy()
            hits = hits.filter((ordinal >= first) & (ordinal <= last))
            indices = hits["row_number"].to_numpy() - first
            if len(hits) and not pc.all(pc.equal(hits["occurrence_id"], pc.take(data["occurrence_id"], indices))).as_py():
                raise ValueError("Bridge occurrence identity differs from census")
            record[indices[pc.is_in(hits["bacdive_id"], value_set=records).to_numpy()]] = True
        for offset, row in enumerate(data["source_row"].to_pylist()):
            fields = row.rstrip(b"\r\n").split(b"\t")
            if len(fields) != len(header):
                raise ValueError("Unexpected original TSV field count")
            source = fields[cols[5]]
            if not eligible[offset]:
                excluded[source] += 1
                continue
            routes, cross, keys, warnings = stats[source]
            route = classify([fields[k] for k in cols[:4]], fields[cols[4]], source, fields[cols[6]], keys, warnings)
            routes[ROUTES[route]] += 1
            cross[CROSS[2 * (route > 1) + int(record[offset])]] += 1
    all_routes, all_cross, all_keys, by_source = Counter(), Counter(), set(), {}
    for source in sorted(stats.keys() | excluded.keys()):
        routes, cross, keys, warnings = stats[source]
        all_routes.update(routes)
        all_cross.update(cross)
        all_keys.update(keys)
        by_source[source.decode()] = dict(eligible=sum(routes.values()), excluded=excluded[source],
            routes={k: routes[k] for k in ROUTES}, overlap={k: cross[k] for k in CROSS},
            distinct_doi_candidates=sum(k.startswith("doi:") for k in keys),
            distinct_pmid_candidates=sum(k.startswith("pmid:") for k in keys), parser_warnings_by_occurrence=dict(warnings))
    return dict(phase="full" if partition is None else "single_partition", partition=partition,
                eligible=sum(all_routes.values()), excluded=sum(excluded.values()),
                routes={k: all_routes[k] for k in ROUTES}, overlap={k: all_cross[k] for k in CROSS},
                by_source=by_source, distinct_doi_candidates=sum(k.startswith("doi:") for k in all_keys),
                distinct_pmid_candidates=sum(k.startswith("pmid:") for k in all_keys),
                census_sha256=CENSUS, scope_manifest_sha256=SCOPE, bridge_sha256=BRIDGE, catalog_sha256=CATALOG,
                scientific_review_credit=0)


def compare(measured, published):
    for field in COMPARE:
        if json.dumps(measured[field], sort_keys=True) != json.dumps(published[field], sort_keys=True):
            raise ValueError(f"Published report differs from census replay on {field}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "bridge", "catalog", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--partition", type=int)
    parser.add_argument("--compare", type=Path, help="Require agreement with a separately written route profile")
    args = parser.parse_args()
    result = audit(args.census, args.scope, args.bridge, args.catalog, args.partition)
    if args.compare:
        compare(result, json.loads(args.compare.read_bytes()))
    data = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.output, data)
    checked(args.output, hashlib.sha256(data).hexdigest())
    print(hashlib.sha256(data).hexdigest(), result["eligible"], result["overlap"])
