"""Append the Task170 chapter citation to the private #321 census, 2026-12-12.

Use pilot, then full, with --root (private evidence), --census (frozen September
partitions) and --data (KG-Microbe data). Both phases use the same original.
The resulting case report describes a native citation and its release roles.
"""

import argparse
import base64
import csv
import io
import json
import zipfile
from itertools import islice
from pathlib import Path

from append_retrospective_citation_group_20261211 import open_seal
from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import (
    checked,
    digest,
    encoded,
    open_lookup,
    publish,
    raw_mentions,
    release_evidence,
    role_summary,
    triple,
)
from retrospective_citation_group_indexes_20261211 import group_indexes

CASE = 7887564
DOI = "10.1002/9781118960608.gbm00876"
URL = "https://doi.org/" + DOI
DEST = "task170-citation-attachment-283-20261212"
SEALS = {
    "source": {
        "path": "bergey-literal-other-7887564-20261211/HANDOFF.sha256",
        "sha256": "75d543662a2111a6862ee6523291f22cc192fc366589a3fb47c0c9113d515422",
    },
    "physical": {
        "path": "task170-census-283-20261212/HANDOFF.sha256",
        "sha256": "588bdb97d99d96efb2fa47ebc72b9aed994666cc4926b7bc1664abd296268811",
    },
    "previous": {
        "path": "task169-citation-attachment-282-20261212/HANDOFF.sha256",
        "sha256": "e8cd5a0f3900fe03a3ab685a4a9ec2c3f47789e041688e44a49e0935cd54fe76",
    },
}
ARCHIVE = "b56da1f59051884eb6531ecda8ee5e93240ac1caca520c954c33b633ea1aea4e"
MEMBER = "0c6ff730a108720a5d6972400f2bccf2eca8621713b62736abdf5df0fb188c95"
PRODUCER = "5476c0d905ad454e90ff86ec40c175a04d7bbe0c8b1475a23a20cab0b52615f9"


def source_citation(files, data, case, mentions):
    record = 53
    with zipfile.ZipFile(
        io.BytesIO(checked(data / "raw/microbedecoder_database.zip", ARCHIVE))
    ) as zf:
        csv_data = zf.read("database.csv")
    require(digest(csv_data) == MEMBER, "Native CSV member differs")
    rows = csv.DictReader(io.TextIOWrapper(io.BytesIO(csv_data), encoding="utf-8-sig", newline=""))
    native = next(islice(rows, record - 1, record))
    cells = json.loads(files["case/source-cells.json"])
    producer = io.BytesIO(checked(data / "transformed/microbedecoder/edges.tsv", PRODUCER))
    require(next(producer) == files["case/producer-header.tsv"], "Producer header differs")
    line = case["producer_physical_line"]
    require(
        next(islice(producer, line - 2, line - 1)) == files["case/producer-row.tsv"],
        "Physical producer row differs",
    )
    (p,) = read_tsv(files["case/producer-header.tsv"] + files["case/producer-row.tsv"])
    (r,) = read_tsv(files["case/release-header.tsv"] + files["case/release-row.tsv"])
    require(all(r[k] == value for k, value in p.items()), "Producer/release projection differs")
    require(
        cells["member"] == "database.csv"
        and r["source_record"] == cells["source_record"] == f"sha256:{MEMBER}#record={record}"
        and cells["cells"]["Bergey_Article_link"] == native["Bergey_Article_link"] == URL
        and p["publications"] == "doi:" + DOI
        and p["source_citation"] == URL
        and base64.b64decode(p["source_citation_base64"], validate=True) == URL.encode()
        and case["source_contract"]["chapter_DOI"] == DOI
        and [(m["field"], m["kind"], m["key"]) for m in mentions]
        == [("publications", "doi", DOI), ("source_citation", "doi", DOI)],
        "Native, producer or release citation roles differ",
    )
    return dict(
        source_member="database.csv",
        source_member_sha256=MEMBER,
        source_record=record,
        source_citation_field="Bergey_Article_link",
        native_chapter_url=URL,
        chapter_doi=DOI,
        source_archive_sha256=ARCHIVE,
        producer_sha256=PRODUCER,
        producer_physical_line=line,
        producer_row_sha256=digest(files["case/producer-row.tsv"]),
        normalized_chapter_keys=[DOI],
        release_literal_identifiers=mentions,
        source_citation_base64_role="encoded copy of source_citation",
        direct_bacdive_field_bindings=[],
        ordinary_bacdive_record_resolution="no_explicit_locator",
    )


