"""Task197 follow-up, 2026-12-12. Aggregate bibliographic source coverage for one residual family.

Inputs are the September release, both candidate producer members, stored catalogue
item schema, selected bitmap and dated census/maps. Only source counts and a prior
single-original control are emitted. Run --pilot and verify its bytes before --full.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import zlib
from collections import Counter
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import pinned
from count_mediadive_bacdive_compiler_positions_20261212 import (
    MANIFEST,
    MEMBER,
    MEMBER_PIN,
    RESIDUAL,
    SCOPE,
)
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import require

CONTROL = 7853
PILOT_PIN = "46d8d89b3264f9b5a49407e6b4e9818cbd780e79222f8958ff6c6c5b8a28ab78"
PREDICATE = b"METPO:2000517"
SOURCE = b"infores:bacdive"
PROFILE = "source-predicate-coverage-791-20261212/full.json"
LEDGER = "task197-census-300-20261212/handoff/exact-791.tsv"
WITNESS = "historical-7853-native-compiler-position-20261212/source-position.json"
LOOKUP = "field-citation-map-union-seven-782-20261212-v2/lookup.sqlite"
ADDED = "catalogue-field-doi-positions-791-20261212/full-overlap.tsv"
NATIVE = "data/raw/mediadive/media_strains.json"
PINS = {
    PROFILE: "88afa7a859904fc55d2c985eefb65e6114e3d1bc61d09784ab0c6aa04bab6436",
    LEDGER: "1c2207ba5560cf34bec957a9c535a4eb51612248cb6306b75e0964b16faf6117",
    WITNESS: "ec06f231d3900a7f5330faba85d1d8abcd8613c85d85c27070576dd58e5a6cb6",
    RESIDUAL: "a1891a813322f5778b978370f4971a5f767aeb9e968c8fb09c530c33e0686224",
    SCOPE: "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
    LOOKUP: "98caabb784646acb61f77b0f461a718a596835340b8ba17234ef63f466539230",
    ADDED: "0b77220673bf786698c3c5e342741bc51d45ae9356fc1c444e3f85c95d22dce8",
    NATIVE: "6c5c81db8bcea45643c60516d620941ee4d86be516f9e3ca63bd14f17d2480e5",
}
PRODUCERS = {
    "mediadive": "2bc9b5b9fcb9f4bb9f5a849c809b8b2adeeb2b76d60220b4dcff8a469c6b09b8",
    "bacdive": "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591",
}
KNOWN_ITEM_FIELDS = {"id", "species", "ccno", "growth", "bacdive_id", "domain"}


def state(n):
    return "absent" if n == 0 else "one" if n == 1 else "multiple"


def read_pilot(path, expected_pin=PILOT_PIN):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode)
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_uid == os.getuid()
            and info.st_size < 32768,
            "Expected a private, regular pilot",
        )
        data = stream.read(32768)
        end = path.lstat()
        require(
            os.path.samestat(info, end)
            and info.st_mode == end.st_mode
            and info.st_uid == end.st_uid
            and digest(data) == expected_pin,
            "Persisted pilot identity or bytes differ",
        )
    return json.loads(data)


def physical_rows(root, repo, pilot, headers, control=CONTROL):
    scope = json.loads(pinned(root / SCOPE, PINS[SCOPE]))
    parts = scope["partitions"]
    bitmaps = {}
    source = repo / "data/merged/20260929"
    manifest = json.loads(pinned(source / "manifest.json", MANIFEST))["members"][MEMBER]
    require(
        scope["edge_member_sha256"] == manifest["sha256"] == MEMBER_PIN, "Release scope mismatch"
    )
    rows = {}
    citation_cells = Counter()
    with (source / MEMBER).open("rb") as f:
        header = f.readline()
        sha = hashlib.sha256(header)
        keys = header.rstrip(b"\r\n").split(b"\t")
        columns = {name: [keys.index(h) for h in cols] for name, cols in headers.items()}
        sentinel = b"\t" + PREDICATE + b"\t"
        for n, line in enumerate(f, 1):
            sha.update(line)
            if (pilot and n != control) or sentinel not in line:
                continue
            v = line.rstrip(b"\r\n").split(b"\t")
            if (
                v[keys.index(b"predicate")] != PREDICATE
                or v[keys.index(b"primary_knowledge_source")] != SOURCE
            ):
                continue
            part = parts[(n - 1) // 20000]
            require(part["first"] <= n <= part["last"], "Scope partition bounds differ")
            if part["index"] not in bitmaps:
                bits = zlib.decompress(pinned((root / SCOPE).parent / part["file"], part["sha256"]))
                require(digest(bits) == part["bitmap_sha256"], "Scope bitmap differs")
                bitmaps[part["index"]] = bits
            offset = n - part["first"]
            if not bitmaps[part["index"]][offset // 8] & (1 << (offset % 8)):
                continue
            require(len(v) == len(keys), "Release row width differs")
            row_sha = digest(line)
            urn = occurrence_id(
                manifest_sha256=MANIFEST,
                member=MEMBER,
                member_sha256=MEMBER_PIN,
                row_number=n,
                row_sha256=row_sha,
            )
            signatures = {
                name: hashlib.sha256(b"\t".join(v[i] for i in idx) + b"\n").digest()
                for name, idx in columns.items()
            }
            rows[n] = (urn, row_sha, signatures)
            pub = v[keys.index(b"publications")]
            citation_cells[
                "record_locator"
                if re.fullmatch(rb"https://bacdive\.dsmz\.de/strain/[1-9][0-9]*", pub)
                else "other_or_blank"
            ] += 1
            if any(v[keys.index(k)] for k in (b"source_citation", b"source_citation_base64")):
                citation_cells["nonempty_assertion_citation"] += 1
    require(n == manifest["rows"] and sha.hexdigest() == MEMBER_PIN, "Physical release changed")
    return rows, citation_cells


def producer_matches(path, pin, header, wanted):
    counts = Counter()
    with path.open("rb") as f:
        first = f.readline()
        sha = hashlib.sha256(first)
        require(first.rstrip(b"\r\n").split(b"\t") == header, "Producer header changed")
        for line in f:
            sha.update(line)
            if b"\t" + PREDICATE + b"\t" in line:
                key = hashlib.sha256(line).digest()
                if key in wanted:
                    counts[key] += 1
    require(sha.hexdigest() == pin, "Producer changed")
    return counts


def item_schema(items):
    counts = Counter()
    for item in items:
        require(isinstance(item, dict), "Expected an item object")
        counts["inspected"] += 1
        if set(item) == KNOWN_ITEM_FIELDS:
            counts["matches_six_declared_fields"] += 1
        if any(re.search("reference|article|citation|publication|doi|pmid", k, re.I) for k in item):
            counts["with_citation_named_key"] += 1
        if any(isinstance(v, (dict, list)) for v in item.values()):
            counts["with_nested_container"] += 1
    return counts


def measure(root, repo, pilot):
    witness = json.loads(pinned(root / WITNESS, PINS[WITNESS]))
    (group,) = [
        r
        for r in json.loads(pinned(root / PROFILE, PINS[PROFILE]))["groups"]
        if (r["source"], r["predicate"]) == (SOURCE.decode(), PREDICATE.decode())
    ]
    paths = {k: repo / "data/transformed" / k / "edges.tsv" for k in PRODUCERS}
    headers = {}
    for k, p in paths.items():
        with p.open("rb") as f:
            headers[k] = f.readline().rstrip(b"\r\n").split(b"\t")
    rows, cells = physical_rows(root, repo, pilot, headers)
    require(
        CONTROL in rows and len(rows) == (1 if pilot else group["eligible"]),
        "Eligible population differs",
    )
    matches = {
        k: producer_matches(p, PRODUCERS[k], headers[k], {v[2][k] for v in rows.values()})
        for k, p in paths.items()
    }
    census = {
        int(n): (u, s, role)
        for n, u, s, role in csv.reader(
            io.StringIO(pinned(root / LEDGER, PINS[LEDGER]).decode()), delimiter="\t"
        )
    }
    require(len(census) == 791, "Census cardinality differs")
    residual = csv.DictReader(
        io.StringIO(gzip.decompress(pinned(root / RESIDUAL, PINS[RESIDUAL])).decode()),
        delimiter="\t",
    )
    residual_rows = {int(r["ordinal"]): r for r in residual if int(r["ordinal"]) in rows}
    by_producer, overlap, enrolled = Counter(), Counter(), Counter()
    db = sqlite3.connect(":memory:")
    db.deserialize(pinned(root / LOOKUP, PINS[LOOKUP]))
    extra = {
        int(r["ordinal"]): (r["occurrence_id"], r["row_sha256"])
        for r in csv.DictReader(
            io.StringIO(pinned(root / ADDED, PINS[ADDED]).decode()), delimiter="\t"
        )
    }
    for n, (urn, sha, signatures) in rows.items():
        historical = residual_rows[n]
        require(
            (urn, sha, "residual")
            == (
                historical["occurrence_id"],
                historical["release_row_sha256"],
                historical["disposition"],
            ),
            "Residual triple/status differs",
        )
        states = {k: state(matches[k][h]) for k, h in signatures.items()}
        by_producer["mediadive_" + states["mediadive"] + "__bacdive_" + states["bacdive"]] += 1
        if n in census:
            require(census[n][:2] == (urn, sha), "Census physical identity differs")
            enrolled[census[n][2]] += 1
        old = db.execute(
            "SELECT occurrence_id,row_sha256 FROM originals WHERE ordinal=?", (n,)
        ).fetchone()
        if old or n in extra:
            require(
                (not old or old == (urn, sha)) and (n not in extra or extra[n] == (urn, sha)),
                "Earlier DOI source identity differs",
            )
            overlap["original_in_eight_maps"] += 1
    db.close()
    urn, sha, sigs = rows[CONTROL]
    require(
        (urn, sha) == (witness["occurrence_id"], witness["row_sha256"])
        and sigs["mediadive"].hex() == witness["producer_row_sha256"]
        and matches["mediadive"][sigs["mediadive"]] == 1
        and CONTROL in census,
        "Prior source control differs",
    )
    raw = pinned(repo / NATIVE, PINS[NATIVE])
    src = witness["native_input"]
    token = raw[src["item_start_byte"] : src["item_stop_byte_exclusive"]]
    require(digest(token) == src["item_sha256"], "Native pilot bytes differ")
    control_schema = item_schema([json.loads(token)])
    full_schema = (
        control_schema
        if pilot
        else item_schema(item for batch in json.loads(raw).values() for item in batch)
    )
    return dict(
        pins=PINS,
        producer_sha256=PRODUCERS,
        release_sha256=MEMBER_PIN,
        eligible=len(rows),
        documented_roles=enrolled,
        eight_map_overlap=overlap,
        publication_cells=cells,
        physical_producer_matches=by_producer,
        catalogue_schema=full_schema,
        control=dict(
            ordinal=CONTROL,
            occurrence_id=urn,
            row_sha256=sha,
            mediadive_producer_sha256=sigs["mediadive"].hex(),
            native_item_sha256=digest(token),
            native_schema=control_schema,
        ),
        direct_paper_bindings_added=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "repo", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    saved = None
    if args.verified_pilot:
        require(args.verified_pilot.resolve() != args.out.resolve(), "Outputs need distinct paths")
        saved = read_pilot(args.verified_pilot)
    report = measure(args.root, args.repo, args.pilot)
    if saved is not None:
        require(report["control"] == saved["control"], "Expanded control differs")
    save_once(args.out, encoded(report))
