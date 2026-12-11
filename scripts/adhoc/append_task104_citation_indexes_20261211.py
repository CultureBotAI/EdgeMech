"""Append one Task104 citation report to the dated 236/727 indexes, 2026-12-11.

Inputs are frozen local M1 source-accounting files, a public final receipt and
the physical census. Outputs contain only private bibliographic metadata.
"""

import argparse
import csv
import io
import json
from pathlib import Path

from join_task103_citation_reports_727_20261211 import (
    PMID,
    checked,
    compact_tsv,
    digest,
    doi_literals,
    encoded,
    publish,
    raw_mentions,
    role_summary,
    triple,
)

OLD = "task103-citation-index-727-20261211"
AUTH = "task103-citation-attachment-236-20261211"
DEST = "task104-citation-attachment-237-20261211"
PACK = "bacdive-inferred-genus-sources-20261211/neutral-3422831"
REPORT = f"{DEST}/case-3422831.json"
LEDGER = "bacdive-literal-source-ledger-236-20261211/full.json.gz"
ELIGIBLE = "task104-census-237-20261211/physical-pilot.json"
PUBLIC = "18826db1e5626ccc9a113610070e9bbda12d6ebb785e34a48df1c02b36477e0a"
CENSUS_SHA256 = "009b3c53761a017b8e4754f6d35c6cc3e163db415d780203ff6536efd3ea27c8"
CASE = 3422831
VERSION = "10.13145/bacdive132750.20241212.9.2"
PINS = {
    REPORT: "6f982b294325e0fe7f7814605922f6a5826d86c33069a64cfb9125b048854471",
    ELIGIBLE: "10de92b230bf4d6f9df5ee5b024356392efa90e0e983808ba2aa319745d782f9",
    f"{PACK}/physical.json": "1984dc38d52e9ba6f6648ffb7d948513b97d04eded1f63938fbda030250b0555",
    f"{PACK}/native-fields.json": "f35db7783ab9f1c7ce407668ad6a3b78f1e631f141978d88623d21403983e9bd",
    f"{OLD}/index-727.json": "c0816b7de06ec56b8307c76c584255ae754b2f2998129ac832cb53e7eb138289",
    f"{OLD}/index-727.tsv": "439dd36d22c581e37f0a09925fde80597e2c0b136bdce88f80da11a941d78249",
    f"{OLD}/reports-727.sha256": "408bd045a025730cd12f5c352dbae12ab0c8227575f726f259c023045b4ef639",
    f"{OLD}/HANDOFF.sha256": "d4e96fc48da3ab36aec8a4d5b1f8a083dbf7a9d8f69e2124b263480a607fb387",
    f"{OLD}/SOURCE-ROLE-COUNT-UNIT-ADDENDUM.json": "3f90a6c48c2a9016fd15f869f82832d16a69babe1aaf43d0317ab5a8e690aca9",
    f"{AUTH}/case-index-236.tsv": "f8c2d66859a324d283a179a309b0777f01987e9cac20bbd01ddfd702441a7874",
    f"{AUTH}/resolved-236-relative.sha256": "c6a682924be9db191d6d43091655ac224696b83de72297e148ee91bf20927a14",
    f"{AUTH}/direct-counts.tsv": "bf41fbfe014b95c0615eec17e8c8a77c63f394a925539abe00e0e2dd89eaee92",
    LEDGER: "e68ba14bef02f55318cf6aed3231e55687ea31ea5bd53f5781c4ea23f8ff5554",
}


def require(value, message):
    if not value:
        raise ValueError(message)


def one_case(root, final_path):
    report = json.loads(checked(root / REPORT, PINS[REPORT]))
    checked(root / PACK / "release-doi-lookup.json", PINS[REPORT])
    physical = json.loads(checked(root / PACK / "physical.json", PINS[f"{PACK}/physical.json"]))
    fields = json.loads(
        checked(root / PACK / "native-fields.json", PINS[f"{PACK}/native-fields.json"])
    )
    final = json.loads(checked(final_path, PUBLIC))
    (eligibility,) = json.loads(checked(root / ELIGIBLE, PINS[ELIGIBLE]))["rows"]
    t = triple(report)
    raw = checked(root / PACK / "release-row.tsv", t[2])
    require(
        t[0] == CASE
        and all(triple(x) == t for x in (physical, final["case"]["identity"], eligibility))
        and eligibility["eligible"]
        and not eligibility["historical_overlap"]
        and not eligibility["frozen_overlap"]
        and report["scope_disposition"] == "eligible",
        "Physical/case scope differs",
    )
    require(
        raw == physical["source_row"].encode()
        and raw.split(b"\t")[4] == b"infores:bacdive"
        and not list(doi_literals(raw.decode()))
        and not PMID.search(raw.decode()),
        "Unsupported release identifier or source",
    )
    require(
        final["case"]["ordinary_completion_claimed"]
        and final["counts"]["ordinary_unique_originals_completed_and_accepted"] == 1,
        "Public ordinary completion missing",
    )
    mentions = list(raw_mentions(report))
    require(
        [(m["role"], m["normalized_doi"], m["pointer"]) for m in mentions]
        == [("record_doi", VERSION, "/55750/General/doi")]
        and fields["record_doi"] == VERSION,
        "Unexpected raw DOI roles",
    )
    (reference,) = fields["references"]
    require(
        reference["@id"] == fields["classification_ref"] == 24540
        and reference["doi/url"].startswith("https://www.dsmz.de/collection/catalogue/")
        and not list(doi_literals(reference["doi/url"])),
        "Unexpected field reference",
    )
    entry = {
        "ordinal": t[0],
        "occurrence_id": t[1],
        "row_sha256": t[2],
        "primary_knowledge_source": "infores:bacdive",
        "census_role": "authored",
        "report_group": "task104_authored_addition",
        "mode": "verified_existing_bytes",
        "record_resolution": report["record_resolution"],
        "report_path": REPORT,
        "report_sha256": PINS[REPORT],
        "release_literal_identifiers": [],
        **role_summary(mentions),
    }
    return {
        "entry": entry,
        "field_citation": {
            "classification_reference": 24540,
            "provider": "DSMZ catalogue",
            "locator": reference["doi/url"],
            "direct_article_dois": [],
            "record_version_doi": VERSION,
            "record_version_pointer": mentions[0]["pointer"],
        },
        "public_final_sha256": PUBLIC,
        "actual_personal_source_extent": final["case"]["actual_personal_source_extent"],
        "scientific_reviews_added_by_index": 0,
    }


