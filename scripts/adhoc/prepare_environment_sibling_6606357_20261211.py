"""Prepare one source-attribution candidate for the 802-row environmental lookup, 2026-12-11.

Inputs are retained on M1: the source map, original graph rows, frozen BacDive,
the locally held article and its canonical record, the physical check and ledger.
Outputs are private neutral evidence and operator-only census checks.

Use the project interpreter from a frozen uv environment and Poppler's pdftotext.
The separate physical receipt comes from check_pending_native_original_ids_20261210.py
in EdgeMech revision db889e01609b1dcccbe3cc324b30895d415eec50. Run it with the dated
evidence root, September 20260929 release, original 6606357, and comparison
native-local-task52-check-20261210/compare-task52-three-706.json (SHA-256
0866717e31c954b95cade1b53c56ff9c3784d3c3204ee67ca9b73715f7bcbcb4) into a new
file in a mode-0700 private directory. Pass that file as --physical. The separate
human-readable local ownership scan is operator evidence outside PACKET.sha256.
"""

import argparse
import gzip
import json
import subprocess
import unicodedata
from itertools import islice
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode
from bacdive_location_field_citations_20261211 import GROUP, SECTION
from bacdive_private_report_20261210 import publish
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ORDINAL = 6606357
INDEX = 22660
DOI = "10.1099/ijs.0.031864-0"
RECORD = "ab36c7af4618b8f66bc2f68a5e007b1af76d690d158c6dbf46c4181bea2c90a2"
PDF = "723d42bdbe41f101990b95271382e52337f35cfe70fe97703da839498755fcde"
SOURCE = "8a764f125767d6887177462c853e4cc44e3edd26d69eb491784fad1a719ddc98"
PHYSICAL = "4dc6eafd2982b28167f0d43948af36acb856a94f12d476641899a2e4e0c5df2a"
LEDGER = "009b3c53761a017b8e4754f6d35c6cc3e163db415d780203ff6536efd3ea27c8"
EXCLUDED = "12a756063d6927e0b6a12610811ebc95c42b3b06b12bb0d49b1ebf0329f7da21"
RELEASE_HEADER = "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844"
PRODUCER_HEADER = "bb35967cfd06ffa89b76b5128490e3d0c9643cc1ead094971db7383c3a4ad2d5"


def original_line(path, ordinal, expected, expected_header):
    with path.open("rb") as stream:
        header = next(stream)
        require(digest(header) == expected_header, "Physical header digest differs")
        (line,) = islice(stream, ordinal - 1, ordinal)
    require(digest(line) == expected, "Physical row digest differs")
    return header + line


def article_pointer(library):
    record = json.loads(checked_file(library / "records" / (RECORD + ".json"), RECORD))
    obj = library / "objects/sha256" / PDF[:2] / PDF
    require(
        len(checked_file(obj, PDF)) == record["size_bytes"] == 243997
        and record["object_sha256"] == PDF
        and "doi:" + DOI in record["identifiers"]
        and "pmid:22058325" in record["identifiers"],
        "Library identifiers differ",
    )
    # Native left-column text avoids interleaving an unrelated right-column species description.
    result = subprocess.run(
        [
            "pdftotext",
            "-f",
            "8",
            "-l",
            "8",
            "-x",
            "0",
            "-y",
            "0",
            "-W",
            "300",
            "-H",
            "800",
            "-layout",
            str(obj),
            "-",
        ],
        check=True,
        capture_output=True,
    )
    page = unicodedata.normalize("NFC", " ".join(result.stdout.decode().split()))
    paragraph = page.split("MP5ACTX8", 1)[1].split("Finland.", 1)[0]
    require(
        len(paragraph) < 180
        and all(term in paragraph for term in ("BAA-1857", "23137", "tundra soil", "Kilpisjärvi"))
        and "Finland." in page.split("MP5ACTX8", 1)[1],
        "Type-strain passage differs",
    )
    return dict(
        doi=DOI,
        pmid="22058325",
        title=record["title"],
        pdf_sha256=PDF,
        pdf_bytes=243997,
        canonical_record_sha256=RECORD,
        pdf_page=8,
        printed_page=2104,
        passage="Left-column type-strain paragraph continuing the G. mallensis account. "
        "It identifies MP5ACTX8T, ATCC BAA-1857T and DSM 23137T, and reports "
        "the isolate's origin as tundra soil at Kilpisjärvi, Finland.",
        reading_extent="Targeted native text. The article bytes stay in the local library.",
    )


