"""Append a dated Rhea source attachment and update the 730-case citation index (2026-12-11).

Inputs: the preceding private handoff, physical census, native excerpts and public
Task106 return. Writes a one-case pilot, then portable index and source-count receipts.
"""

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path

from append_task104_citation_indexes_20261211 import indexed, read_tsv, require
from append_task105_citation_indexes_20261211 import physical_roles
from join_task103_citation_reports_727_20261211 import (
    PMID,
    checked,
    compact_tsv,
    doi_literals,
    encoded,
    publish,
    raw_mentions,
    role_summary,
    triple,
)

OLD = "task105-citation-attachment-239-20261211"
NEW = "task106-citation-attachment-240-20261211"
CENSUS = "task106-census-240-20261211"
PUBLIC = CENSUS + "/handoff/PUBLIC-TASK106-RETURN.json"
EXACT = CENSUS + "/handoff/exact-731.tsv"
AUTH = CENSUS + "/handoff/authored-240.tsv"
PACKET = "rhea-directional-input-14399241-20261211"
NATIVE = PACKET + "/neutral-14399241"
LOOKUP = NEW + "/case-14399241.json"
TABLE = "task105-source-coverage-730-20261211/sources.tsv"
PINS = {
    OLD + "/HANDOFF.sha256": "fff03c0b2162524e0128ef20153d46df8cf00951a6f7a7ac151144f03c7749d0",
    TABLE: "4f393e0a113bdc11673087f957ee9c9f8f7bd6fd5d15eaddb260f1ccbacab39a",
    PUBLIC: "939be0d39e712502ffc286c95572866c68e55e0e144c738e89759f92baaf703f",
    EXACT: "fd157f0568685fa371d8661693f306f2c31a1d54d4b629e3b0092f43df3dc72a",
    AUTH: "3473d36810a6b7326ef058122bdc2e1f91792b6c4d1611b07e4e57078f75d1c5",
    CENSUS
    + "/physical-pilot.json": "ff2978fa644e8bc084612102a9bf7584d7a1fe0349724fd0bdb8603faf7e4667",
    LOOKUP: "5b6d8979d8d9882e1cddfc3b10e4db3ba215aefec87c3c7a52ab822d0deed1e6",
    NATIVE
    + "/NATIVE-SOURCE-141.tsv": "6322da0f785a224634f83667d49085e60e8981e24364e6a6b322a2ad9b9f38a6",
    NATIVE
    + "/NATIVE-SOURCE-142.tsv": "881eac28604d8d4f483d0f60fc504fac509d7fbdee232b43d51ec8efb2e94668",
    NATIVE
    + "/DIRECTION-141.tsv": "2dc550ab948a67dadbf1d7c1cae5b6e21e6b5d028dd6e05fe3a6811b52c4b3f8",
    NATIVE
    + "/DIRECTION-142.tsv": "2dc550ab948a67dadbf1d7c1cae5b6e21e6b5d028dd6e05fe3a6811b52c4b3f8",
    PACKET
    + "/operator/ATTRIBUTED-PAPER-READBACK.md": "f9f4302fc76faecf390b21d36f998c44a4412fef89f2e71f6f6ecec052111bdd",
}


def pinned(root, name):
    return checked(root / name, PINS[name])


def native_pmids(excerpt):
    """Keep the citation owner, PubMed identifier and line number."""
    owner = None
    result = {}
    for line in excerpt.decode().splitlines():
        line_number, statement = line.split("\t", 1)
        subject = re.search(r'<rdf:Description rdf:about="([^"]+)">', statement)
        if subject:
            owner = subject[1]
        citation = re.search(
            r'<rh:citation rdf:resource="http://rdf\.ncbi\.nlm\.nih\.gov/pubmed/([1-9][0-9]*)"/>',
            statement,
        )
        if citation:
            require(owner == "http://rdf.rhea-db.org/19598", "Citation has another RDF owner")
            require(citation[1] not in result, "Duplicate citation within one archive")
            result[citation[1]] = int(line_number)
    require(len(result) == 6 and "12999797" in result, "Directional citation set differs")
    return result


