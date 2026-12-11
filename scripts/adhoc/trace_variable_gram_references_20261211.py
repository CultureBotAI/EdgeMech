"""Audit September BacDive variable-Gram source citations, 2026-12-11.

Use frozen release, archived producer/mappings, raw records and the signed-family citation reader.
Write a private, physical-occurrence lookup with immediate versus record-only bibliographic roles.
"""

import argparse
import csv
import gzip
import hashlib
import io
import os
import re
import sqlite3
import stat
import subprocess
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from count_bacdive_gram_oppositions_20261210 import sha
from count_metatraits_accession_endpoints_20261209 import (
    BASE_SHA,
    RELEASE_SHA,
    authenticated_json,
    require,
)
from join_opposed_gram_references_20261210 import (
    CATALOG_SHA,
    load_catalog,
    morphology_fields,
    record_dois,
)
from join_signed_gram_citations_20261210 import canonical
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
SHEET = "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409"
REV = "1408e7099d039026d7611c240938d8e177753406"
CODE = {
    "kg_microbe/transform_utils/bacdive/bacdive.py": "a29ccaf97fad660b51299d53a11b76e0f867ee9b91b8a7cdf5f45c616e7aaa4e",
    "kg_microbe/utils/mapping_file_utils.py": "c96298af2f9edf7f74be5f50a142039e5b9ac98cf54946d1280930feefe2f122",
    "mappings/bacdive_phenotype_routing.tsv": "5bdca4c7c3fb3022ab69bea2ad003c2ce05cfc2bba72d7b7e0067dc5ca331442",
    "mappings/canonical/metpo_alias_mappings.tsv": "15c4aa67644fd0aac233dbc909cda0b8bbfcbc50bb998fc8bf3e06a7b19ace06",
    "kg_microbe/transform_utils/custom_curies.yaml": "5000e55712898d21a4a4c12cec8b1d98a087cf69569827d3135dd9f7c5811696",
}
CONTROL = "d1592e5304c4f8be44f70cbf434de65ba67d5df65a50cf2a332e4640f67b3300"
PILOT = "84eba3addc7b495dfd74281e25a129976e0839fb2cda11a3a42bb306e0869455"
UNION = "86473df72fe3f81ff2aeabc66db03d6aaada4940ff5c0b3915d5dab2510221dc"
TYPED = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
OBJECT = "METPO:1000700"
PRED = "biolink:has_phenotype"
SOURCE = "infores:bacdive"
SELECTOR = f"\t{PRED}\t{OBJECT}\t".encode()


def checked(path, expected):
    content = path.read_bytes()
    require(sha(content) == expected, f"Changed frozen input {path.name}")
    return content


def protected(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(opened.st_mode)
            and stat.S_IMODE(opened.st_mode) == 0o600
            and opened.st_uid == os.getuid(),
            "Expected an owned private control",
        )
        content = stream.read()
        final = path.lstat()
        require(
            os.path.samestat(opened, final)
            and (opened.st_uid, opened.st_mode) == (final.st_uid, final.st_mode),
            "Private control changed",
        )
    return content


def metadata(kg):
    for file, pin in CODE.items():
        data = subprocess.check_output(["git", "-C", str(kg), "show", f"{REV}:{file}"])
        require(sha(data) == pin, "Archived producer code differs")
    data = checked(kg / "data/raw/metpo_sheet.tsv", SHEET)
    rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
    (keyword_parent,) = (row for row in rows if row["ID"] == "METPO:1000870")
    require(
        "General.keywords" in keyword_parent["bacdive keyword synonym"].split("|"),
        "Shared phenotype keyword path differs",
    )
    (child,) = (row for row in rows if row["ID"] == OBJECT)
    (parent,) = (
        row for row in rows if row["label"] == child["parent classes (one strongly preferred)"]
    )
    alias = child["bacdive keyword synonym"]
    require(
        alias == "variable"
        and parent["bacdive keyword synonym"] == "Morphology.cell morphology.gram stain",
        "Archived source routing differs",
    )
    require(
        [r["ID"] for r in rows if alias in r["bacdive keyword synonym"].split("|")] == [OBJECT],
        "Ambiguous keyword alias",
    )
    return alias


