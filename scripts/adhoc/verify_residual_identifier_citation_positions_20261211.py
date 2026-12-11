"""Verify residual field-to-citation position counts from September release rows and raw JSON.

2026-12-11. Reuse the physical residual inventory checked for #978. Emit only
aggregate counts and digests, plus the three citation paths for control 7853.
"""

import argparse
import csv
import gzip
import hashlib
import io
import os
from collections import defaultdict
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import SCOPE, checked
from measure_bacdive_citation_depth_20261209 import save_private
from prepare_bacdive_citation_20261208 import digest, encoded
from residual_bacdive_record_citation_roles_20261211 import HEADER, PILOT, row_bytes
from summarize_bacdive_locator_join_20261209 import MEMBER, RELEASE
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_doi_catalog_20261209 import require, source_rows
from verify_residual_bacdive_record_citation_roles_20261211 import physical_check

PREDECESSOR = "bacdive-residual-record-role-depth-20261211"
PILOT_PIN = "135e42db9c4003beb3be789444f2459862c23ffee779845806b40381e890d0c3"
FULL_PIN = "327e17158bf80fd9bcff4678abee506b819717b2d641019af4827f1b672988c7"
LPSN = "/Name and taxonomic classification/LPSN"
STRAININFO = "/External links/straininfo link"
MASKS = range(-1, 8)
ATTRIBUTE_PILOT = 3059063


def read_identities(root, target):
    location = root / PREDECESSOR
    if target == PILOT:
        data = checked(location / "pilot.tsv", PILOT_PIN)
    else:
        data = gzip.decompress(checked(location / "physical-record-roles.tsv.gz", FULL_PIN))
    reader = csv.reader(io.StringIO(data.decode()), delimiter="\t")
    require(next(reader) == list(HEADER), "Unexpected residual columns")
    rows = {}
    for ordinal, urn, sha, resolution, _, _, old_link, _, _, malformed, _ in reader:
        number = int(ordinal)
        if target is not None and number != target:
            continue
        require(number not in rows, "Duplicate residual ordinal")
        require(
            malformed == ("0" if resolution == "unique" else "unknown"),
            "Existing inventory contains a malformed numbered candidate",
        )
        rows[number] = (urn, sha, resolution, old_link)
    require(
        (target is None and len(rows) == 272818 and PILOT in rows) or set(rows) == {target},
        "Residual scope differs",
    )
    return rows


def owner_bit(index, pointer):
    base = f"/{index}"
    for bit, group in ((1, base + LPSN), (2, base + STRAININFO)):
        if pointer == group or pointer.startswith(group + "/"):
            return bit
    return 4


def read_positions(index, record, control):
    malformed = []
    rows = source_rows(index, record, malformed)
    require(
        not any(row["role"] == "reference_doi" for row in malformed),
        "Malformed numbered DOI in selected source record",
    )
    numbered = defaultdict(list)
    for pointer, role, _, _, _, doi, _, ref_id in rows["doi_occurrences"]:
        if role == "reference_doi" and ref_id is not None:
            numbered[ref_id].append((pointer, doi))
    mask, tuples = 0, []
    for owner, ref_pointer, ref_id, _ in rows["field_reference_links"]:
        if ref_id not in numbered:
            continue
        mask |= owner_bit(index, owner)
        if control:
            require(owner_bit(index, owner) in (1, 2), "Control contains a non-identifier source")
            tuples.extend(
                [owner, ref_pointer, ref_id, pointer, doi] for pointer, doi in numbered[ref_id]
            )
    return mask, sorted(tuples)


def counts(rows, links, masks):
    physical = dict.fromkeys(MASKS, 0)
    records = dict.fromkeys(MASKS, 0)
    hashers = {m: hashlib.sha256() for m in MASKS}
    identifiers = set()
    for n in sorted(rows):
        urn, sha, resolution, old_link = rows[n]
        key = links[n]
        if key is not None:
            identifiers.add(key)
        resolved = key in masks
        require(resolved == (resolution == "unique"), "Raw record resolution differs")
        m = masks[key] if resolved else -1
        require(m <= 0 or old_link == "1", "Numbered field link missing from predecessor")
        physical[m] += 1
        hashers[m].update(row_bytes((n, urn, sha)))
    for key in identifiers.intersection(masks):
        records[masks[key]] += 1
    return {
        "physical_mask_counts": {str(m): physical[m] for m in MASKS},
        "raw_record_mask_counts": {str(m): records[m] for m in MASKS},
        "physical_identity_sha256_by_mask": {str(m): hashers[m].hexdigest() for m in MASKS},
        "unresolved_explicit_identifiers": len(identifiers.difference(masks)),
    }


def run(args):
    ordinal = ATTRIBUTE_PILOT if args.attribute else PILOT
    rows = read_identities(args.root, ordinal if args.pilot else None)
    if args.attribute:
        attribute_members = set()

        def observe(number, predicate):
            if predicate == b"biolink:has_attribute":
                attribute_members.add(number)

        links = physical_check(args, rows, pilot_ordinal=ordinal, observe_predicate=observe)
        require(
            ordinal in attribute_members and len(attribute_members) == (1 if args.pilot else 32445),
            "Attribute enrollment differs",
        )
        rows = {n: rows[n] for n in attribute_members}
        links = {n: links[n] for n in attribute_members}
    else:
        links = physical_check(args, rows)
    selected = set(links.values()) - {None}
    control = links[ordinal]
    require(control is not None, "Missing control publication locator")
    masks = {}
    pilot_tuples = []
    for index, record in iter_records(args.raw):
        key = record["General"]["BacDive-ID"]
        if key in selected:
            require(key not in masks, "Nonunique raw record identifier")
            mask, tuples = read_positions(index, record, key == control)
            masks[key] = mask
            if key == control:
                pilot_tuples = tuples
    require(control in masks and masks[control] == 3, "Missing control identifier positions")
    common = dict(
        identity=[ordinal, *rows[ordinal][:2]],
        mask=masks[control],
        native_records_sha256=RAW_SHA,
        release_manifest_sha256=RELEASE,
        release_member_sha256=MEMBER,
        selected_scope_sha256=SCOPE,
        scientific_assessments_added=0,
    )
    if args.attribute:
        prefix = "independent-attribute-02"
        common["predicate"] = "biolink:has_attribute"
        common["pilot_tuples_sha256"] = digest(encoded(pilot_tuples))
    else:
        require(
            len(pilot_tuples) == 3
            and {row[0] for row in pilot_tuples}
            == {"/17119" + LPSN, "/17119" + LPSN + "/synonyms", "/17119" + STRAININFO},
            "Control identifier paths differ",
        )
        prefix = "independent"
        common["pilot_tuples"] = pilot_tuples
    pilot = encoded(
        dict(
            **common,
            **counts({ordinal: rows[ordinal]}, links, masks),
            predecessor_table_sha256=FULL_PIN if args.attribute else PILOT_PIN,
        )
    )
    if args.pilot:
        save_private(args.output / f"{prefix}-pilot.json", pilot)
        return
    require(args.verified_pilot.read_bytes() == pilot, "Persisted independent pilot differs")
    report = dict(
        **common,
        **counts(rows, links, masks),
        predecessor_table_sha256=FULL_PIN,
        independent_pilot_sha256=digest(pilot),
    )
    save_private(args.output / f"{prefix}-full.json", encoded(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "raw", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    parser.add_argument(
        "--attribute",
        action="store_true",
        help="Check the administrative attribute subset using its own real control.",
    )
    os.umask(0o077)
    run(parser.parse_args())