def source_entry(root):
    report = json.loads(pinned(root, LOOKUP))
    checked(root / NATIVE / "CITATION-LOOKUP.json", PINS[LOOKUP])
    final = json.loads(pinned(root, PUBLIC))
    (case,) = final["cases"]
    (physical,) = json.loads(pinned(root, CENSUS + "/physical-pilot.json"))["rows"]
    ident = triple(report)
    require(
        ident[0] == 14399241
        and ident == triple(case["identity"]) == triple(physical)
        and physical["eligible"]
        and not any(
            physical[k] for k in ("already_observed", "historical_overlap", "frozen_overlap")
        )
        and case["state"]
        == "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"
        and final["counts"]["ordinary_unique_originals_completed_and_accepted"] == 1,
        "Pilot identity, eligibility or public disposition differs",
    )
    release = checked(root / CENSUS / "release-14399241.tsv", ident[2]).decode()
    require(
        release.split("\t")[4] == "infores:rhea"
        and not list(doi_literals(release))
        and not PMID.search(release)
        and report["scope_disposition"] == "eligible"
        and report["record_resolution"] == "no_explicit_locator"
        and not report["release_locators"]
        and not report["unresolved_release_inputs"]
        and not report["strains"]
        and not list(raw_mentions(report)),
        "Physical source or ordinary locator disposition differs",
    )
    references = {
        v: native_pmids(pinned(root, f"{NATIVE}/NATIVE-SOURCE-{v}.tsv")) for v in ("141", "142")
    }
    require(
        references["141"].keys() == references["142"].keys(),
        "PMID membership differs between archives",
    )
    for version in references:
        (direction,) = read_tsv(pinned(root, f"{NATIVE}/DIRECTION-{version}.tsv"))
        require(
            direction["RHEA_ID_LR"] == "19598" and direction["RHEA_ID_MASTER"] == "19597",
            "Directional member differs",
        )
    note = pinned(root, PACKET + "/operator/ATTRIBUTED-PAPER-READBACK.md").decode().lower()
    doi = "10.1016/s0021-9258(18)55537-x"
    require(doi in note and "12999797" in note and "804" in note, "Attributed work differs")
    extent = case["source_artifact_final"]["actual_source_extent"]
    require(
        all(
            extent[key] == 0
            for key in (
                "article_abstracts_read",
                "article_bodies_read",
                "article_images_tables_or_figures_read",
            )
        ),
        "Public personal reading differs",
    )
    entry = dict(
        ordinal=ident[0],
        occurrence_id=ident[1],
        row_sha256=ident[2],
        primary_knowledge_source="infores:rhea",
        census_role="authored",
        report_group="task106_authored_addition",
        mode="verified_ordinary_lookup",
        report_path=LOOKUP,
        report_sha256=PINS[LOOKUP],
        release_literal_identifiers=[],
        record_resolution=report["record_resolution"],
        **role_summary([]),
    )
    return {
        "entry": entry,
        "immediate_bacdive_field_binding": None,
        "native_citation_owner": "RHEA:19598",
        "directional_member_of_master": "RHEA:19597",
        "native_pmids_and_rdf_line_by_release": references,
        "public_personal_reading": extent,
        "m1_attributed_reading": {
            "pmid": "12999797",
            "doi": doi,
            "source_role": "M1-attributed targeted transcription",
            "extent": "Opening and discussion/summary on printed page 804.",
        },
        "new_formal_credit": 0,
    }


