"""Reconcile September BacDive enzyme inputs with the Task103 census (2026-12-11).

Read the original release, selected eligibility, the compiled substrate mapping,
its correction audit, producer and frozen census tables. Save a private pilot or
full provenance report. This extends the residual source check from PR 751.
"""

import argparse
import csv
import hashlib
import json
import zlib
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish
from check_residual_source_fields_20261210 import (
    AUDIT,
    FINAL,
    PRODUCER,
    encoded,
    mapping_index,
    producer_rows,
    render,
)
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE, SCOPE, checked, digest

PACKET = "39094fa034b9a7998fc98db64d0fc35d1d2c50bf948ca5bb2e4b63079cd44561"
PILOT = "ec837af74eacde5ed4ae07c6e786aea2ad529a3c2b06c1f06b3c2b0ca548683b"
PINS = {
    "census": "f0417cc74a085f2fd5054f03c808cb6c90a35d2dc89d12a4c6b80a27d240e353",
    "residual": "4e69345eba5d0c05a1d0ab97e3543ac3133632cd43cdfa367406d46d6b82c2b5",
    "mapped": "4dff477d7c862ce6e7e10cb0f0603ced737b5444d665c21d94759957bcbc1b4b",
    "citations": "39f485a6559f5ca01fa68f8c2b59867bc477c8dfe9e538126b3d8f150beef650",
    "additions": "7cf95b8479afc2454237ae551c70f72ca173286531af0bd392bcdd0d7625df6a",
}
SOURCE = "infores:bacdive"
INPUT = "biolink:has_input"


def table(path, pin):
    return {tuple(row[:3]): row[3:] for row in csv.reader(
        checked(path, pin).decode().splitlines(), delimiter="\t"
    )}


def key(row):
    return str(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def physical_scan(release, enrolled, compare):
    """Read every byte; discover the complete primary-source/predicate population."""
    rows, matches = {}, set()
    whole = hashlib.sha256()
    with release.open("rb") as stream:
        header = stream.readline()
        whole.update(header)
        names = header.decode().rstrip("\r\n").split("\t")
        for ordinal, line in enumerate(stream, 1):
            whole.update(line)
            if ordinal not in compare and b"\tbiolink:has_input\t" not in line:
                continue
            graph = dict(zip(names, line.decode().rstrip("\r\n").split("\t"), strict=True))
            if (graph["primary_knowledge_source"], graph["predicate"]) == (SOURCE, INPUT):
                matches.add(ordinal)
            if ordinal not in compare:
                continue
            sha = digest(line)
            urn = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv",
                                member_sha256=MEMBER, row_number=ordinal, row_sha256=sha)
            rows[ordinal] = dict(ordinal=ordinal, occurrence_id=urn, row_sha256=sha, graph=graph)
    if whole.hexdigest() != MEMBER or matches != enrolled or rows.keys() != compare:
        raise ValueError("Release digest, primary/predicate population or requested rows differ")
    return rows