def census_check(root, physical):
    prior = checked_file(root / "task104-census-237-20261211/handoff/exact-728.tsv", LEDGER)
    codes = checked_file(
        root / "pr410-task104-scheduling-257-20261211/exclusions-732.txt", EXCLUDED
    )
    rows = [line.split("\t") for line in prior.decode().splitlines()]
    prior_ordinals = {int(row[0]) for row in rows}
    excluded = set(map(int, codes.splitlines()))
    require(
        len(rows) == 728
        and len(excluded) == 732
        and prior_ordinals <= excluded
        and 3071896 in prior_ordinals
        and ORDINAL not in excluded,
        "Case already in the dated census or scheduling exclusion",
    )
    for i, field in enumerate(("ordinal", "occurrence_id", "row_sha256")):
        require(
            str(physical[field]) not in {r[i] for r in rows}, "Prior physical identity overlaps"
        )
    return dict(
        ledger_sha256=LEDGER,
        scheduling_sha256=EXCLUDED,
        exact_originals=len(rows),
        excluded_ordinals=len(excluded),
        pilot_3071896_in_census=3071896 in prior_ordinals,
        selection="Prospective only. Current reservation and assessor dispatch belong to M5.",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "library", "physical", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    source = json.loads(
        gzip.decompress(
            checked_file(
                args.root / "bacdive-environment-quality-citations-20261211/full.json.gz", SOURCE
            )
        )
    )
    (target,) = (row for row in source["rows"] if row["ordinal"] == ORDINAL)
    (physical,) = json.loads(checked_file(args.physical, PHYSICAL))["rows"]
    require(
        physical["eligible"] is True
        and all(
            not physical[k] for k in ("already_observed", "historical_overlap", "frozen_overlap")
        )
        and all(physical[k] == target[k] for k in ("ordinal", "occurrence_id", "row_sha256")),
        "Ineligible or different physical original",
    )
    census = census_check(args.root, physical)
    (cell,) = target["matching_raw_cells"]
    (producer,) = target["producer_ordinals_and_sha256"]
    (record,) = [
        r for i, r in iter_records(args.kg / "data/raw/bacdive_strains.json") if i == INDEX
    ]
    require(
        target["record_indices"] == [INDEX]
        and target["bacdive_id"] == record["General"]["BacDive-ID"] == 22899,
        "Wrong BacDive record",
    )
    category = record[SECTION][GROUP][1]
    siblings = record[SECTION]["isolation"]
    context = source["records"][str(INDEX)]
    (sibling,) = (
        p
        for p in context["sibling_isolation_references"]
        if p["parent_pointer"] == f"/{INDEX}/{SECTION}/isolation/1"
    )
    (binding,) = sibling["reference_bindings"]
    ref_path = f"/{INDEX}/Reference/2"
    ref = record["Reference"][2]
    require(
        cell["field_pointer"] == f"/{INDEX}/{SECTION}/{GROUP}/1/Cat2"
        and not cell["reference_bindings"]
        and "@ref" not in category
        and binding == {"reference_id": "26596", "candidate_items": [ref_path]}
        and str(siblings[1]["@ref"]) == str(ref["@id"]) == "26596"
        and ref["doi/url"] == DOI
        and str(ref["pubmed"]) == "22058325",
        "The immediate category or separate descriptive reference differs",
    )
    rows = {
        "release.tsv": original_line(
            args.kg / "data/merged/20260929/merged-kg_edges.tsv",
            ORDINAL,
            target["row_sha256"],
            RELEASE_HEADER,
        ),
        "producer.tsv": original_line(
            args.kg / "data/transformed/bacdive/edges.tsv", *producer, PRODUCER_HEADER
        ),
    }
    fields = dict(
        raw_sha256=RAW_SHA,
        map_sha256=SOURCE,
        target=target,
        category_parent=category,
        isolation_descriptions=siblings,
        selected_sibling=sibling,
        selected_numbered_reference=ref,
        selected_numbered_reference_pointer=ref_path,
        source_role="The category cell and the descriptive isolation entry have different "
        "parents. The numbered citation belongs to isolation/1.",
    )
    files = {"neutral/" + name: data for name, data in rows.items()}
    files.update(
        {
            "neutral/source-fields.json": encode(fields),
            "neutral/article-locator.json": encode(article_pointer(args.library)),
            "operator/census-check.json": encode(census),
            "operator/physical-check.json": checked_file(args.physical, PHYSICAL),
        }
    )
    for name, content in files.items():
        destination = args.out / name
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        publish(destination, content, allow_identical=True)
    manifest = "".join(f"{digest(v)}  {k}\n" for k, v in sorted(files.items())).encode()
    publish(args.out / "PACKET.sha256", manifest, allow_identical=True)
    print(digest(manifest))


if __name__ == "__main__":
    main()