def one_case(root, census, data, files, physical):
    final = json.loads(physical["handoff/PUBLIC-TASK170-RETURN.json"])
    case = final["case"]
    ident = triple(json.loads(files["case/identity.json"]))
    runtime = json.loads(physical["handoff/public-source-runtime.json"])["by_original"][str(CASE)]
    require(
        case["ordinal"] == ident[0] == CASE
        and runtime["native_task"] == final["task"] == 170
        and triple(runtime["physical_identity"]) == ident
        and runtime["public_case"] == case
        and case["identity"] == {"occurrence_id": ident[1], "release_row_sha256": ident[2]}
        and files["case/release-row.tsv"] == physical[f"release-{CASE}.tsv"]
        and digest(files["case/release-row.tsv"]) == ident[2]
        and runtime["public_final_sha256"] == digest(physical["handoff/PUBLIC-TASK170-RETURN.json"])
        and runtime["mixed_input_manifest_sha256"] == SEALS["source"]["sha256"],
        "Public return, enrollment or exact source identity differs",
    )
    with open_lookup(
        census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        ordinary = reader.lookup(CASE, ident[1])
        source, mentions = release_evidence(reader, ident)
    require(
        triple(ordinary) == ident
        and source == "infores:bergey-manual"
        and ordinary["scope_disposition"] == "eligible"
        and ordinary["record_resolution"] == "no_explicit_locator"
        and not ordinary["strains"]
        and not ordinary["release_locators"],
        "Ordinary lookup differs",
    )
    roles = source_citation(files, data, case, mentions)
    report = encoded(ordinary)
    path = Path(DEST) / "lookups" / f"case-{CASE}.json"
    (root / path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    publish(root / path, report, allow_identical=True)
    entry = dict(
        ordinal=CASE,
        occurrence_id=ident[1],
        row_sha256=ident[2],
        primary_knowledge_source=source,
        census_role="authored",
        historical_task=170,
        report_group="task170_authored_addition",
        mode="verified_ordinary_lookup",
        report_path=str(path),
        report_sha256=digest(report),
        record_resolution=ordinary["record_resolution"],
        release_literal_identifiers=mentions,
        **role_summary(list(raw_mentions(ordinary))),
    )
    return dict(
        ordinal=CASE,
        entry=entry,
        citation_roles=roles,
        new_field_bindings=[],
        source_extent_by_reader=case["actual_reader_extent"],
        source_limits=case["retained_source_limits"],
        runtime_limits=case["retained_runtime_limits"],
        independent_dispositions=case["independent_dispositions"],
        native_terminal=case["native_completion_utc"],
        public_final_sha256=runtime["public_final_sha256"],
        source_packet_handoff_sha256=SEALS["source"]["sha256"],
        scientific_reviews_added_by_index=0,
    )


def run(args):
    root = args.root.resolve()
    out = root / DEST
    _, files = open_seal(root, SEALS["source"])
    _, physical = open_seal(root, SEALS["physical"])
    addition = one_case(root, args.census, args.data, files, physical)
    pilot = encoded(addition)
    if args.phase == "pilot":
        publish(out / "pilot.json", pilot, allow_identical=True)
        return
    checked(out / "pilot.json", digest(pilot))
    prev_dir, prev = open_seal(root, SEALS["previous"])
    old = json.loads(prev["index-773.json"])
    entries = [addition["entry"]]
    outputs, all_roles, authored_roles = group_indexes(
        root,
        out,
        prev_dir,
        prev,
        entries,
        physical["handoff/exact-774.tsv"],
        physical["handoff/authored-283.tsv"],
        773,
        282,
    )
    inputs = encoded(
        {
            "seals": SEALS,
            "pilot_sha256": digest(pilot),
            "source_archive_sha256": ARCHIVE,
            "source_member_sha256": MEMBER,
            "producer_sha256": PRODUCER,
        }
    )
    outputs.update(
        {
            "INPUT-MANIFEST.json": inputs,
            "ENTRIES.json": encoded(entries),
            "SOURCE-ROLES.json": encoded([addition]),
            "case-to-work.tsv": prev["case-to-work.tsv"],
            "direct-counts.tsv": prev["direct-counts.tsv"],
        }
    )
    index = dict(
        originals=old["originals"] + entries,
        additions=[addition],
        direct_field_counts=old["direct_field_counts"],
        all_774=all_roles,
        authored_283=authored_roles,
        input_manifest_sha256=digest(inputs),
        scientific_reviews_added=0,
    )
    outputs["index-774.json"] = encoded(index)
    for name, blob in outputs.items():
        publish(out / name, blob, allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    for option in ("root", "census", "data"):
        parser.add_argument("--" + option, type=Path, required=True)
    run(parser.parse_args())
