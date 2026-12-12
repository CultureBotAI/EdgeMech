"""Look up bibliographic leads for one frozen EdgeMech release occurrence (2026-12-09).

Read an authenticated census shard, the selected eligibility bit, the BacDive
catalogue and its original verifier receipt. Output identifiers and provenance
only. The reusable reader keeps one verified shard and one read-only catalogue
snapshot for the lifetime of a reviewer session.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sqlite3
import zlib
from bisect import bisect_left
from collections import defaultdict
from contextlib import closing, contextmanager
from copy import deepcopy
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bridge_release_bacdive_locators_20261209 import ENDPOINT, PUBLICATION, ROLES
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once
from summarize_bacdive_locator_join_20261209 import CATALOG, CATALOG_READBACK, MEMBER, RAW, RELEASE

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
RULE = "exclude_all_exact_admitted_ontology_tuples"
V10_ITEM_SHA256 = "5108d4a3421db84a5a0667f6aad07f4e05b47465bf0917d3210586b34736c085"
V10_PORTABLE_SHA256 = "c2d534781dd2c93cd33e6bda79d2dab2240400555da65a2dd420c08fcce7c421"
PATTERNS = {role: re.compile(PUBLICATION if role == "publications" else ENDPOINT) for role in ROLES}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Unexpected SHA-256 for {path.name}")
    return data


def load_v10_items(path):
    """Index the 1,827 PMID-only and three numbered-title items by native record."""
    by_record = defaultdict(list)
    data = path.read_bytes()
    pin = digest(data)
    if pin == V10_ITEM_SHA256:
        stream = gzip.open(io.BytesIO(data), "rt", encoding="utf-8", newline="")
    elif pin == V10_PORTABLE_SHA256:
        stream = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", newline="")
    else:
        raise ValueError(f"Unexpected SHA-256 for {path.name}")
    with stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["route"] in ("reference_doi", "bibliography_doi"):
                continue
            record = "/" + row["item_pointer"].split("/")[1]
            by_record[int(row["bacdive_id"]), record].append({
                "item_pointer": row["item_pointer"],
                "role": row["route"],
                "native_pmid_fields": json.loads(row["native_pmid_fields"] or "{}"),
                "attributed_pmid": row["attributed_pmid"] or None,
                "attributed_doi": row["doi"] or None,
                "reference_id": row["reference_id"] or None,
            })
    return pin, by_record


def locate(raw, header):
    fields = raw.decode().removesuffix("\n").removesuffix("\r").split("\t")
    if len(fields) != len(header):
        raise ValueError("Malformed frozen release row")
    found, rejected = [], []
    for role in ROLES:
        field = fields[header.index(role)]
        tokens = field.split("|") if role == "publications" else (field,)
        for i, token in enumerate(tokens):
            if "bacdive" not in token.lower():
                continue
            match = PATTERNS[role].fullmatch(token.strip(" ") if role == "publications" else token)
            address = dict(release_field=role, token_index=i)
            # The frozen bridge admits only positive signed 64-bit IDs.
            if match and len(match[1]) <= 19 and int(match[1]) < 2**63:
                found.append(dict(**address, bacdive_id=int(match[1])))
            else:
                rejected.append(dict(**address, disposition="unrecognized_bacdive_locator"))
    return found, rejected


def record_citations(db, index, malformed):
    occurrences = []
    for ptr, role, literal, key, start, end, ref_ptr, ref_id in db.execute(
        "SELECT pointer, role, raw_token, normalized_doi, start_char, end_char, reference_pointer, reference_id "
        "FROM doi_occurrences WHERE record_index=? ORDER BY pointer, start_char, end_char, raw_token", (index,)
    ):
        item = dict(pointer=ptr, role=role, character_span=[start, end],
                    reference_pointer=ref_ptr, reference_id=ref_id)
        if role == "text_candidate":
            # Report untyped literal text only when the same identifier also
            # exists in a typed DOI field. The other frozen candidate is a ratio.
            typed = db.execute("SELECT 1 FROM doi_occurrences WHERE normalized_doi=? AND role IN "
                               "('record_doi','reference_doi','bibliography_doi') LIMIT 1", (key,)).fetchone()
            item["also_in_typed_doi_field"] = typed is not None
            if typed:
                item.update(raw_doi=literal, normalized_doi=key)
            else:
                item["unverified_token_sha256"] = digest(literal.encode())
        elif role in ("record_doi", "reference_doi", "bibliography_doi"):
            item.update(raw_doi=literal, normalized_doi=key)
        else:
            raise ValueError("Unknown DOI provenance role")
        occurrences.append(item)
    entries = [dict(pointer=p, reference_id=k, contains_literal_doi=bool(has_doi))
               for p, k, has_doi in db.execute(
                   "SELECT pointer,reference_id,has_doi FROM reference_entries WHERE record_index=? "
                   "ORDER BY pointer", (index,))]
    links = [dict(owner_pointer=owner, ref_pointer=ptr, reference_id=k)
             for owner, ptr, k in db.execute(
                 "SELECT owner_pointer,ref_pointer,reference_id FROM field_reference_links "
                 "WHERE record_index=? ORDER BY ref_pointer,owner_pointer,reference_id", (index,))]
    return dict(record_pointer=f"/{index}", doi_occurrences=occurrences,
                doi_related_reference_entries=entries, record_internal_field_reference_links=links,
                malformed_source_doi_leads=deepcopy(malformed))


def strain_records(db, locators, malformed):
    strains = []
    for strain in sorted({item["bacdive_id"] for item in locators}):
        indices = [row[0] for row in db.execute(
            "SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index", (strain,))]
        status = ("missing_raw_record" if not indices else
                  "unique_raw_record" if len(indices) == 1 else "multiple_raw_records")
        records = [record_citations(db, i, malformed.get((i, strain), [])) for i in indices]
        strains.append(dict(bacdive_id=strain, resolution=status, records=records))
    hits = sum(bool(s["records"]) for s in strains)
    if not strains:
        state = "no_explicit_locator"
    elif not hits:
        state = "no_raw_record"
    elif hits != len(strains):
        state = "mixed_found_and_missing_ids"
    else:
        state = "all_ids_have_raw_records"
    return state, strains


class ReleaseLookup:
    def __init__(self, census_directory, scope_directory, census, scope, db, malformed, v10_items=None):
        self.census_directory = census_directory
        self.scope_directory = scope_directory
        self.census = census
        self.scope = scope
        self.db = db
        self.malformed = malformed
        self.v10_items = v10_items
        self.ends = [p["last_row"] for p in census["partitions"]]
        self.cached = None

    def shard(self, i):
        if self.cached is None or self.cached[0] != i:
            part, bitmap = self.census["partitions"][i], self.scope["partitions"][i]
            if (part["first_row"], part["last_row"], i) != (bitmap["first"], bitmap["last"], bitmap["index"]):
                raise ValueError("Census and scope partition bounds disagree")
            data = checked(self.census_directory / part["path"], part["sha256"])
            table = pq.read_table(pa.BufferReader(data), columns=["row_number", "occurrence_id", "row_sha256", "source_row"])
            bits = zlib.decompress(checked(self.scope_directory / bitmap["file"], bitmap["sha256"]))
            if (len(table) != part["rows"] or len(bits) != (len(table) + 7) // 8
                    or digest(bits) != bitmap["bitmap_sha256"]):
                raise ValueError("Census or eligibility shard differs from pinned descriptor")
            self.cached = i, table, bits
        return self.cached[1:]

    def lookup(self, ordinal, expected_id=None):
        if type(ordinal) is not int or not 1 <= ordinal <= self.ends[-1]:
            raise ValueError("One-based ordinal outside the frozen release")
        i = bisect_left(self.ends, ordinal)
        part = self.census["partitions"][i]
        table, bits = self.shard(i)
        offset = ordinal - part["first_row"]
        row = table.slice(offset, 1).to_pylist()[0]
        raw = row["source_row"]
        row_sha = digest(raw)
        oid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                            row_number=ordinal, row_sha256=row_sha)
        if ((row["row_number"], row["row_sha256"], row["occurrence_id"]) != (ordinal, row_sha, oid)
                or (expected_id is not None and expected_id != oid)):
            raise ValueError("Release occurrence ID or row binding mismatch")
        locators, unresolved = locate(raw, self.census["source"]["header"])
        resolution, strains = strain_records(self.db, locators, self.malformed)
        eligible = bool(bits[offset // 8] & (1 << (offset % 8)))
        report = dict(ordinal=ordinal, occurrence_id=oid, row_sha256=row_sha, census_partition_sha256=part["sha256"],
                    release_manifest_sha256=RELEASE, edge_member_sha256=MEMBER, census_manifest_sha256=CENSUS,
                    scope_manifest_sha256=SCOPE, scope_disposition="eligible" if eligible else "excluded_ontology_tuple",
                    catalog_sha256=CATALOG, raw_bacdive_sha256=RAW, catalog_verifier_sha256=CATALOG_READBACK,
                    release_locators=locators, unresolved_release_inputs=unresolved, record_resolution=resolution,
                    strains=strains, evidence_extent="record_level_citation_leads", scientific_review_credit=0)
        if self.v10_items is not None:
            pin, by_record = self.v10_items
            report["v10_item_index_sha256"] = pin
            if eligible:
                for strain in strains:
                    for record in strain["records"]:
                        key = (strain["bacdive_id"], record["record_pointer"])
                        record["v10_citation_items"] = deepcopy(by_record.get(key, []))
        return report


@contextmanager
def open_lookup(census_directory, scope_directory, catalog, verifier_receipt, *, v10_items=None):
    census = json.loads(checked(census_directory / "census-manifest.json", CENSUS))
    scope = json.loads(checked(scope_directory / "selected-scope-manifest.json", SCOPE))
    proof = json.loads(checked(verifier_receipt, CATALOG_READBACK))
    if (scope["phase"] != "full" or scope["rule"] != RULE or scope["release_manifest_sha256"] != RELEASE
            or scope["edge_member_sha256"] != MEMBER or census["source"]["manifest_sha256"] != RELEASE
            or census["source"]["edge_member_sha256"] != MEMBER or proof["verification"] != "passed"
            or (proof["phase"], proof["catalog_sha256"], proof["raw_sha256"]) != ("full", CATALOG, RAW)):
        raise ValueError("Inconsistent scope, census or catalogue verification")
    exceptions = defaultdict(list)
    for item in proof["malformed_doi_fields"]:
        # The two externally attributed leads come verbatim from the independently
        # pinned verifier, not string repair. Each keeps its raw pointer and PMID.
        exceptions[item["record_index"], item["bacdive_id"]].append({
            key: item[key] for key in ("pointer", "role", "start_char", "raw_value", "disposition", "source_pmid",
                                       "source_reference_id", "source_reference_pointer", "same_id_reference_pointers",
                                       "field_reference_links", "attributed_doi", "attribution_url", "attribution_status")})
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(catalog, CATALOG))
        db.execute("PRAGMA query_only=ON")
        positions = load_v10_items(v10_items) if v10_items is not None else None
        yield ReleaseLookup(census_directory, scope_directory, census, scope, db, exceptions, positions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("census", "scope", "catalog", "verifier-receipt", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--ordinal", type=int, required=True)
    parser.add_argument("--occurrence-id")
    parser.add_argument("--v10-items", type=Path, help="Include the frozen v10 PMID-only and numbered-title items")
    args = parser.parse_args()
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt, v10_items=args.v10_items) as reader:
        report = reader.lookup(args.ordinal, args.occurrence_id)
    data = (json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Persisted occurrence lookup differs")
    print(digest(data), report["ordinal"], report["scope_disposition"], report["record_resolution"])
