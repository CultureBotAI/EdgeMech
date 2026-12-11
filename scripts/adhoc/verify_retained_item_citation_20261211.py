"""Verify one retained producer diagnostic's citation for the bibliography audit, 2026-12-11.

Inputs are a release locator, the pinned release/producer TSVs, retained JSONL diagnostics
and native citation catalogue. Output is a private bibliographic locator only.
"""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from itertools import islice
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

RELEASE = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
DIAGNOSTICS = "b2fb84d2390add8181006d9916d6e308a257b68dc387dcd1cec9b30fb95febd2"
CATALOGUE = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"


def verify_stream(stream, pin):
    require(hashlib.file_digest(stream, "sha256").hexdigest() == pin, "Unexpected input digest")
    stream.seek(0)


def columns(raw):
    return raw.removesuffix(b"\n").decode().split("\t")


def producer_match(args):
    with args.release.open("rb") as stream:
        verify_stream(stream, RELEASE)
        names = columns(next(stream))
        raw = next(islice(stream, args.ordinal - 1, args.ordinal))
        require(digest(raw) == args.row_sha256, "Physical release locator differs")
        release = dict(zip(names, columns(raw), strict=True))
    with args.producer.open("rb") as stream:
        verify_stream(stream, PRODUCER)
        header = columns(next(stream))
        target = ("\t".join(release[field] for field in header) + "\n").encode()
        hits = [n for n, line in enumerate(stream, start=2) if line == target]
    require(len(hits) == 1, "A unique producer row is required")
    return release, hits[0], digest(target)


def item_match(release, doi, diagnostics):
    items = [(n, line, json.loads(line)) for n, line in enumerate(diagnostics.splitlines(True), 1)]
    (line_num, raw, item), = [v for v in items if v[2]["local_id"] == release["object"]]
    identity = {k: item[k] for k in ("record_id", "record_position", "source_path")}
    preimage = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    path = item["source_path"]
    require(type(item["record_id"]) is int and type(item["record_position"]) is int
            and item["record_position"] > 0 and isinstance(path, list) and path
            and all(type(v) in (str, int) for v in path)
            and release["object"] == "kgmicrobe.compound:bacdive_conflict_" + digest(preimage)
            and item["emitted"] is True and item["organism_id"] == release["subject"]
            and item["predicate"] == release["predicate"]
            and item["primary_knowledge_source"] == release["primary_knowledge_source"] == "infores:bacdive"
            and item["item_publications"] == "doi:" + doi
            and sorted(release["publications"].split("|"))
            == sorted([item["item_publications"], f"https://bacdive.dsmz.de/strain/{item['record_id']}"]),
            "Retained diagnostic, released publications or producer identifier differ")
    return line_num, digest(raw), item


def catalogue_match(connection, item, doi):
    index = item["record_position"] - 1
    number = item["source_record"]["@ref"]
    require(type(number) is int and number > 0, "Expected one numbered reference on the item")
    path = "/" + "/".join(str(v).replace("~", "~0").replace("/", "~1") for v in [index, *item["source_path"]])
    hits = connection.execute(
        """SELECT d.pointer FROM records r JOIN field_reference_links l USING(record_index)
           JOIN reference_entries e ON e.record_index=l.record_index AND e.reference_id=l.reference_id
           JOIN doi_occurrences d ON d.record_index=e.record_index AND d.reference_pointer=e.pointer
           WHERE r.record_index=? AND r.bacdive_id=? AND l.owner_pointer=? AND l.ref_pointer=?
           AND l.reference_id=? AND d.role='reference_doi' AND d.normalized_doi=?
           AND (SELECT count(*) FROM reference_entries a WHERE a.record_index=e.record_index
                AND a.reference_id=e.reference_id)=1""",
        (index, item["record_id"], path, path + "/@ref", str(number), doi),
    ).fetchall()
    require(len(hits) == 1, "Native item, unique numbered reference and literal DOI must agree")
    return dict(numbered_reference_id=number, numbered_doi_pointer=hits[0][0],
                owner_pointer_sha256=digest(path.encode()))


def checked_catalogue_match(path, pin, item, doi):
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked_file(path, pin))
        return catalogue_match(db, item, doi)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("release", "producer", "diagnostics", "catalogue", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--ordinal", type=int, required=True)
    cli.add_argument("--doi", required=True)
    cli.add_argument("--row-sha256", required=True)
    args = cli.parse_args()
    require(args.ordinal > 0, "Expected a positive physical ordinal")
    release, line_num, producer_pin = producer_match(args)
    n, diagnostic_pin, item = item_match(release, args.doi, checked_file(args.diagnostics, DIAGNOSTICS))
    result = checked_catalogue_match(args.catalogue, CATALOGUE, item, args.doi)
    result.update(ordinal=args.ordinal, row_sha256=args.row_sha256, doi=args.doi,
                  predicate=release["predicate"], producer_line=line_num, producer_row_sha256=producer_pin,
                  retained_diagnostic_line=n, retained_diagnostic_row_sha256=diagnostic_pin)
    body = encode(result)
    publish(args.out, body)
    require(protected(args.out) == body, "Saved bibliographic locator differs")


if __name__ == "__main__":
    main()
