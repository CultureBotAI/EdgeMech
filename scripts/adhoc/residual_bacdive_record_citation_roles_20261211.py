"""Trace record-wide DOI roles for the remaining September BacDive originals, 2026-12-11.

Inputs are frozen content/eligibility partitions, predecessor physical membership,
the verified DOI catalogue and its exception receipt. Export only physical identities
and bibliographic status. Use --pilot then --verified-pilot with the saved TSV.
"""

import argparse
import csv
import gzip
import io
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from bridge_release_bacdive_locators_20261209 import PIN, PUBLICATION
from lookup_release_bacdive_citations_20261209 import CATALOG, CATALOG_READBACK, checked
from measure_bacdive_citation_depth_20261209 import (
    LPSN,
    STRAININFO_DATASET,
    eligible,
    label,
    save_private,
    scope_bits,
)
from prepare_bacdive_citation_20261208 import digest, encoded

SOURCE = "infores:bacdive"
PILOT = 7853
CONTROL = "task102-historical-bacdive-citations-77-20261211/lookups/7853.json"
RESIDUAL = "bacdive-grouped-reference-routes-20261211/residual/residual-by-predicate.tsv"
BOUND = "bacdive-2000067-reference-positions-20261211/full.json"
EARLIER = "bacdive-direct-field-population-20261211/verified/ordinal-field-citations.jsonl.gz"
ADDITION = "bacdive-variable-gram-field-references-20261211/verified-889/full.json.gz"
CENSUS = "task107-census-241-20261211/handoff/exact-732.tsv"
PINS = {
    CONTROL: "2c147acbe6a0d2e8d80dc41fa3a816c3c2072a0c3a87e9fd99bd7f77b0dda37e",
    RESIDUAL: "52fbecf27ecf1b0d7c79646ad1d986d075bf43338edd2d34727cc78ca4f27ad3",
    BOUND: "424c3b4404492701107ca32ece76cfc2d5fa6240787d526450aebe00c1019568",
    EARLIER: "928041d9083f19142e3281375f46ff012af5dadb793751f1874c86118b6f900e",
    ADDITION: "74a54662c8ed9cae4a30ff6d81652e5703d4d96ad512f06413ee3b7d29e84643",
    CENSUS: "d28bf60b3a5923617b272a5b64c47eb8ef0805ff14763c8e0a9c05d3e6c328ef",
}
IDENTITY = ("row_number", "occurrence_id", "row_sha256")
STATUS = (
    "record_resolution",
    "typed_doi_roles",
    "typed_resource_class",
    "numbered_doi_field_link",
    "record_version_doi",
    "other_text_doi_span",
    "malformed_numbered",
    "malformed_bibliography",
)
HEADER = (*IDENTITY, *STATUS)
PUBLICATION_ID = re.compile(PUBLICATION)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def residual_scope(root):
    bound = json.loads(checked(root / BOUND, PINS[BOUND]))
    rows = csv.DictReader(
        checked(root / RESIDUAL, PINS[RESIDUAL]).decode().splitlines(), delimiter="\t"
    )
    counts = {r["predicate"]: int(r["unmapped_originals"]) for r in rows}
    removed = counts.pop(bound["predicate"])
    require(
        removed == bound["mapped"] == 5056
        and sum(counts.values()) == bound["physical_remaining"] == 272818
        and bound["combined_physical"] == 4245968,
        "Residual scope differs",
    )
    return counts


def prior_identities(root):
    prior = {}

    def register(row):
        n = int(row["ordinal"])
        require(n not in prior, "Duplicate predecessor identity")
        prior[n] = (row["occurrence_id"], row["row_sha256"])

    with gzip.open(io.BytesIO(checked(root / EARLIER, PINS[EARLIER])), "rt") as stream:
        for line in stream:
            register(json.loads(line))
    for row in json.loads(gzip.decompress(checked(root / ADDITION, PINS[ADDITION])))["rows"]:
        register(row)
    return prior