def read_tsv(data):
    return list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))


def indexed(root, rows, manifest, name_key, checksum_key):
    mentions = []
    for row, line in zip(rows, manifest.decode().splitlines(), strict=True):
        sha, name = line.split("  ", 1)
        require(
            row[checksum_key] == sha and (name_key is None or row[name_key] == name),
            "Report pin differs from index",
        )
        report = json.loads(checked(root / name, sha))
        require(triple(report) == triple(row), "Report and index identify different cases")
        mentions.extend(
            report["raw_mentions"] if "raw_mentions" in report else raw_mentions(report)
        )
    return role_summary(mentions)


def run(root, public_final, verified_pilot, census):
    out = root / DEST

    def save(name, data):
        publish(out / name, data, allow_identical=True)

    pilot = one_case(root, public_final)
    if verified_pilot is None:
        save("pilot.json", encoded(pilot))
        return
    require(verified_pilot.read_bytes() == encoded(pilot), "Saved pilot differs")
    require(census is not None, "Missing physical census")
    pins = {name: checked(root / name, sha) for name, sha in PINS.items() if name != LEDGER}
    checked(root / LEDGER, PINS[LEDGER])
    prior = json.loads(pins[f"{OLD}/index-727.json"])
    row = pilot["entry"]
    rows = [*prior["originals"], row]
    physical = checked(census, CENSUS_SHA256)
    actual = {
        (int(n), u, h): role
        for n, u, h, role in (line.split("\t") for line in physical.decode().splitlines())
    }
    require(
        len(physical.splitlines()) == len(actual) == len(rows) == 728
        and actual == {triple(r): r["census_role"] for r in rows}
        and all(len({t[i] for t in actual}) == 728 for i in range(3)),
        "Physical census is not precisely the prior scope plus this case",
    )
    old_tsv = pins[f"{OLD}/index-727.tsv"]
    require(compact_tsv(prior["originals"]) == old_tsv, "Previous TSV differs")
    tab = compact_tsv(rows)
    require(tab.startswith(old_tsv), "Previous 727 rows changed")
    old_manifest = pins[f"{OLD}/reports-727.sha256"]
    all_manifest = old_manifest + f"{PINS[REPORT]}  {REPORT}\n".encode()
    aggregate = indexed(root, rows, all_manifest, "report_path", "report_sha256")
    auth_data = (
        pins[f"{AUTH}/case-index-236.tsv"]
        + (
            "\t".join(map(str, (*triple(row), "Task104", Path(REPORT).name, PINS[REPORT]))) + "\n"
        ).encode()
    )
    authored = read_tsv(auth_data)
    require(
        len(authored) == 237
        and {triple(r) for r in authored}
        == {t for t, role in actual.items() if role in {"authored", "authored_and_historical"}},
        "Authored census differs",
    )
    auth_manifest = (
        pins[f"{AUTH}/resolved-236-relative.sha256"]
        + f"{PINS[REPORT]}  {Path(REPORT).name}\n".encode()
    )
    auth_summary = indexed(out, authored, auth_manifest, None, "sha256")
    direct = pins[f"{AUTH}/direct-counts.tsv"]
    require(
        read_tsv(direct)
        == [
            dict(
                direct_originals="135",
                field_bindings="137",
                literal_doi_keys="37",
                acquisition_works="37",
            )
        ],
        "Unexpected prior direct counts",
    )
    result = {
        "originals": rows,
        "all_728": aggregate,
        "authored_237": auth_summary,
        "direct_field_counts": read_tsv(direct)[0],
        "inputs": PINS,
        "physical_census_sha256": digest(physical),
        "addition": pilot,
        "scientific_reviews_added": 0,
    }
    for name, data in (
        ("index-728.tsv", tab),
        ("reports-728.sha256", all_manifest),
        ("case-index-237.tsv", auth_data),
        ("resolved-237-relative.sha256", auth_manifest),
        ("direct-counts.tsv", direct),
        ("index-728.json", encoded(result)),
    ):
        save(name, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--public-final", type=Path, required=True)
    parser.add_argument("--physical-census", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pilot", action="store_true")
    group.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.public_final, args.verified_pilot, args.physical_census)
