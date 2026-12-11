"""Trace one LPSN nucleotide catalogue accession or the eligible September family, 2026-12-11.

Read only existing physical rows, the pinned producer and raw-cache identifier metadata.
Keep the field's citation extent separate from publications attached to the taxon record.
"""

import argparse
import gzip
import json
import os
import re
import stat
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.compute as pc
from bacdive_private_report_20261210 import publish
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import CENSUS, SCOPE, ReleaseLookup, checked, digest
from read_bacdive_lpsn_strain_sources_20261211 import ROSTER
from summarize_bacdive_locator_join_20261209 import MEMBER, RELEASE
from trace_bacdive_lpsn_strain_sources_20261211 import AFTER, BEFORE

PRODUCER = "a632b41cd360b31e2104496d249ba872426e27b406c79e528823a620f85ad339"
READER = "6d53ba17f545d42a90dc6bcb815076e83fa0906d865e87865fc78e4005b0ef80"
ORDINARY = "9b1a78c38882f97118238f19935b82cf3366285024bd319be83de036d1597634"
PILOT = "d371f6b0633658db42e6090a986b3c631a33c6b991339bdc1f5fc2a50d244cd4"
MATCH = b"\tbiolink:close_match\tINSDC:"
BIBLIOGRAPHY = ("publication_doi", "publication_pmid", "ijsem_list_doi", "ijsem_list_pmid")
OWNER_FIELDS = {"database", "identifier", "kind"}
READER_REV = "1408e7099:kg_microbe/transform_utils/lpsn_api/lpsn_api.py"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def check_pilot(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        first = os.fstat(stream.fileno())
        require(stat.S_ISREG(first.st_mode) and stat.S_IMODE(first.st_mode) == 0o600
                and first.st_uid == os.getuid(), "Expected an owned private control")
        data = stream.read()
        end = path.lstat()
        require(os.path.samestat(first, end) and (first.st_uid, first.st_mode) == (end.st_uid, end.st_mode)
                and digest(data) == PILOT, "Saved control differs")


def source_record(raw, rid):
    require(str(raw["id"]) == rid, "Archived native taxon ID differs")
    evidence = {k: raw[k] for k in BIBLIOGRAPHY if raw.get(k)}
    entries = defaultdict(list)
    for n, item in enumerate(raw.get("molecules") or []):
        if not isinstance(item, dict) or not str(item.get("database") or "").strip().lower().startswith("insdc"):
            continue
        identifier = str(item.get("identifier") or "").strip()
        if identifier:
            extra = sorted(set(item) - OWNER_FIELDS)
            entries[identifier].append(dict(pointer=f"/molecules/{n}/identifier", extra_fields=extra,
                item_citation_extent="additional_fields_unassessed" if extra else "no_citation_field"))
    return evidence, entries


def physical(reader, control=None):
    output = []
    excluded = 0
    header = reader.census["source"]["header"]
    for i, part in enumerate(reader.census["partitions"]):
        if control is not None and not part["first_row"] <= control <= part["last_row"]:
            continue
        table, bits = reader.shard(i)
        if control is not None:
            table = table.slice(control - part["first_row"], 1)
        raw = table["source_row"]
        selected = table.filter(pc.and_(pc.starts_with(raw, b"lpsn:"), pc.match_substring(raw, MATCH)))
        for r in selected.to_pylist():
            raw = r["source_row"]
            f = dict(zip(header, raw.rstrip(b"\r\n").decode().split("\t"), strict=True))
            if not (f["primary_knowledge_source"] == "infores:lpsn" and f["predicate"] == "biolink:close_match"
                    and f["subject"].startswith("lpsn:") and f["object"].startswith("INSDC:")):
                continue
            n, h = r["row_number"], digest(raw)
            oid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                                row_number=n, row_sha256=h)
            require((h, oid) == (r["row_sha256"], r["occurrence_id"]), "Physical release identity differs")
            offset = n - part["first_row"]
            if not (bits[offset // 8] & 1 << (offset % 8)):
                excluded += 1
                continue
            output.append((dict(ordinal=n, occurrence_id=oid, row_sha256=h, shard_sha256=part["sha256"],
                               source_id=f["subject"][5:], accession=f["object"][6:],
                               release_publications=f["publications"]), f))
    return output, excluded


def compare(args, reader, before, after, producer, roster, selected):
    rows, excluded = physical(reader, selected)
    require(len(rows) == len({row["ordinal"] for row, _ in rows}) == len({row["occurrence_id"] for row, _ in rows}),
            "Repeated physical occurrence")
    keys = {(r["source_id"], r["accession"]) for r, _ in rows}
    matches = defaultdict(list)
    material = producer.splitlines(keepends=True)
    header = material[0].decode().rstrip("\r\n").split("\t")
    for line, raw in enumerate(material[1:], 2):
        if not raw.startswith(b"lpsn:") or MATCH not in raw:
            continue
        f = dict(zip(header, raw.rstrip(b"\r\n").decode().split("\t"), strict=True))
        key = f["subject"].removeprefix("lpsn:"), f["object"].removeprefix("INSDC:")
        if key in keys and f["primary_knowledge_source"] == "infores:lpsn" and f["predicate"] == "biolink:close_match":
            matches[key].append((line, digest(raw), f))
    records = {}
    owners = {}
    for rid in sorted({r["source_id"] for r, _ in rows}):
        require(rid.isascii() and rid.isdecimal(), "Invalid LPSN record ID")
        path = f"lpsn/api_cache/{rid}.json"
        a, b = before.get(path), after.get(path)
        extent = "missing_cache_guard" if not a or not b else "conflicting_cache_guards" if a != b else "verified"
        context, entries, pin = {}, {}, None
        if extent == "verified":
            pin = a["sha256"]
            context, entries = source_record(json.loads(checked(args.raw / path, pin)), rid)
        owners[rid] = entries
        records[rid] = dict(cache=path, cache_sha256=pin, extent=extent, taxon_record_fields=context)
    states = Counter()
    producer_counts = Counter()
    biblio = {k: set() for k in BIBLIOGRAPHY}
    original_counts = Counter()
    out = []
    for row, fields in rows:
        rid, acc = row["source_id"], row["accession"]
        hits = owners[rid].get(acc, [])
        matching = [(n,h) for n,h,f in matches[rid, acc] if all(fields.get(col) == val for col,val in f.items())]
        require(len(matching) == len(matches[rid, acc]), "Historical producer metadata differs")
        row.update(producer_rows=matching, source_fields=hits)
        state = records[rid]["extent"]
        if state == "verified":
            state = "missing_native_field" if not hits else "unique_field" if len(hits) == 1 else "multiple_fields"
        row["source_status"] = state
        states[state] += 1
        producer_counts[len(matching)] += 1
        for name, value in records[rid]["taxon_record_fields"].items():
            require(isinstance(value, (str, int)), "Unrecognized bibliography value")
            original_counts[name] += 1
            biblio[name].add(str(value).strip().lower())
        out.append(row)
    return dict(rows=out, records=records, eligible_originals=len(out), excluded_ontology=excluded,
                distinct_accessions=len({r["accession"] for r in out}), distinct_taxa=len(records),
                source_status=states, producer_matches=producer_counts, record_context_originals=original_counts,
                release_publication_originals=sum(bool(r["release_publications"]) for r in out),
                owners_with_unassessed_fields=sum(bool(f["extra_fields"]) for r in out for f in r["source_fields"]),
                record_context_keys={k:dict(distinct_literals=len(values),
                    noncanonical_doi_literals=sorted(v for v in values if not re.fullmatch(r"10\.[0-9]{4,9}/\S+",v)),
                    frozen_bacdive_literals=len(values & roster)) if k.endswith("_doi") else dict(distinct_literals=len(values))
                    for k,values in biblio.items()}, scientific_assessments_added=0,
                source_scope="Identifier metadata only. Top-level publication and list fields belong to the taxon record.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "raw", "archive", "producer", "kg", "ordinary", "roster", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    phase = cli.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    if args.verified_pilot:
        check_pilot(args.verified_pilot)
    ordinary = json.loads(checked(args.ordinary, ORDINARY))
    require(ordinary["scope_disposition"] == "eligible", "Unexpected control scope")
    source = subprocess.check_output(["git","-C",str(args.kg),"show",READER_REV])
    require(digest(source) == READER, "Archived source decoder differs")
    reader = ReleaseLookup(args.census, args.scope, json.loads(checked(args.census / "census-manifest.json", CENSUS)),
            json.loads(checked(args.scope / "selected-scope-manifest.json", SCOPE)), None, {})
    before = json.loads(checked(args.archive / "raw-before.json", BEFORE))["caches_or_derived"]
    after = json.loads(checked(args.archive / "raw-after.json", AFTER))["caches_or_derived"]
    producer = checked(args.producer, PRODUCER)
    roster = set(gzip.decompress(checked(args.roster, ROSTER)).decode().splitlines())
    def run(n):
        result = compare(args, reader, before, after, producer, roster, n)
        result["input_pins"] = dict(census=CENSUS, scope=SCOPE, release=RELEASE, release_member=MEMBER,
                                    raw_before=BEFORE, raw_after=AFTER, archival_reader=READER,
                                    historical_producer=PRODUCER, ordinary_control=ORDINARY, typed_bacdive_roster=ROSTER)
        return result
    one = run(ordinary["ordinal"])
    row, = one["rows"]
    require((row["occurrence_id"],row["row_sha256"]) == (ordinary["occurrence_id"],ordinary["row_sha256"])
            and row["source_status"] == "unique_field" and len(row["producer_rows"]) == 1, "Control differs")
    content = gzip.compress(encoded(one), mtime=0)
    if args.verified_pilot:
        confirm_saved_pilot(args.verified_pilot, content)
        full = run(None)
        require([r for r in full["rows"] if r["ordinal"] == row["ordinal"]] == [row]
                and full["records"][row["source_id"]] == one["records"][row["source_id"]], "Pilot/full discrepancy")
        content = gzip.compress(encoded(full), mtime=0)
    publish(args.out, content)
    print(digest(content))


if __name__ == "__main__":
    main()
