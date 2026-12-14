"""Reconcile retained article projections with native PMID positions, 2026-12-14.

Inputs are two portable item/work rosters, an existing positional archive lookup,
audited publisher JSON pointers and a dated publication manifest. The output is
one local TSV. Inputs and resulting identities stay outside the code repository.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as source:
        yield from csv.DictReader(source, delimiter="\t")


def unique(rows_to_index, field):
    result = {}
    for row in rows_to_index:
        key = row[field]
        if not key or key in result:
            raise ValueError(f"Missing or duplicate {field}: {key}")
        result[key] = row
    return result


def load_role(items, works, field):
    keys = set(unique(rows(works), "doi"))
    result = {}
    for pointer, row in unique(rows(items), "item_pointer").items():
        doi = row[field]
        if doi and doi not in keys:
            raise ValueError(f"Item DOI missing from work roster at {pointer}")
        result[pointer] = (row["pmid"], row["native_role"], doi)
    return keys, result


def checked_bytes(path, digest):
    data = path.read_bytes()
    if not re.fullmatch("[a-f0-9]{64}", digest) or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Retained document failed SHA-256 verification: {path.name}")
    return data


def document(path, digest):
    return json.loads(checked_bytes(path, digest))


def checked_rows(path, digest):
    source = io.StringIO(checked_bytes(path, digest).decode("utf-8"), newline="")
    return csv.DictReader(source, delimiter="\t")


@contextmanager
def staged_tsv(path):
    with tempfile.TemporaryDirectory(dir=path.parent) as temporary:
        staged = Path(temporary) / "table.tsv"
        with staged.open("x", encoding="utf-8", newline="") as target:
            yield target
            target.flush()
            os.fsync(target.fileno())
        path.hardlink_to(staged)


def pointer_value(document_body, pointer):
    if not pointer.startswith("/"):
        raise ValueError(f"Invalid JSON pointer: {pointer}")
    value = document_body
    for part in pointer[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", part):
                raise ValueError(f"Invalid JSON array index in {pointer}")
            value = value[int(part)]
        else:
            value = value[part]
    if value is not None and not isinstance(value, (int, str)):
        raise ValueError(f"Expected an identifier scalar at {pointer}")
    return "" if value is None else str(value)


def publisher_records(library, selections):
    results = {}
    for row in selections:
        pmid, record = row["pmid"], row["record_sha256"]
        if not re.fullmatch("[a-f0-9]{64}", record):
            raise ValueError("Invalid canonical record hash")
        meta = document(library / "records" / f"{record}.json", record)
        if meta["kind"] != "artifact" or meta["media_type"] != "application/json":
            raise ValueError("Expected a publisher JSON artifact")
        if not any(i.startswith("source:publisher:") for i in meta["identifiers"]):
            raise ValueError("Missing publisher source identifier")
        obj = meta["object_sha256"]
        if not re.fullmatch("[a-f0-9]{64}", obj):
            raise ValueError("Invalid object hash")
        body = document(library / "objects" / "sha256" / obj[:2] / obj, obj)
        if pointer_value(body, row["pmid_pointer"]) != pmid:
            raise ValueError(f"Primary projection PMID disagrees for {pmid}")
        owner, field = row["pmid_pointer"].rsplit("/", 1)
        if field != "pmid":
            raise ValueError("Primary identity pointer must identify the article's PMID")
        locator_paths = row["locator_pointers"].split("|")
        own_path = row["article_doi_pointer"]
        related = row["separate_doi_pointer"]
        # The single-article deposit projection stores edition metadata next to its
        # article; the multi-article form stores each article's fields together.
        edition_record = (
            owner == "/article"
            and isinstance(body, dict)
            and (
                isinstance(body.get("article"), dict)
                and not any(k in body for k in ("works", "articles", "work"))
            )
        )
        scoped = list(locator_paths)
        if not (edition_record and own_path == "/journal_edition_doi/value"):
            scoped.append(own_path)
        if related and not (edition_record and related == "/repository_identifier/doi"):
            raise ValueError(f"Separate DOI outside the supported single-article layout for {pmid}")
        if any(p.rpartition("/")[0] != owner for p in scoped):
            raise ValueError(f"Identifier pointer belongs to a different article for {pmid}")
        locators = [pointer_value(body, p) for p in locator_paths]
        if not all(locators):
            raise ValueError(f"Missing article locator for {pmid}")
        own = pointer_value(body, own_path).lower()
        separate = pointer_value(body, related).lower() if related else ""
        if pmid in results:
            raise ValueError(f"Ambiguous selected publisher projection for {pmid}")
        results[pmid] = (record, obj, row["pmid_pointer"], " | ".join(locators), own, separate)
    return results


def run(args):
    registered_keys, registered = load_role(
        args.registered_items, args.registered_works, "effective_doi_after_registration"
    )
    inclusive_keys, inclusive = load_role(
        args.inclusive_items, args.inclusive_works, "publisher_inclusive_effective_doi"
    )
    baseline = unique(rows(args.positions), "item_pointer")
    previous = unique(checked_rows(args.previous, args.previous_sha256), "item_pointer")
    if registered.keys() != baseline.keys() or inclusive.keys() != baseline.keys():
        raise ValueError(
            "Native item coverage differs between the rosters and positional inventory"
        )
    if not registered_keys <= inclusive_keys or not previous.keys() <= baseline.keys():
        raise ValueError("Predecessor keys or archive positions missing from input")
    manifest = set(document(args.manifest, args.manifest_sha256)["records"])
    selections = [
        r
        for r in checked_rows(args.selections, args.selections_sha256)
        if not args.pmid or r["pmid"] == args.pmid
    ]
    additions = publisher_records(args.library, selections)
    if args.pmid and args.pmid not in additions:
        raise ValueError("Canary PMID absent from the declared selections")
    found = set()
    result = []
    for pointer, row in baseline.items():
        pmid = row["pmid"]
        reg, inc = registered[pointer], inclusive[pointer]
        expected = (pmid, row["role"])
        if reg != (*expected, row["registered_doi"]) or inc != (*expected, row["inclusive_doi"]):
            raise ValueError(f"Portable attribution disagreement at {pointer}")
        if args.pmid and pmid != args.pmid:
            continue
        record = obj = role = path = locator = separate = ""
        if pointer in previous:
            prior = previous[pointer]
            if (
                prior["pmid"],
                prior["role"],
                prior["bacdive_id"],
                prior["registered_doi"],
                prior["inclusive_doi"],
            ) != (*expected, row["bacdive_id"], reg[2], inc[2]):
                raise ValueError(f"Prior archive identity changed at {pointer}")
            record, obj, role, path = (
                prior[k] for k in ("rec", "obj", "metadata_role", "json_pointer")
            )
        if pmid in additions:
            if record:
                raise ValueError(f"Selected addition already has an archival route at {pointer}")
            record, obj, path, locator, article, separate = additions[pmid]
            if article != inc[2] or (reg[2] and reg[2] != article):
                raise ValueError(
                    f"Projected article DOI differs from the portable roster at {pointer}"
                )
            role = "additional_publisher_identity"
            found.add(pmid)
        result.append(
            (
                pmid,
                pointer,
                row["bacdive_id"],
                row["role"],
                reg[2],
                inc[2],
                role,
                record,
                obj,
                path,
                locator,
                separate,
                int(record in manifest) if record else "",
            )
        )
    if found != set(additions):
        raise ValueError("Selected authority PMID has no native item")
    with staged_tsv(args.out) as target:
        writer = csv.writer(target, delimiter="\t", lineterminator="\n")
        writer.writerow(
            (
                "pmid",
                "item_pointer",
                "bacdive_id",
                "native_role",
                "registered_doi",
                "inclusive_doi",
                "metadata_role",
                "record",
                "object",
                "pmid_pointer",
                "additional_locator",
                "separate_edition_doi",
                "record_in_dated_manifest",
            )
        )
        writer.writerows(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "registered-items",
        "registered-works",
        "inclusive-items",
        "inclusive-works",
        "positions",
        "previous",
        "selections",
        "library",
        "manifest",
        "out",
    ):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument(
        "--previous-sha256", required=True, help="Trusted prior archive table SHA-256"
    )
    parser.add_argument(
        "--selections-sha256", required=True, help="Trusted reviewed selection SHA-256"
    )
    parser.add_argument("--pmid", help="Run a single selected PMID through the complete comparison")
    run(parser.parse_args())