def records(db, malformed, selected):
    """A record's DOI-bearing anchors are an upper bound for any one field."""
    restrict = "" if selected is None else " WHERE bacdive_id=?"
    params = () if selected is None else (selected,)
    db.execute(
        "CREATE TEMP VIEW selected_records AS SELECT * FROM records"
        if selected is None
        else "CREATE TEMP TABLE selected_records AS SELECT * FROM records" + restrict,
        params,
    )
    query = """
        SELECT r.bacdive_id, r.record_index,
               max(d.role='reference_doi'), max(d.role='bibliography_doi'),
               max(d.role='record_doi'), max(d.role='text_candidate'),
               EXISTS(SELECT 1 FROM field_reference_links f WHERE f.record_index=r.record_index)
        FROM selected_records r LEFT JOIN doi_occurrences d USING (record_index)
        GROUP BY r.record_index, r.bacdive_id
    """
    masks = Counter()
    for record_index, key in db.execute("""
        SELECT d.record_index, d.normalized_doi FROM doi_occurrences d
        JOIN selected_records r USING(record_index) WHERE d.role IN ('reference_doi','bibliography_doi')
    """):
        masks[record_index] |= 1 if key == LPSN else 2 if STRAININFO_DATASET.fullmatch(key) else 4
    states = {}
    for ident, index, ref, bib, version, other, linked in db.execute(query):
        require(ident not in states, "Multiple raw records share one identifier")
        role = (
            "both"
            if ref and bib
            else "numbered_only"
            if ref
            else "bibliography_only"
            if bib
            else "neither"
        )
        issues = malformed.get(index, set())
        states[ident] = (
            "unique",
            role,
            label(masks[index]),
            int(linked),
            int(bool(version)),
            int(bool(other)),
            int("reference_doi" in issues),
            int("bibliography_doi" in issues),
        )
    return states


def physical_rows(inventory, root, target, *, only_predicate=None):
    manifest = json.loads(checked(inventory / "manifest.json", PIN))
    scope, ends, bits = scope_bits(root / "selected-review-scope-v1")
    counts = residual_scope(root)
    if only_predicate is not None:
        counts = {only_predicate: counts[only_predicate]}
    excluded = prior_identities(root)
    observed, skipped = Counter(), Counter()
    columns = [*IDENTITY, "predicate", "primary_knowledge_source", "publications"]
    eligible_predicates = pa.array(list(counts))
    first = 1
    for i, (part, bitmap) in enumerate(
        zip(manifest["partitions"], scope["partitions"], strict=True)
    ):
        last = first + part["rows"] - 1
        require((first, last) == (bitmap["first"], bitmap["last"]), "Partition boundaries differ")
        first = last + 1
        if target is not None and not bitmap["first"] <= target <= last:
            continue
        table = pq.read_table(
            pa.BufferReader(checked(inventory / part["path"], part["sha256"])), columns=columns
        )
        keep = pc.and_(
            pc.equal(table["primary_knowledge_source"], SOURCE),
            pc.is_in(table["predicate"], value_set=eligible_predicates),
        )
        if target is not None:
            keep = pc.and_(keep, pc.equal(table["row_number"], target))
        for r in table.filter(keep).sort_by([("row_number", "ascending")]).to_pylist():
            n, urn, sha = (r[k] for k in IDENTITY)
            if not eligible(n, ends, bits):
                continue
            if n in excluded:
                require(excluded[n] == (urn, sha), "Earlier original identity differs")
                skipped[r["predicate"]] += 1
                continue
            observed[r["predicate"]] += 1
            # Match individual publication tokens with the frozen #316 rule.
            ids = {
                int(match[1])
                for token in (r["publications"] or "").split("|")
                if (match := PUBLICATION_ID.fullmatch(token.strip(" ")))
            }
            require(len(ids) <= 1, "Different catalogue records in one publication cell")
            yield (n, urn, sha), next(iter(ids), None)
    if target is None:
        require(
            observed == counts
            and skipped
            == ({"biolink:has_phenotype": 45732} if "biolink:has_phenotype" in counts else {}),
            "Physical residual or excluded membership differs",
        )


def row_bytes(row):
    return ("\t".join(map(str, row)) + "\n").encode()


