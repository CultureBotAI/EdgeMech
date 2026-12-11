"""Read the physical MicrobeDecoder attribute cohort and its external bibliography.

EdgeMech #321, 2026-12-11. Inputs are the released TSV, selected-scope
bitmaps, integrated source CSV, producer definitions and pinned BacDive catalog.
Outputs contain record locators and citation roles. Trait values are not exported.
"""

import argparse
import ast
import csv
import gzip
import hashlib
import io
import json
import re
import sqlite3
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from lookup_release_bacdive_citations_20261209 import CATALOG, CATALOG_READBACK, SCOPE, checked
from plan_microbedecoder_assembly_locators_20261209 import CSV_SHA, POLICY, RECORD, id_disposition
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from summarize_bacdive_locator_join_20261209 import MEMBER, RAW, RELEASE, RELEASE_ROWS

UTILS = "a79c3fa15e4c2569c9912c7c13db281c402f138f9186799159f23505fe6b8e8b"
PRODUCER = "1117589b73fe05a448a0fb98e787bf94f826c27294f97b25d6c0987ca72c8fe5"
GSS = "31cb2ac2d4eaf965a92a02ad28a39cfece141f703b17815b4223ac091ea603f3"
RESOLVER = "2f82693dd4f121247b728cd9e51d31dd481691c3888b3955fdc89ea4db5dc250"
ADDITIONAL_HOLD = "424d2a22ab60ffed70656a82f5d919a38f6e05be219473a416283431874ed7a5"
PILOT = 7894574
PILOT_ROW_SHA = "704c700fb0b6b8523e20899622ef23a81824b85dc991f989fa351b88717c891f"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def native_inputs(args):
    checked(args.producer, PRODUCER)
    tree = ast.parse(checked(args.utils, UTILS))
    (values,) = [node.value for node in tree.body if isinstance(node, ast.AnnAssign)
                 and isinstance(node.target, ast.Name) and node.target.id == "BACDIVE_SNAPSHOT_COLUMNS"]
    columns = set(ast.literal_eval(values))
    with ZipFile(args.csv_zip) as archive:
        require(archive.namelist().count("database.csv") == 1, "Ambiguous CSV member")
        raw = archive.read("database.csv")
    require(digest(raw) == CSV_SHA, "Wrong integrated source member")
    records = {}
    with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8", errors="surrogateescape", newline="") as text:
        reader = csv.DictReader(text)
        fields = reader.fieldnames
        require(fields and len(set(fields)) == len(fields) and columns | {"BacDive_ID", "LPSN_ID"} <= set(fields),
                "Missing or ambiguous metadata headers")
        for n, row in enumerate(reader, 1):
            require(None not in row and None not in row.values(), "Wrong CSV record width")
            records[n] = (row["BacDive_ID"], row["LPSN_ID"])
    policy = json.loads(checked(args.policy, POLICY))
    require(policy["source_sha256"] == CSV_SHA and policy["source_records"] == len(records), "Wrong ID policy")
    holds = {(r["ordinal"], str(r["bacdive_id"])) for r in policy["decisions"]
             if r["disposition"] == "quarantine_contradicted_record_join"}
    (corrected,) = json.loads(gzip.decompress(checked(args.additional_hold, ADDITIONAL_HOLD)))["release_occurrences"]
    require(corrected["citation_record_basis"] == "reviewed_strain_correction", "Unexpected separate correction")
    holds.add((corrected["native_row"], str(corrected["bacdive_id"])))
    require(policy["lpsn_gss_reviewed_sha256"] == GSS, "Different reviewed GSS table")
    with io.TextIOWrapper(io.BytesIO(checked(args.gss, GSS)), encoding="utf-8", newline="") as stream:
        gss = {r["record_no"].strip(): r for r in csv.DictReader(stream) if r["record_no"].strip()}
    # Use the reviewed September function from the same bytes that are hashed.
    definitions = {}
    exec(compile(checked(args.resolver, RESOLVER), "<pinned LPSN resolver>", "exec"), definitions)
    accepted = definitions["resolve_accepted_records"](gss)
    return records, columns, holds, accepted


def classify_record(locator, subject, native, holds, records_by_id, accepted):
    match = RECORD.fullmatch(locator)
    pos = int(match[1]) if match else None
    if pos not in native:
        return pos, "", "unresolved_source_record", "unresolved_subject"
    cell, lpsn = native[pos]
    id_state = id_disposition(cell)
    effective = accepted.get(lpsn, lpsn)
    subject_matches = bool(lpsn) and subject == "lpsn:" + effective
    subject_role = ("literal_lpsn_subject_match" if effective == lpsn else "accepted_lpsn_subject_match"
                    ) if subject_matches else "unresolved_subject"
    if id_state != "single_decimal_bacdive_id":
        return pos, "", id_state, subject_role
    if (pos, cell) in holds:
        state = "contradicted_id_held"
    elif not subject_matches:
        state = "unconfirmed_source_subject"
    else:
        matches = records_by_id.get(int(cell), [])
        state = "unique_external_record" if len(matches) == 1 else (
            "ambiguous_external_record" if matches else "external_record_missing")
    return pos, cell if state == "unique_external_record" else "", state, subject_role