def source_table(prior, rows, *, added_source="infores:rhea"):
    """Use the prior denominator and require every updated source/class to match the full index."""
    lines = prior.decode().splitlines()
    groups = Counter((r["primary_knowledge_source"], r["census_role"]) for r in rows)
    result = [lines[0]]
    for line in lines[1:]:
        label, *cells = line.split("\t")
        eligible, authored, historical, both, public, total, outside = map(int, cells)
        if label == added_source:
            authored, total, outside = authored + 1, total + 1, outside - 1
        counts = [
            groups.pop((label, role), 0)
            for role in ("authored", "historical_only", "authored_and_historical", "reported_only")
        ]
        require(
            counts == [authored - both, historical - both, both, public]
            and total == sum(counts)
            and outside == eligible - total
            and outside >= 0,
            "Source/class totals differ",
        )
        result.append(
            "\t".join(
                map(str, (label, eligible, authored, historical, both, public, total, outside))
            )
        )
    require(not groups and len(result) == 32, "Source labels differ")
    return ("\n".join(result) + "\n").encode()


def run(root, verified):
    out = root / NEW
    pilot = source_entry(root)
    if verified is None:
        publish(out / "pilot.json", encoded(pilot), allow_identical=True)
        return
    require(verified.read_bytes() == encoded(pilot), "Persisted pilot differs")
    old = {}
    for line in pinned(root, OLD + "/HANDOFF.sha256").decode().splitlines():
        sha, name = line.split("  ", 1)
        old[name] = checked(root / OLD / name, sha)
    previous = json.loads(old["index-730.json"])
    rows = [*previous["originals"], pilot["entry"]]
    full_table = compact_tsv(rows)
    require(
        len(rows) == 731
        and compact_tsv(rows[:-1]) == old["index-730.tsv"]
        and full_table.startswith(old["index-730.tsv"]),
        "Predecessor differs",
    )
    physical = physical_roles(pinned(root, EXACT), size=731)
    require(physical == {triple(r): r["census_role"] for r in rows}, "Physical scope differs")
    ident = triple(rows[-1])
    case_name = Path(LOOKUP).name
    sha = PINS[LOOKUP]
    all_pins = old["reports-730.sha256"] + f"{sha}  {LOOKUP}\n".encode()
    summary = indexed(root, rows, all_pins, "report_path", "report_sha256")
    authored_table = (
        old["case-index-239.tsv"]
        + ("\t".join(map(str, (*ident, "Task106", case_name, sha))) + "\n").encode()
    )
    authored = read_tsv(authored_table)
    auth_triples = {triple(r) for r in authored}
    authority = {tuple(line.split("\t")) for line in pinned(root, AUTH).decode().splitlines()}
    require(
        len(authored) == len(auth_triples) == 240
        and {tuple(map(str, t)) for t in auth_triples} == authority
        and auth_triples
        == {t for t, role in physical.items() if role in {"authored", "authored_and_historical"}},
        "Authored scope differs",
    )
    relative = []
    for line in old["resolved-239-relative.sha256"].decode().splitlines():
        pin, name = line.split("  ", 1)
        relative.append(f"{pin}  {os.path.relpath(root / OLD / name, out)}\n")
    auth_pins = ("".join(relative) + f"{sha}  {case_name}\n").encode()
    auth_summary = indexed(out, authored, auth_pins, None, "sha256")
    require(
        summary == previous["all_730"] and auth_summary == previous["authored_239"],
        "Ordinary citation counts differ",
    )
    direct = old["direct-counts.tsv"]
    require(
        read_tsv(direct)[0] == previous["direct_field_counts"], "Predecessor direct totals differ"
    )
    index = dict(
        originals=rows,
        all_731=summary,
        authored_240=auth_summary,
        additions=[pilot],
        direct_field_counts=previous["direct_field_counts"],
        inputs=PINS,
        scientific_reviews_added=0,
    )
    outputs = {
        "index-731.json": encoded(index),
        "index-731.tsv": full_table,
        "reports-731.sha256": all_pins,
        "case-index-240.tsv": authored_table,
        "resolved-240-relative.sha256": auth_pins,
        "direct-counts.tsv": direct,
        "sources-731.tsv": source_table(pinned(root, TABLE), rows),
    }
    for name, data in outputs.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.verified_pilot)
