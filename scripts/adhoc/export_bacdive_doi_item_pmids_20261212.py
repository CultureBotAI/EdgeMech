"""Export BacDive numbered-reference and external literature DOI positions with their own PMID fields.

Run pilot then full with --root (frozen operator evidence), --raw (September
BacDive JSON) and --out (private output directory). The 63 control uses the
same source reader, position writer, and roster comparison as the full export.
Record-version DOIs and free-text DOI candidates fall outside these two native citation roles.
EdgeMech #321, 2026-12-12.
"""

import argparse
import csv
import gzip
import io
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from bacdive_same_item_pmids_20261209 import PILOT, PILOT_KEY, PMID_FIELDS, item_sources
from catalog_bacdive_dois_20261209 import doi_literals, ref_key
from export_typed_bacdive_doi_roster_20261209 import TYPED, gzip_bytes, require
from lookup_release_bacdive_citations_20261209 import CATALOG, checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from qualify_bacdive_doi_resource_types_20261209 import SCHEME
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

PRIOR = {
    "pilot": ("canary", "8d3781a5654d6ddce82022a54e3c741788568b68cf353e996aba51d9cf6cb696"),
    "full": ("full", "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"),
}
ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
V10_LITERAL = "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832"
MED = "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da"
PILOT_POSITIONS = "865d0ad5955a25c7f1d072ad6bc671d9f0510eb2e57247af9909c2f2e688feea"
PILOT_MANIFEST = "7066a8b7e1dc04f80870b8a425f055bce947baa01db4c885927c16a1cdf71e31"


class Position(NamedTuple):
    doi: str
    role: str
    record_index: int
    bacdive_id: int
    item_pointer: str
    doi_pointer: str
    reference_id: str
    raw_reference_id_json: str
    raw_doi_token: str
    start_char: int
    end_char: int
    pmid_fields_json: str
    valid_pmids_json: str
    pair_status: str
    resource_type: str