def physical(path, pin, only, subjects=None):
    selected = []
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        raw_header = next(stream)
        digest.update(raw_header)
        header = raw_header.decode().rstrip("\r\n").split("\t")
        for number, raw in enumerate(stream, 1):
            digest.update(raw)
            if (only is not None and only != number) or SELECTOR not in raw:
                continue
            fields = dict(zip(header, raw.decode().rstrip("\r\n").split("\t"), strict=True))
            if (fields["primary_knowledge_source"], fields["predicate"], fields["object"]) != (
                SOURCE,
                PRED,
                OBJECT,
            ):
                continue
            require(
                re.fullmatch(r"kgmicrobe\.strain:bacdive_[0-9]+", fields["subject"]),
                "Unrecognized subject route",
            )
            if subjects is None or fields["subject"] in subjects:
                selected.append((number, sha(raw), fields))
    require(digest.hexdigest() == pin, "Physical source changed")
    return selected


def confirm_mask(rows, args, census, scope):
    parts = defaultdict(list)
    for row in rows:
        parts[(row["ordinal"] - 1) // 20000].append(row)
    for i, group in parts.items():
        p, m = census["partitions"][i], scope["partitions"][i]
        require(
            (p["first_row"], p["last_row"], i) == (m["first"], m["last"], m["index"]),
            "Shard bounds differ",
        )
        table = pq.read_table(
            pa.BufferReader(checked(args.census / p["path"], p["sha256"])),
            columns=["row_number", "occurrence_id", "row_sha256", "source_row"],
        )
        bits = zlib.decompress(checked(args.scope / m["file"], m["sha256"]))
        require(sha(bits) == m["bitmap_sha256"], "Eligibility mask differs")
        for row in group:
            offset = row["ordinal"] - p["first_row"]
            require(0 <= offset < table.num_rows, "Invalid ordinal offset")
            native = table.slice(offset, 1).to_pylist()[0]
            require(
                (
                    native["row_number"],
                    native["occurrence_id"],
                    native["row_sha256"],
                    sha(native["source_row"]),
                )
                == (row["ordinal"], row["occurrence_id"], row["row_sha256"], row["row_sha256"]),
                "Different physical original",
            )
            require(
                bits[offset // 8] & (1 << (offset % 8)), "Excluded original in frozen selection"
            )
            row["shard_sha256"] = p["sha256"]


def keyword_owners(general, alias):
    """Replay the bare-keyword loop and the shared General.keywords METPO path for this alias."""
    values = general.get("keywords", "")
    scalar = isinstance(values, str)
    require(scalar or isinstance(values, list), "Unmeasured keyword representation")
    matches = []
    for index, value in enumerate([values] if scalar else values):
        require(isinstance(value, str), "Nonstring keyword in producer's direct iteration")
        routes = []
        # The direct loop iterates its operand. On a scalar it iterates individual
        # characters, which cannot match this multi-character frozen alias.
        if not scalar and value.lower().replace(" ", "_").replace("-", "_") == alias:
            routes.append("direct_keyword_map")
        # The routed sporulation parent also reads General.keywords. Its extraction
        # strips each leaf and its bare alias lookup is case-sensitive.
        if value.strip() == alias:
            routes.append("shared_metpo_keyword_path")
        if routes:
            matches.append(("" if scalar else f"/{index}", value, routes))
    extent = "missing" if "keywords" not in general else "scalar" if scalar else "list"
    return matches, dict(
        layout=extent,
        source_value_sha256=sha(canonical(values)) if "keywords" in general else None,
        directly_mapped_fields=sum("direct_keyword_map" in r for _, _, r in matches),
        shared_path_fields=sum("shared_metpo_keyword_path" in r for _, _, r in matches),
    )


def traced_record(record, index, mentions, alias):
    def normalize(value):
        return value.strip() if isinstance(value, str) else None

    groups, other = morphology_fields(record, index, mentions, "gram stain", [alias], normalize)
    fields = groups[alias]
    general = record["General"]
    keyword_matches, keyword_audit = keyword_owners(general, alias)
    for suffix, value, routes in keyword_matches:
        # Reuse the record-local resolver while retaining General as the native owner.
        proxy = {
            "Reference": record.get("Reference"),
            "Morphology": {"cell morphology": {"keyword": value}},
        }
        if "@ref" in general:
            proxy["Morphology"]["cell morphology"]["@ref"] = general["@ref"]
        matched, _ = morphology_fields(proxy, index, mentions, "keyword", [alias], lambda _: alias)
        (item,) = matched[alias]
        item["field_pointer"] = f"/{index}/General/keywords" + suffix
        item["generator_routes"] = routes
        item["reference_field"] = f"/{index}/General/@ref" if "@ref" in general else None
        fields.append(item)
    collections = record.get("External links", {})
    accession = collections.get("culture collection no.") if isinstance(collections, dict) else None
    return dict(
        raw_index=index,
        bacdive_id=general["BacDive-ID"],
        candidate_fields=fields,
        general_keyword_audit=keyword_audit,
        other_gram_field_count=len(other),
        record_doi_mentions=mentions,
        catalogue_accession=accession,
        catalogue_accession_scope="record identifier context",
    )


def field_identifiers(records):
    if len(records) != 1:
        return {
            "field_extent": "record_missing_or_ambiguous",
            "doi_possible": [],
            "doi_common": [],
            "pmid_possible": [],
            "pmid_common": [],
        }
    fields = records[0]["candidate_fields"]
    doi_sets, pmid_sets = [], []
    for field in fields:
        dois, pmids = set(), set()
        for binding in field["bindings"]:
            if binding["resolution"] != "unique":
                continue
            (item,) = binding["items"]
            dois.update(d["normalized_doi"] for d in item["doi_mentions"])
            value = item["pubmed"]
            for v in value if isinstance(value, list) else [value]:
                if type(v) in (str, int) and str(v).strip().isascii() and str(v).strip().isdigit():
                    pmids.add(str(v).strip())
        doi_sets.append(dois)
        pmid_sets.append(pmids)
    return dict(
        field_extent=(
            "no_raw_field"
            if not fields
            else "single_field"
            if len(fields) == 1
            else "multiple_fields"
        ),
        doi_possible=sorted(set().union(*doi_sets)),
        doi_common=sorted(set.intersection(*doi_sets)) if fields else [],
        pmid_possible=sorted(set().union(*pmid_sets)),
        pmid_common=sorted(set.intersection(*pmid_sets)) if fields else [],
    )


def run(args, n, census, scope, base, alias):
    release = physical(args.kg / "data/merged/20260929/merged-kg_edges.tsv", RELEASE_SHA, n)
    subjects = {f["subject"] for _, _, f in release}
    producer = defaultdict(list)
    for line, h, f in physical(
        args.kg / "data/transformed/bacdive/edges.tsv", PRODUCER, None, subjects
    ):
        producer[f["subject"]].append((line + 1, h, f))
    rows = []
    for ordinal, h, f in release:
        strain = int(f["subject"].split("_")[-1])
        require(
            f["publications"] == f"https://bacdive.dsmz.de/strain/{strain}",
            "Different publication route",
        )
        proof = []
        for line, ph, pf in producer[f["subject"]]:
            require(all(f.get(c) == v for c, v in pf.items()), "Producer fields differ")
            proof.append([line, ph])
        require(len(proof) == 1, "Producer identity is ambiguous or missing")
        ident = occurrence_id(
            manifest_sha256=base["release_manifest_sha256"],
            member="merged-kg_edges.tsv",
            member_sha256=RELEASE_SHA,
            row_number=ordinal,
            row_sha256=h,
        )
        rows.append(
            dict(
                ordinal=ordinal,
                occurrence_id=ident,
                row_sha256=h,
                bacdive_id=strain,
                producer_rows=proof,
                release_publications=f["publications"],
            )
        )
    confirm_mask(rows, args, census, scope)
    strains = {r["bacdive_id"] for r in rows}
    records = defaultdict(list)
    with closing(sqlite3.connect(":memory:")) as db:
        load_catalog(db, args.b / "doi-full.sqlite", CATALOG_SHA)
        db.row_factory = sqlite3.Row
        for index, raw in iter_records(args.kg / "data/raw/bacdive_strains.json"):
            strain = raw["General"]["BacDive-ID"]
            if strain in strains:
                records[strain].append(traced_record(raw, index, record_dois(db, index), alias))
        for strain in strains:
            locs = db.execute(
                "SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index",
                (strain,),
            )
            require(
                [r["raw_index"] for r in records[strain]] == [r[0] for r in locs],
                "Different raw record owners",
            )
    for row in rows:
        row["source_records"] = records[row["bacdive_id"]]
        row.update(field_identifiers(row["source_records"]))
    require(
        len(rows) == len({r["ordinal"] for r in rows}) == len({r["occurrence_id"] for r in rows}),
        "Duplicate original",
    )
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "b", "scope", "census", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--control-ordinal", type=int, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    old = protected(args.verified_pilot) if args.verified_pilot else None
    if old is not None:
        require(sha(old) == PILOT, "Saved original control fingerprint differs")
    alias = metadata(args.kg)
    base = authenticated_json(args.b / "eligible-joint-citation-full-bound.json", BASE_SHA)
    require(
        base["by_source"][SOURCE]["excluded"] == 0 and base["scope_manifest_sha256"] == SCOPE,
        "Prior primary-source eligibility differs",
    )
    census = authenticated_json(args.census / "census-manifest.json", CENSUS)
    scope = authenticated_json(args.scope / "selected-scope-manifest.json", SCOPE)
    prior = authenticated_json(
        args.b / "bacdive-eleven-family-source-union-20261211/corrected/full.json", UNION
    )
    roster = set(
        gzip.decompress(
            checked(args.b / "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz", TYPED)
        )
        .decode()
        .splitlines()
    )

    def report(rows):
        sets = {
            key: sorted({v for row in rows for v in row[key]})
            for key in ("doi_possible", "doi_common", "pmid_possible", "pmid_common")
        }
        require(set(sets["doi_possible"]) <= roster, "Field key outside the literal roster")
        return dict(
            rows=rows,
            field_extent=Counter(r["field_extent"] for r in rows),
            counts={k: sum(bool(r[k]) for r in rows) for k in sets},
            distinct=sets,
            distinct_strains=len({r["bacdive_id"] for r in rows}),
            possible_dois_outside_eleven=sorted(set(sets["doi_possible"]) - prior["keys"].keys()),
            inputs=dict(
                raw=RAW_SHA,
                catalog=CATALOG_SHA,
                producer=PRODUCER,
                release_member=RELEASE_SHA,
                release_manifest=base["release_manifest_sha256"],
                scope=SCOPE,
                census=CENSUS,
                eligibility_summary=BASE_SHA,
                previous=UNION,
                typed_roster=TYPED,
                sheet=SHEET,
                archived=CODE,
            ),
            new_assessments=0,
        )

    one = run(args, args.control_ordinal, census, scope, base, alias)
    (row,) = one
    identity = "|".join(str(row[k]) for k in ("ordinal", "occurrence_id", "row_sha256"))
    require(
        sha(identity.encode()) == CONTROL
        and row["source_records"]
        and row["source_records"][0]["candidate_fields"],
        "Pilot source identity differs",
    )
    content = gzip.compress(canonical(report(one)), mtime=0)
    if old is not None:
        require(old == content, "Persisted original control differs")
        full = run(args, None, census, scope, base, alias)
        require(
            [r for r in full if r["ordinal"] == row["ordinal"]] == one,
            "Full result differs from pilot",
        )
        content = gzip.compress(canonical(report(full)), mtime=0)
    save_once(args.out, content)
    require(protected(args.out) == content, "Persisted output differs")
    print(sha(content))


if __name__ == "__main__":
    main()