def physical(args, phase, native, columns, holds, accepted, records_by_id):
    release = json.loads(checked(args.release / "manifest.json", RELEASE))
    metadata = release["members"]["merged-kg_edges.tsv"]
    scope = json.loads(checked(args.scope / "selected-scope-manifest.json", SCOPE))
    require((scope["edge_member_sha256"], scope["release_manifest_sha256"], scope["occurrences"])
            == (metadata["sha256"], RELEASE, metadata["rows"]) == (MEMBER, RELEASE, RELEASE_ROWS),
            "Wrong release/eligibility scope")
    counts, states, weights = Counter(), Counter(), Counter()
    source_rows, cited_ids = set(), set()
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(["ordinal", "release_row_sha256", "native_record", "bacdive_id", "record_status"])
    hasher, next_ordinal = hashlib.sha256(), 1
    control = None
    with (args.release / "merged-kg_edges.tsv").open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        names = header.rstrip(b"\r\n").decode().split("\t")
        require(len(names) == len(set(names)) and names[:5] ==
                ["subject", "predicate", "object", "relation", "primary_knowledge_source"], "Wrong release columns")
        for p in scope["partitions"]:
            require(p["first"] == next_ordinal, "Nonconsecutive scope partition")
            bits = zlib.decompress(checked(args.scope / p["file"], p["sha256"]))
            width = p["last"] - p["first"] + 1
            require(digest(bits) == p["bitmap_sha256"] and len(bits) == (width + 7) // 8,
                    "Different eligibility bitmap")
            for offset, n in enumerate(range(p["first"], p["last"] + 1)):
                line = next(stream)
                hasher.update(line)
                if phase == "pilot" and n != PILOT:
                    continue
                lead = line.split(b"\t", 5)
                if lead[1] != b"biolink:has_attribute" or lead[4] != b"infores:microbedecoder":
                    continue
                counts["physical_pair"] += 1
                if not (bits[offset // 8] & (1 << (offset % 8))):
                    counts["ineligible_pair"] += 1
                    continue
                counts["eligible"] += 1
                values = line.rstrip(b"\r\n").decode("utf-8").split("\t")
                edge = dict(zip(names, values, strict=True))
                pos, key, state, subject_role = classify_record(edge["source_record"], edge["subject"],
                                                                native, holds, records_by_id, accepted)
                states[state] += 1
                if pos in native:
                    counts["exact_native_locator"] += 1
                    source_rows.add(pos)
                counts[subject_role] += 1
                if state == "unique_external_record":
                    weights[int(key)] += 1
                snapshot = edge["source_column"] in columns and pos in native
                counts["producer_snapshot_column"] += int(snapshot)
                supplied = {k: bool(edge[k]) for k in ("publications", "source_citation", "source_citation_base64")}
                for field, present in supplied.items():
                    counts["nonempty_" + field] += int(present)
                for token in edge["publications"].split("|"):
                    if token:
                        require(re.fullmatch(r"(?i:doi:10\.[0-9]{4,9}/\S+|pmid:[0-9]+)", token),
                                "Nonempty release publication requires separate token review")
                        cited_ids.add(token)
                if snapshot and not any(supplied.values()):
                    counts["no_field_citation_in_snapshot_emission"] += 1
                else:
                    counts["field_citation_link_unresolved"] += 1
                row = [n, digest(line), pos or "", key, state]
                writer.writerow(row)
                if n == PILOT:
                    require(row == [PILOT, PILOT_ROW_SHA, 9508, "6510", "unique_external_record"] and snapshot
                            and not any(supplied.values()), "Physical or bibliographic control differs")
                    control = row
            next_ordinal = p["last"] + 1
        require(not stream.read(1) and next_ordinal == RELEASE_ROWS + 1 and hasher.hexdigest() == MEMBER,
                "Incomplete or changed physical member")
    require(control is not None and sum(states.values()) == counts["eligible"], "Missing pilot or eligible row")
    result = {"counts": dict(counts), "record_statuses": dict(states), "distinct_source_records": len(source_rows),
              "release_publication_tokens": sorted(cited_ids), "control": control}
    return result, buf.getvalue().encode(), weights


def external_roles(db, weights):
    db.execute("CREATE TEMP TABLE selected_ids (id INTEGER PRIMARY KEY)")
    db.executemany("INSERT INTO selected_ids VALUES (?)", [(key,) for key in weights])
    query = """SELECT r.bacdive_id, r.record_index, d.role, d.normalized_doi
               FROM selected_ids s JOIN records r ON r.bacdive_id=s.id
               JOIN doi_occurrences d ON d.record_index=r.record_index
               WHERE d.role IN ('reference_doi','bibliography_doi','record_doi')
               ORDER BY r.bacdive_id,d.role,d.normalized_doi"""
    by_role = defaultdict(lambda: {"occurrences": 0, "ids": set(), "keys": set()})
    links = io.StringIO()
    tsv = csv.writer(links, delimiter="\t", lineterminator="\n")
    tsv.writerow(["external_bacdive_id", "raw_record_index", "external_role", "doi", "native_doi_occurrences"])
    counts = Counter(db.execute(query))
    db.execute("DROP TABLE selected_ids")
    pilot_roles = Counter()
    for (key, index, role, doi), multiplicity in sorted(counts.items()):
        if role == "record_doi" and re.fullmatch(rf"10\.13145/bacdive{key}\.[0-9]{{8}}\.[0-9]+(?:\.[0-9]+)?", doi):
            role = "same_id_record_version_doi"
        totals = by_role[role]
        totals["occurrences"] += multiplicity
        totals["keys"].add(doi)
        totals["ids"].add(key)
        tsv.writerow([key, index, role, doi, multiplicity])
        if key == 6510:
            pilot_roles[role] += multiplicity
    summary = {k: {"catalog_mentions": v["occurrences"], "distinct_dois": len(v["keys"]),
                   "distinct_bacdive_ids": len(v["ids"]), "physical_originals": sum(weights[i] for i in v["ids"])}
               for k, v in sorted(by_role.items())}
    return summary, dict(pilot_roles), links.getvalue().encode()


def measure(args, phase, sources, db, ids):
    result, roster, weights = physical(args, phase, *sources, ids)
    roles, control_roles, external = external_roles(db, weights)
    require(control_roles == {"reference_doi": 3, "bibliography_doi": 1, "same_id_record_version_doi": 1},
            "Catalog control differs")
    outputs = {"originals.tsv.gz": gzip.compress(roster, mtime=0), "external-record-dois.tsv.gz": gzip.compress(external, mtime=0)}
    result.update(phase=phase, release_manifest_sha256=RELEASE, release_member_sha256=MEMBER,
                  native_csv_sha256=CSV_SHA, scope_sha256=SCOPE, catalog_sha256=CATALOG,
                  catalog_readback_sha256=CATALOG_READBACK, raw_bacdive_sha256=RAW, producer_sha256=PRODUCER,
                  source_definitions_sha256=UTILS, later_join_policy_sha256=POLICY,
                  separate_correction_sha256=ADDITIONAL_HOLD, gss_sha256=GSS, resolver_sha256=RESOLVER,
                  unique_external_ids=len(weights),
                  external_roles=roles, control_roles=control_roles,
                  outputs={name: digest(value) for name, value in outputs.items()})
    return result, outputs


def verify_pilot(directory, sha, result, outputs):
    require(sha and checked(directory / "summary.json", sha) == encoded(result)
            and result["phase"] == "pilot" and set(outputs) == {"originals.tsv.gz", "external-record-dois.tsv.gz"},
            "Saved pilot or output set differs")
    for name, value in outputs.items():
        require((directory / name).read_bytes() == value, "Saved pilot member differs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("release", "scope", "csv-zip", "catalog", "catalog-readback", "utils", "producer", "policy",
                 "additional-hold", "resolver", "gss", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot-sha")
    args = parser.parse_args()
    require(args.phase == "pilot" or args.pilot_sha, "Full comparison requires a verified pilot")
    sources = native_inputs(args)
    receipt = json.loads(checked(args.catalog_readback, CATALOG_READBACK))
    require((receipt["catalog_sha256"], receipt["raw_sha256"]) == (CATALOG, RAW), "Wrong catalog readback")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        ids = defaultdict(list)
        for index, key in db.execute("SELECT record_index, bacdive_id FROM records"):
            ids[key].append(index)
        result, outputs = measure(args, "pilot", sources, db, ids)
        if args.phase == "full":
            verify_pilot(args.out / "pilot", args.pilot_sha, result, outputs)
            pilot = result
            result, outputs = measure(args, "full", sources, db, ids)
            require(result["control"] == pilot["control"] and result["control_roles"] == pilot["control_roles"]
                    and result["counts"]["eligible"] == 367050, "Control or prior denominator differs")
    for name, value in outputs.items():
        save_once(args.out / args.phase / name, value)
    save_once(args.out / args.phase / "summary.json", encoded(result))


if __name__ == "__main__":
    main()