def compact(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def table(header, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue().encode()


def project(index, bacdive_id, source, citation):
    role, pointer, key, token, start, end, ref_pointer, reference_id = citation
    obj, field, pmids, invalid, ambiguous = source
    item_pointer = pointer.rsplit("/", 1)[0]
    require((token, start, end, key) in doi_literals(obj[field]), "Raw DOI occurrence differs")
    raw_ref = ""
    if role == "reference_doi":
        require(
            (ref_pointer, reference_id) == (item_pointer, ref_key(obj.get("@id"))),
            "Numbered reference differs",
        )
        if "@id" in obj:
            raw_ref = compact(obj["@id"])
    else:
        require(
            role == "bibliography_doi" and ref_pointer is None and reference_id is None,
            "Unexpected bibliography reference owner",
        )
    fields = {name: val for name, val in obj.items() if name in PMID_FIELDS}
    if ambiguous:
        status = "withheld_multiple_dois"
    elif pmids:
        status = "paired_with_invalid" if invalid else "paired"
    else:
        status = "invalid_pmid" if invalid else "missing_pmid"
    return Position(
        key,
        role,
        index,
        bacdive_id,
        item_pointer,
        pointer,
        reference_id or "",
        raw_ref,
        token,
        start,
        end,
        compact(fields),
        compact(sorted(pmids, key=int)),
        status,
        "StrainInfo dataset" if SCHEME.fullmatch(key) else "unclassified",
    )


def positions(raw, catalogue, pilot):
    shapes = Counter()
    rows = []
    nrecords = 0
    for index, record in iter_records(raw):
        nrecords += 1
        if pilot and index != PILOT[0]:
            continue
        bacdive_id = record["General"]["BacDive-ID"]
        require(
            catalogue.execute(
                "SELECT bacdive_id FROM records WHERE record_index=?", (index,)
            ).fetchone()
            == (bacdive_id,),
            "Catalogue and raw record identity differ",
        )
        if pilot:
            require((index, bacdive_id) == PILOT, "Wrong raw control record")
        sources = item_sources(record, index, shapes)
        for citation in catalogue.execute(
            "SELECT role,pointer,normalized_doi,raw_token,start_char,end_char,reference_pointer,reference_id "
            "FROM doi_occurrences WHERE record_index=? AND role IN (?,?)",
            (index, *TYPED),
        ):
            rows.append(project(index, bacdive_id, sources[citation[:2]], citation))
    require(nrecords == 99392, "Wrong raw record count")
    rows.sort(
        key=lambda row: (row.doi, row.role, row.record_index, row.doi_pointer, row.start_char)
    )
    return rows, shapes


def key_summary(groups, prior):
    summaries, pairs = [], defaultdict(set)
    fields = ("mentions", "items", "paired_mentions", "pmids_json")
    header = ["doi", "resource_type", *(f"{role}_{field}" for role in TYPED for field in fields)]
    for doi, group in groups:
        rows = list(group)
        old = prior["doi_keys"][doi]
        summary = [doi, rows[0].resource_type]
        require(summary[1] == old["resource_type_from_scheme"], "Resource role differs")
        for role in TYPED:
            mentions = [r for r in rows if r.role == role]
            paired = [r for r in mentions if r.pair_status in {"paired", "paired_with_invalid"}]
            pmids = {pmid for r in paired for pmid in json.loads(r.valid_pmids_json)}
            expected = {
                pmid for pmid, examples in old["same_item_pmids"].items() if role in examples
            }
            require(
                pmids == expected and len(mentions) == old["mentions"].get(role, 0),
                "Role-specific DOI counts or identifiers differ from retained roster",
            )
            summary.extend(
                (
                    len(mentions),
                    len({r.item_pointer for r in mentions}),
                    len(paired),
                    compact(sorted(pmids, key=int)),
                )
            )
            for pmid in pmids:
                pairs[doi].add(pmid)
        summaries.append(summary)
    require([row[0] for row in summaries] == sorted(prior["doi_keys"]), "Prior roster differs")
    return header, summaries, pairs


def check_rosters(root, summaries, pairs):
    keys = [row[0] for row in summaries]
    roster = root / "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz"
    require(
        gzip.decompress(checked(roster, ROSTER)).decode().splitlines() == keys,
        "Literal key order differs",
    )
    path = root / "portable-bacdive-doi-731-1100-20261211/literal-doi-holdings.tsv.gz"
    reader = csv.DictReader(
        io.StringIO(gzip.decompress(checked(path, V10_LITERAL)).decode()), delimiter="\t"
    )
    for row, earlier in zip(summaries, reader, strict=True):
        require(
            (row[0], row[2], row[6])
            == (
                earlier["literal_doi"],
                int(earlier["numbered_reference_mentions"]),
                int(earlier["bibliography_mentions"]),
            ),
            "Literal-v10 rows differ",
        )
    path = root / "bacdive-pubmed-identity-20261210/full-after-671.json.gz"
    med = json.loads(gzip.decompress(checked(path, MED)))
    expected = [(row["raw_doi"], row["raw_pmid"]) for row in med["pairs"]]
    actual = {(key, pmid) for key, values in pairs.items() for pmid in values}
    require(
        len(expected) == len(actual) and set(expected) == actual, "Saved MED pair coverage differs"
    )


def verified_pilot(directory):
    manifest = checked(directory / "SHA256SUMS", PILOT_MANIFEST).decode().splitlines()
    members = {}
    for line in manifest:
        sha256, name = line.split("  ")
        members[name] = checked(directory / name, sha256)
    return gzip.decompress(members["positions.tsv.gz"])


def run(root, raw, out, phase):
    is_pilot = phase == "pilot"
    if not is_pilot:
        saved_pilot = verified_pilot(out / "pilot")
    stem, prior_pin = PRIOR[phase]
    prior_file = root / f"bacdive-same-item-publication-20261209/{stem}-v3.json.gz"
    prior = json.loads(gzip.decompress(checked(prior_file, prior_pin)))
    with closing(sqlite3.connect(":memory:")) as catalogue:
        catalogue.deserialize(checked(root / "doi-full.sqlite", CATALOG))
        rows, shapes = positions(raw, catalogue, is_pilot)
    require(dict(shapes) == prior["summary"]["raw_item_shapes"], "Native item shapes differ")
    header, summaries, pairs = key_summary(groupby(rows, key=lambda row: row.doi), prior)
    pilot_rows = [row for row in rows if row.record_index == PILOT[0]]
    positive = {
        r.role
        for r in pilot_rows
        if r.doi == PILOT_KEY
        and r.pair_status == "paired"
        and json.loads(r.valid_pmids_json) == ["15545468"]
    }
    require(
        positive == set(TYPED) and any(r.pair_status == "missing_pmid" for r in pilot_rows),
        "Positive and missing-identifier pilot controls failed",
    )
    if not is_pilot:
        require(
            table(Position._fields, pilot_rows) == saved_pilot, "Persisted pilot positions differ"
        )
        check_rosters(root, summaries, pairs)
    reverse = defaultdict(set)
    for doi, pmids in pairs.items():
        for pmid in pmids:
            reverse[pmid].add(doi)
    mixed_dois = sorted(k for k, values in pairs.items() if len(values) > 1)
    mixed_pmids = sorted(k for k, values in reverse.items() if len(values) > 1)
    conflicts = [
        r
        for r in rows
        if r.pair_status in {"paired", "paired_with_invalid"}
        and (r.doi in mixed_dois or any(x in mixed_pmids for x in json.loads(r.valid_pmids_json)))
    ]
    result = dict(
        phase=phase,
        source_raw_sha256=RAW_SHA,
        catalogue_sha256=CATALOG,
        prior_sha256=prior_pin,
        keys=len(summaries),
        positions=len(rows),
        distinct_items=len({r.item_pointer for r in rows}),
        item_shapes=shapes,
        doi_pmid_pairs=sum(map(len, pairs.values())),
        distinct_pmids=len(reverse),
        doi_with_multiple_pmids=mixed_dois,
        pmid_with_multiple_dois=mixed_pmids,
        by_role={
            role: dict(Counter(r.pair_status for r in rows if r.role == role)) for role in TYPED
        },
    )
    if not is_pilot:
        result.update(
            roster_sha256=ROSTER,
            literal_v10_sha256=V10_LITERAL,
            med_sha256=MED,
            validated_pilot_sha256=PILOT_POSITIONS,
        )
    files = {
        "positions.tsv.gz": gzip_bytes(table(Position._fields, rows)),
        "keys.tsv.gz": gzip_bytes(table(header, summaries)),
        "conflicts.tsv": table(Position._fields, conflicts),
        "summary.json": encoded(result),
    }
    directory = out / phase
    for name, data in files.items():
        save_once(directory / name, data)
        checked(directory / name, digest(data))
    manifest = "".join(f"{digest(files[name])}  {name}\n" for name in sorted(files)).encode()
    save_once(directory / "SHA256SUMS", manifest)
    print(digest(checked(directory / "SHA256SUMS", digest(manifest))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for key in ("root", "raw", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    run(args.root, args.raw, args.out, args.phase)
