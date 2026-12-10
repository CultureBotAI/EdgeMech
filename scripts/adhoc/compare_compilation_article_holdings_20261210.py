"""Join three reviewed compilation citation cohorts to dated two-host holdings, 2026-12-10.

Read only pinned local inputs. Publish a private one-original control or its checked full
successor with citation paths, same-record bibliography and distinct availability scopes.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import (
    HOSTS,
    MENTIONS,
    ROSTER,
    SHA256,
    body_records,
    validate_holdings,
)
from compiled_shape_article_rows_20261210 import shape_rows
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PINS = {
    "shape": "344725c90b4ce5e4c0ebe85a387081aaeec8cc1287367cfd2c06af51ec22fea4",
    "spelling": "4fce355c8841d2686806f591205e42b8f9d8d19626ebc4a405f22d048fe3d5f6",
    "compact": "905dc717d7034cd0453ef59276de32e4eabd99264a4e60fc3d4b8bc1d5bffaf5",
    "gram": "3cc81fef55939a67feab5df73f32f1446dfc543481fa1813fab42595e1ff5c74",
    "motility": "b10e8cc2d737b73d56c4684b287943e779dac584b5fcb952fbf3ce7ebbfe6981",
    "dataset": "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26",
    "roster": ROSTER,
    "mentions": MENTIONS,
    "holdings": "ff530dc1c4aef3b48b44b4f1f82402d6c4a5beae0ba6ede8a64ddcb8f52f61f5",
    "m1": "d5cc7d4e7312589d68043e6caa954919c31fc34b5a70faee8b5567c97808fa4b",
    "m5": "a749ed6274a1cc6387b806edd89b9b5d3a456b23e2b88268625a28ea7d27ed9a",
}
SIZES = {"shape": 3702, "gram": 3851, "motility": 3601}
OID_PREFIX = "urn:kg-microbe:occurrence:v1:"
COMPILER = "10.1128/msphere.00237-17"


def signed_row(r, family):
    if family == "gram":
        trace = r["trace"]
        n, row_sha = trace["original"]["ordinal"], trace["original"]["row_sha256"]
        witness = trace["identity_witness"]
        number = witness["dataset_row"] if witness else None
        fields = next((c["fields"] for c in trace["candidates"] if c["data_row"] == number), {})
        literal = fields.get("article doi")
        comparison = trace["dataset_gram_comparison"]
        doi = trace["same_sign_article_lead"]
        tier = "strict" if doi else ("same_trait_no_doi" if comparison == "matches_compilation_owned_sign"
                                     else "unresolved")
        refs = trace["independent_raw_roles_for_article"]
        links = trace["compilation_links"]
        reason = trace["identity_status"] + "/" + comparison
    else:
        n, row_sha = r["ordinal"], r["row_sha256"]
        number, literal = r["qualified_dataset_row"], r["literal_dataset_doi_cell"]
        comparison, doi = r["comparison"], r["identity_linked_doi"]
        tier = {"same_sign": "strict" if doi else "same_trait_no_doi",
                "named_movement_mode": "named_movement_mode", "structure_only": "structure_only",
                "unresolved_identity": "unresolved"}.get(comparison, comparison)
        if tier == "strict":
            require(doi == r["same_sign_article_lead"], "Signed article lead differs")
        refs, links = r["raw_mentions_for_identity_linked_article"], r["compilation_links"]
        reason = r["identity_status"] + "/" + comparison
    require(links and all(any(m["normalized_doi"] == COMPILER for m in link["mentions"]) for link in links),
            "Missing own-field compilation citation")
    corroborated = any(m["role"] == "bibliography_doi" and m["normalized_doi"] == doi for m in refs)
    return {"ordinal": n, "occurrence_id": r["occurrence_id"], "row_sha256": row_sha, "family": family,
            "tier": tier, "article_doi": doi, "bibliography": ("present" if corroborated else "absent") if doi else "unassessed",
            "source_route": "signed_gram" if family == "gram" else "motility",
            "field_pointers": sorted({link["field"] for link in links}), "dataset_row": number,
            "dataset_article_cell": literal, "disposition": reason}


def native_article_cells(data):
    reader = csv.DictReader(io.StringIO(data.decode("latin-1"), newline=""), delimiter="\t")
    require(reader.fieldnames.count("article doi") == 1, "Missing or ambiguous native article column")
    return {n: row["article doi"] for n, row in enumerate(reader, 1)}


def validate_rows(rows, expected, native):
    require(Counter(r["family"] for r in rows) == expected, "Incomplete occurrence population")
    for id_key in ("ordinal", "occurrence_id"):
        require(len({r[id_key] for r in rows}) == len(rows), "Repeated occurrence")
    for row in rows:
        oid = row["occurrence_id"]
        require(type(row["ordinal"]) is int and row["ordinal"] > 0 and oid.startswith(OID_PREFIX)
                and SHA256.fullmatch(oid[len(OID_PREFIX):]) and SHA256.fullmatch(row["row_sha256"]),
                "Invalid release occurrence identity")
        key = row["article_doi"]
        if key is None:
            require(row["tier"] != "strict", "Strict article without DOI")
            continue
        pointers = row["field_pointers"]
        require(pointers and all(re.match(r"^/[0-9]+/", p) for p in pointers), "Missing raw field pointer")
        indices = {int(p.split("/")[1]) for p in pointers}
        require(len(indices) == 1, "Article field pointers cross raw records")
        row["raw_record_index"], = indices
        cell = native[row["dataset_row"]]
        require(row["dataset_article_cell"] == cell, "Native article cell differs")
        normalized = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", cell.strip(), flags=re.I).lower()
        require(key == normalized and key != COMPILER, "Article DOI differs from its native cell")


def bibliography(rows, mention_bytes):
    wanted = {(r["raw_record_index"], r["article_doi"]) for r in rows if r["article_doi"]}
    witnesses = defaultdict(list)
    columns = ["record_index", "normalized_doi", "role", "pointer"]
    for batch in pq.ParquetFile(pa.BufferReader(mention_bytes)).iter_batches(columns=columns):
        for idx, key, role, pointer in zip(*(col.to_pylist() for col in batch.columns), strict=True):
            if role == "bibliography_doi" and (idx, key) in wanted:
                require(pointer.startswith(f"/{idx}/"), "Bibliography pointer crosses records")
                witnesses[idx, key].append(pointer)
    return witnesses


def host_intervals(inputs, holdings):
    validate_holdings(holdings)
    intervals = {}
    for host in HOSTS:
        record = json.loads(inputs[host])
        require(holdings[f"{host}_measurement_sha256"] == digest(inputs[host])
                and record["host"] == host and record["roster_sha256"] == ROSTER
                and record["selected_roster_keys"] == 84671 and record["only_doi"] is None,
                "Host measurement differs from bound report")
        intervals[host] = {field: record[field] for field in ("started", "finished")}
    return intervals


def match_holdings(key, roster, holdings):
    if key not in roster:
        return {"status": "outside_measured_roster", "body_records": None}
    source = holdings["resources"].get(key, {host: [] for host in HOSTS})
    records = {host: body_records(source[host]) for host in HOSTS}
    hosts = "+".join(host for host in HOSTS if records[host])
    return {"status": hosts or "measured_no_body", "body_records": records}


def summarize(rows):
    out = {}
    for tier in sorted({r["tier"] for r in rows}):
        members = [r for r in rows if r["tier"] == tier]
        groups = defaultdict(list)
        for row in members:
            groups[row["availability"], row["bibliography_verified"]].append(row)
        out[tier] = {"originals": len(members), "keys": len({r["article_doi"] for r in members if r["article_doi"]}),
                     "groups": [{"availability": status, "bibliography": bib, "originals": len(group),
                                 "keys": len({r["article_doi"] for r in group if r["article_doi"]})}
                                for (status, bib), group in sorted(groups.items())]}
    return out


def result(rows, roster, holdings, witnesses, times):
    bodies = {}
    for row in rows:
        key = row["article_doi"]
        if key is None:
            row.update(availability="no_qualified_article_key", bibliography_verified="not_applicable")
            continue
        refs = sorted(set(witnesses.get((row["raw_record_index"], key), ())))
        verified = "present" if refs else "absent"
        require(row["bibliography"] in {"unassessed", verified}, "Earlier bibliography evidence differs")
        row.update(bibliography_pointers=refs, bibliography_verified=verified)
        if key not in bodies:
            bodies[key] = match_holdings(key, roster, holdings)
        row["availability"] = bodies[key]["status"]
    return {"inputs": PINS, "host_measurements": times, "originals": rows, "article_holdings": bodies,
            "summary": summarize(rows), "families": {name: summarize([r for r in rows if r["family"] == name])
                                                    for name in SIZES},
            "scientific_assessments_added": 0, "calibration_credit_added": 0, "production_credit_added": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*PINS, "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot-ordinal", type=int)
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    inputs = {key: checked_file(getattr(args, key), pin) for key, pin in PINS.items()}
    holdings = json.loads(inputs["holdings"])
    times = host_intervals(inputs, holdings)
    roster = set(gzip.decompress(inputs["roster"]).decode().splitlines())
    require(len(roster) == 84671 and set(holdings["resources"]) <= roster, "Incomplete measured roster")
    rows = list(shape_rows(inputs["shape"], json.loads(inputs["spelling"]), json.loads(inputs["compact"]),
                           ordinal=args.pilot_ordinal))
    for family in ("gram", "motility"):
        for r in json.loads(gzip.decompress(inputs[family]))["occurrences"]:
            n = r["trace"]["original"]["ordinal"] if family == "gram" else r["ordinal"]
            if args.pilot_ordinal is None or args.pilot_ordinal == n:
                rows.append(signed_row(r, family))
    rows.sort(key=lambda r: r["ordinal"])
    prior = args.verified_pilot.read_bytes() if args.verified_pilot else None
    if prior is None:
        require(len(rows) == 1 and rows[0]["ordinal"] == args.pilot_ordinal, "Expected one enrolled pilot")
    validate_rows(rows, Counter({rows[0]["family"]: 1}) if prior is None else SIZES,
                  native_article_cells(inputs["dataset"]))
    refs = bibliography(rows, inputs["mentions"])
    report = result(rows, roster, holdings, refs, times)
    pilot_ordinal = json.loads(prior)["originals"][0]["ordinal"] if prior is not None else args.pilot_ordinal
    pilot, = [r for r in rows if r["ordinal"] == pilot_ordinal]
    require(pilot["tier"] == "strict" and pilot["bibliography_verified"] == "present"
            and pilot["availability"] in {"m1", "m5", "m1+m5"}, "Pilot must exercise a bibliography-confirmed body")
    if prior is not None:
        require(encoded(result([pilot], roster, holdings, refs, times)) == prior, "Complete saved pilot differs")
        report["pilot_sha256"] = digest(prior)
    raw = encoded(report)
    publish(args.out, raw)
    print(digest(raw), len(rows), len(report["article_holdings"]))


if __name__ == "__main__":
    main()