def eligible_rows(directory, rows):
    scope = json.loads(checked(directory / "selected-scope-manifest.json", SCOPE))
    eligible = set()
    for part in scope["partitions"]:
        selected = [n for n in rows if part["first"] <= n <= part["last"]]
        if selected:
            bits = zlib.decompress(checked(directory / part["file"], part["sha256"]))
            if digest(bits) != part["bitmap_sha256"]:
                raise ValueError("Eligibility bitmap digest differs")
            for ordinal in selected:
                offset = ordinal - part["first"]
                if bits[offset // 8] & (1 << (offset % 8)):
                    eligible.add(ordinal)
    if eligible != rows.keys():
        raise ValueError("Input includes an ineligible or missing physical original")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("packet", "release", "scope", "producer", "mapping", "policy", "audit",
                 "finalization", *PINS, "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    saved_pilot = checked(args.verified_pilot, PILOT) if args.verified_pilot else None
    manifest = {name: sha for sha, name in (
        line.split("  ", 1) for line in checked(args.packet / "HANDOFF.sha256", PACKET).decode().splitlines()
    )}

    def member(name):
        return checked(args.packet / name, manifest[name])

    cohort = {int(row["ordinal"]): row for row in csv.DictReader(
        member("operator/COHORT-16.tsv").decode().splitlines(), delimiter="\t")}
    positions_path, = (name for name in manifest if name.endswith("/MAPPING-POSITIONS.tsv"))
    pilot = int(Path(positions_path).parent.name.split("-")[-1])
    positions = [int(row["physical_line"]) for row in csv.DictReader(
        member(positions_path).decode().splitlines(), delimiter="\t")]
    selected = {pilot} if args.one else set(cohort)
    inventory = {name: table(getattr(args, name), pin) for name, pin in PINS.items()}
    census = inventory["census"]
    compare = selected if args.one else selected | {int(identity[0]) for identity in census}
    rows = physical_scan(args.release, set(cohort), compare)
    eligible_rows(args.scope, rows)

    inputs = json.loads(checked(args.finalization, FINAL))["consumed_inputs"]
    mapping_sha = inputs["ec_substrate_legacy_mapping"]["sha256"]
    policy_sha = inputs["ec_substrate_correction_policy"]["sha256"]
    checked(args.policy, policy_sha)
    mappings = mapping_index(checked(args.mapping, mapping_sha), checked(args.audit, AUDIT),
                             mapping_sha, policy_sha)
    producers = producer_rows(args.producer, mappings)
    trace = render({n: rows[n] for n in selected}, args.release, mappings, producers, None)["rows"]
    for row in trace:
        n = row["ordinal"]
        proof = json.loads(member(f"operator/physical-{n}.json"))
        if (key(row) != key(proof) or key(row) != key(cohort[n]) or proof["scope_disposition"] != "eligible"
                or proof["scope_manifest_sha256"] != SCOPE or proof["edge_member_sha256"] != MEMBER
                or proof["record_resolution"] != "no_explicit_locator" or proof["strains"]
                or row["graph"]["source_record"] or row["graph"]["publications"]):
            raise ValueError("Release, cohort and original citation lookup disagree")
        row.update(eligible=True, record_resolution=proof["record_resolution"],
                   census=census.get(key(row), []), in_residual=key(row) in inventory["residual"])
    pilot_row, = (row for row in trace if row["ordinal"] == pilot)
    if [m["line"] for m in pilot_row["mappings"]] != positions or len(positions) != 8:
        raise ValueError("Pilot mapping positions differ")
    sources = dict(edge_member=MEMBER, release_manifest=RELEASE, eligibility=SCOPE, packet=PACKET,
                   mapping=mapping_sha, policy=policy_sha, correction_audit=AUDIT,
                   producer=PRODUCER, finalization=FINAL, **PINS)
    pilot_report = dict(rows=[pilot_row], sources=sources, scientific_reviews_added=0)
    result = pilot_report
    if saved_pilot is not None:
        if saved_pilot != encoded(pilot_report):
            raise ValueError("Full run must reproduce the saved pilot")
        visible = {key(row): row["graph"] for row in rows.values()}
        if not census.keys() <= visible.keys():
            raise ValueError("Census occurrence or physical row digest changed")
        bacdive = {identity for identity in census if visible[identity]["primary_knowledge_source"] == SOURCE}
        residual, mapped = inventory["residual"].keys(), inventory["mapped"].keys()
        if residual & mapped or residual | mapped != bacdive:
            raise ValueError("The two retained source-field inventories do not partition primary BacDive")
        direct = [dict(identity=identity, predicate=visible[identity]["predicate"], field=row[1],
                       reference=row[2], source_doi=row[4], acquisition_doi=row[5])
                  for identity, row in inventory["citations"].items() if identity in residual]
        additions = []
        for identity, (owner,) in inventory["additions"].items():
            if identity not in census or visible[identity]["primary_knowledge_source"] != owner:
                raise ValueError("New Task103 identity or primary attribution disagrees with the release")
            if owner == SOURCE:
                additions.append(dict(identity=identity, graph=visible[identity], in_mapped=identity in mapped))
        result = dict(pilot_report, rows=trace, primary_bacdive_in_census=len(bacdive),
                      mapped=len(mapped), residual=len(residual), separate_case_citations=direct,
                      distinct_direct_works=len({item["acquisition_doi"] for item in direct}),
                      primary_bacdive_additions=additions,
                      ec_census_classes=dict(Counter(row["census"][0] if row["census"] else "absent"
                                                     for row in trace)))
    data = encoded(result)
    publish(args.out, data, allow_identical=True)
    print(digest(data), len(trace), args.out.name)


if __name__ == "__main__":
    main()