def run(args):
    pilot = args.verified_pilot is None
    frozen = json.loads(checked(args.root / "doi-full-readback-v2.json", CATALOG_READBACK))
    malformed = {}
    for exception in frozen["malformed_doi_fields"]:
        malformed.setdefault(exception["record_index"], set()).add(exception["role"])
    control = json.loads(checked(args.root / CONTROL, PINS[CONTROL]))
    expected_id = (control["ordinal"], control["occurrence_id"], control["row_sha256"])
    (pilot_locator,) = control["release_locators"]
    require(pilot_locator["release_field"] == "publications", "Pilot locator differs")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.root / "doi-full.sqlite", CATALOG))
        source_records = records(db, malformed, pilot_locator["bacdive_id"] if pilot else None)
    head = row_bytes(HEADER)
    body = io.BytesIO()
    body.write(head)
    census = {
        tuple(s.split("\t")[:3])
        for s in checked(args.root / CENSUS, PINS[CENSUS]).decode().splitlines()
    }
    current = ["ordinal\toccurrence_id\trow_sha256\t" + "\t".join(STATUS) + "\n"]
    populations = {key: Counter() for key in STATUS}
    prior_ordinal = 0
    pilot_row = None
    no_numbered = no_link = strict_no_link = 0
    joint = Counter()
    for ident, record_id in physical_rows(args.inventory, args.root, PILOT if pilot else None):
        state = source_records.get(record_id)
        if state is None:
            state = (
                "no_exact_publication_uri" if record_id is None else "missing_raw_record",
                *("unknown",) * 7,
            )
        n = ident[0]
        require(n > prior_ordinal, "Identities are unordered or duplicated")
        prior_ordinal = n
        data = row_bytes((*ident, *state))
        body.write(data)
        if n == PILOT:
            require(
                ident == expected_id
                and record_id == pilot_locator["bacdive_id"]
                and state[0:2] == ("unique", "numbered_only")
                and state[3:] == (1, 1, 0, 0, 0),
                "Ordinary pilot and physical/source result differ",
            )
            pilot_row = data
        for name, value in zip(STATUS, state, strict=True):
            populations[name][str(value)] += 1
        if state[0] == "unique":
            no_numbered += state[1] in ("neither", "bibliography_only")
            no_link += state[3] == 0
            strict_no_link += state[3] == 0 and state[6] == 0
        joint[(state[1], str(state[3]))] += 1
        if tuple(map(str, ident)) in census:
            current.append(data.decode())
    require(pilot_row is not None, "Pilot is missing")
    if pilot:
        require(
            body.getvalue() == head + pilot_row,
            "Pilot did not select exactly one physical original",
        )
        save_private(args.output / "pilot.tsv", body.getvalue())
        return
    require(args.verified_pilot.read_bytes() == head + pilot_row, "Saved pilot differs from full")
    require(
        sum(populations["record_resolution"].values()) == 272818 and len(current) == 10,
        "Residual or physical census count differs",
    )
    content = body.getvalue()
    summary = dict(
        phase="full",
        residual_physical_originals=272818,
        census_overlap=9,
        status_counts=populations,
        typed_doi_role_by_numbered_doi_link={f"{r}/{s}": n for (r, s), n in sorted(joint.items())},
        unique_record_without_typed_numbered_doi=no_numbered,
        unique_record_without_doi_bearing_numbered_reference_field_link=no_link,
        same_negative_without_malformed_numbered_exception=strict_no_link,
        physical_tsv_sha256=digest(content),
        pilot_sha256=digest(head + pilot_row),
        inputs={
            **PINS,
            "catalog": CATALOG,
            "catalog_readback": CATALOG_READBACK,
            "content_inventory": PIN,
        },
        new_position_mappings=0,
        mapped_positions=4245968,
        new_field_doi_keys=0,
        qualified_field_doi_keys=3390,
        possible_field_doi_keys=3390,
        scientific_assessments_added=0,
    )
    save_private(
        args.output / "physical-record-roles.tsv.gz",
        gzip.compress(content, compresslevel=6, mtime=0),
    )
    save_private(args.output / "census-overlap.tsv", "".join(current).encode())
    save_private(args.output / "summary.json", encoded(summary))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "inventory", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    os.umask(0o077)
    run(cli.parse_args())
