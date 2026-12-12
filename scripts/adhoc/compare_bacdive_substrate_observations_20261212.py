"""Project the two Tolumonas type strains' native substrate fields and release owners.

EdgeMech #321, 2026-12-12. Offline inputs: BacDive array, signed METPO mapping,
September release, physical census, eligibility bitmap and retained owner roster.
Output: one TSV row per source observation, its exact release witnesses, and counts.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import tempfile
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq
from edge_recanary_20261113.source_extract import array_records
from prepare_bacdive_citation_20261208 import RAW_SHA, digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

CASES = {206: (294, "Tolumonas auensis"), 207: (295, "Tolumonas osonensis")}
SECTION = "Physiology and metabolism"
BLOCK = "metabolite utilization"
ACTIVITY = "utilization activity"
CONTROL = 6709678
PILOT = "/207/Physiology and metabolism/metabolite utilization/39"
PILOT_ROW = "ba3b6a6eb3eb5ae5007f3e24c1d2dee6e5cd5c16ff97e029ebfd7abb527f0527"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
MAPPING = "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63"
SCOPE = (
    "selected-review-scope-v1/selected-scope-manifest.json",
    "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
)
OWNERS = (
    "release-publication-reference-owners-20261212/full.jsonl.gz",
    "d7143feb45f649e7b2043a668d06653622c920907754caab2f4a5cec71c1ebea",
)
PRIOR = (
    "bacdive-aerobic-catabolism-light-growth-779-20261212/full.tsv",
    "ea3eb7f76f967ffc5eda95807973a64a2759803160e39dbd2003d4818f23b1ad",
)
LEDGER = (
    "task180-census-288-20261212/handoff/exact-779.tsv",
    "4f1b22c94b91ea2cbbabef38e820f90dab1e8c8bc2edcddc081783e7eb6ed94b",
)


def checked(path, pin):
    raw = path.read_bytes()
    require(digest(raw) == pin, f"Input digest differs: {path}")
    return raw


def read_tsv(raw):
    return csv.DictReader(io.StringIO(raw.decode()), delimiter="\t")


def predicate_map(raw):
    """Read explicit per-sign synonym rows in the retained local METPO template."""
    result = {}
    for row in read_tsv(raw):
        if row["assay outcome"] not in ("+", "-") or not row["ID"].startswith("METPO:"):
            continue
        for token in row["synonym property and value TUPLES"].split("|"):
            match = re.search(r"'([^']+)'", token)
            if match:
                key = (match[1], row["assay outcome"])
                require(key not in result or result[key] == row["ID"], "Conflicting signed mapping")
                result[key] = row["ID"]
    return result


def project(index, record, mapping, pilot):
    bacdive, species = CASES[index]
    ident = record["Name and taxonomic classification"]
    require(
        (record["General"]["BacDive-ID"], ident["species"], ident["type strain"])
        == (bacdive, species, "yes"),
        "Native strain identity differs",
    )
    refs = defaultdict(list)
    for i, item in enumerate(record["Reference"]):
        refs[str(item["@id"])].append(
            {
                "pointer": f"/{index}/Reference/{i}",
                "id": item["@id"],
                "doi_url": item.get("doi/url"),
                "pmid": item.get("pubmed"),
                "title": item.get("title"),
            }
        )
    section = record[SECTION]
    rows = []
    for i, item in enumerate(section[BLOCK]):
        ptr = f"/{index}/{SECTION}/{BLOCK}/{i}"
        if pilot and ptr != PILOT:
            continue
        value = item.get("@ref")
        ids = value if isinstance(value, list) else ([] if value is None else [value])
        refs_here = [ref for number in ids for ref in refs[str(number)]]
        condition = item.get("kind of utilization tested")
        activity = item.get(ACTIVITY)
        chebi = item.get("Chebi-ID")
        rows.append(
            {
                "record_index": index,
                "bacdive_id": bacdive,
                "species": species,
                "designation": ident.get("strain designation"),
                "type_strain": ident["type strain"],
                "culture_collection": record.get("External links", {}).get(
                    "culture collection no."
                ),
                "field_index": i,
                "field_pointer": ptr,
                "position": [
                    list(section).index(BLOCK),
                    i,
                    list(item).index(ACTIVITY) if ACTIVITY in item else None,
                ],
                "condition": condition,
                "activity": activity,
                "substrate": item.get("metabolite"),
                "chebi_raw": chebi,
                "reference_ids": ids,
                "numbered_references": refs_here,
                "mapped_predicate": mapping.get((condition, activity)),
                "release_witnesses": [],
            }
        )
    return rows


def native_rows(path, mapping, pilot):
    # The parser rereads a private, hashed snapshot, including when the original path changes.
    with tempfile.TemporaryDirectory(prefix="edgemech-substrates-") as temp:
        snapshot = Path(temp) / "native.json"
        sha = hashlib.sha256()
        with path.open("rb") as source, snapshot.open("xb") as target:
            while block := source.read(1024 * 1024):
                sha.update(block)
                target.write(block)
        require(sha.hexdigest() == RAW_SHA, "Native archive digest differs")
        rows = []
        for i, record in enumerate(array_records(snapshot)):
            if i in CASES and (not pilot or i == 207):
                rows.extend(project(i, record, mapping, pilot))
            if i == max(CASES):
                break
        require(
            {r["record_index"] for r in rows} == ({207} if pilot else set(CASES)),
            "Incomplete native selection",
        )
        return rows


def release_rows(path, rows, pilot):
    subjects = {f"kgmicrobe.strain:bacdive_{r['bacdive_id']}".encode() + b"\t" for r in rows}
    sha, selected = hashlib.sha256(), {}
    with path.open("rb") as source:
        header = source.readline()
        sha.update(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        prefixes = tuple(subjects)
        for ordinal, line in enumerate(source, 1):
            sha.update(line)
            if (not pilot or ordinal == CONTROL) and line.startswith(prefixes):
                row = dict(zip(columns, line.decode().rstrip("\r\n").split("\t"), strict=True))
                if row["primary_knowledge_source"] == "infores:bacdive":
                    selected[ordinal] = {"bytes": line, **row}
    require(sha.hexdigest() == MEMBER and bool(selected), "Physical release differs")
    return selected


def bind_census(census, root, released):
    directory = root / Path(SCOPE[0]).parent
    scope = json.loads(checked(root / SCOPE[0], SCOPE[1]))
    index = json.loads(checked(census / "census-manifest.json", CENSUS))
    require(
        index["source"]["edge_member_sha256"] == scope["edge_member_sha256"] == MEMBER,
        "Census or scope release differs",
    )
    done = set()
    for partition, shard in zip(index["partitions"], scope["partitions"], strict=True):
        first, last = partition["first_row"], partition["last_row"]
        needed = {n for n in released if first <= n <= last}
        if not needed:
            continue
        require((first, last) == (shard["first"], shard["last"]), "Partition interval differs")
        mask = zlib.decompress(checked(directory / shard["file"], shard["sha256"]))
        require(digest(mask) == shard["bitmap_sha256"], "Scope bitmap differs")
        data = io.BytesIO(checked(census / partition["path"], partition["sha256"]))
        for row in pq.read_table(
            data,
            columns=["row_number", "occurrence_id", "row_sha256", "source_row"],
            filters=[("row_number", "in", list(needed))],
        ).to_pylist():
            n = row["row_number"]
            require(
                n not in done
                and row["source_row"] == released[n]["bytes"]
                and digest(row["source_row"]) == row["row_sha256"],
                "Census occurrence differs",
            )
            done.add(n)
            released[n].update(
                occurrence_id=row["occurrence_id"],
                row_sha256=row["row_sha256"],
                eligible=bool(mask[(n - first) // 8] & (1 << ((n - first) % 8))),
            )
    require(done == set(released), "Physical census has missing or duplicate ordinals")


def owner_hits(root, released):
    hits = {}
    with gzip.GzipFile(fileobj=io.BytesIO(checked(root / OWNERS[0], OWNERS[1]))) as stream:
        for line in stream:
            owner = json.loads(line)
            n = owner["ordinal"]
            if n not in released:
                continue
            row = released[n]
            require(
                n not in hits
                and owner["row_sha256"] == row["row_sha256"]
                and owner["occurrence_id"] == row["occurrence_id"]
                and row["eligible"]
                and digest(row["publications"].encode()) == owner["complete_cell_sha256"]
                and "doi:" + owner["doi"] in row["publications"].lower().split("|"),
                "Duplicate or incompatible retained owner",
            )
            hits[n] = owner
    return hits


def attach(row, released, owners, ledger):
    subject = f"kgmicrobe.strain:bacdive_{row['bacdive_id']}"
    chebi = row["chebi_raw"]
    predicate = row["mapped_predicate"]
    candidates = [
        n
        for n, r in released.items()
        if chebi
        and predicate
        and r["subject"] == subject
        and r["object"] == f"CHEBI:{chebi}"
        and r["predicate"] == predicate
    ]
    eligible = [n for n in candidates if released[n]["eligible"]]
    witnesses = []
    for n in eligible:
        owner = owners.get(n)
        if not owner:
            continue
        matches = [
            hit
            for hit in owner["matched"]
            if hit["position"] == row["position"]
            and any(
                hit["item"] == ref["pointer"]
                and hit["ref"] == str(ref["id"])
                and (ref["doi_url"] or "").lower() == owner["doi"]
                for ref in row["numbered_references"]
            )
        ]
        if matches:
            physical = released[n]
            witnesses.append(
                {
                    "ordinal": n,
                    "occurrence_id": physical["occurrence_id"],
                    "row_sha256": physical["row_sha256"],
                    "predicate": physical["predicate"],
                    "object": physical["object"],
                    "publications": physical["publications"],
                    "owner_matches": matches,
                    "all_compatible_owner_positions": len(owner["matched"]),
                    "producer_lines": owner["producer_lines"],
                    "in_exact_779": n in ledger,
                }
            )
    if witnesses:
        status = "eligible_exact_position"
    elif not chebi:
        status = "missing_native_chebi"
    elif not predicate:
        status = "no_signed_predicate_mapping"
    elif not candidates:
        status = "mapped_tuple_absent_from_release"
    elif not eligible:
        status = "physical_tuple_excluded"
    else:
        status = "eligible_tuple_without_exact_position_witness"
    row.update(
        status=status,
        physical_tuple_count=len(candidates),
        eligible_tuple_count=len(eligible),
        release_witnesses=witnesses,
    )


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def tsv(rows):
    data = io.StringIO()
    writer = csv.DictWriter(data, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {k: json_text(v) if isinstance(v, (list, dict)) else v for k, v in row.items()}
        )
    return data.getvalue().encode()


def run(args):
    pilot = args.phase == "pilot"
    if not pilot:
        checked(
            args.out / "pilot.tsv",
            "bfffa16ab2dfb3b39a7ed2532239dac4fcf54ca5ecd0c15fb9ca6548e82da6bb",
        )
    mapping = predicate_map(checked(args.upstream / "data/raw/metpo-properties.tsv", MAPPING))
    rows = native_rows(args.upstream / "data/raw/bacdive_strains.json", mapping, pilot)
    released = release_rows(args.upstream / "data/merged/20260929/merged-kg_edges.tsv", rows, pilot)
    bind_census(args.census, args.root, released)
    owners = owner_hits(args.root, released)
    ledger = {
        int(n): (urn, sha)
        for n, urn, sha, _ in csv.reader(
            io.StringIO(checked(args.root / LEDGER[0], LEDGER[1]).decode()), delimiter="\t"
        )
    }
    require(len(ledger) == 779, "Dated ledger differs")
    for n in ledger.keys() & released.keys():
        require(
            ledger[n] == (released[n]["occurrence_id"], released[n]["row_sha256"]),
            "Historical release identity differs",
        )
    for row in rows:
        attach(row, released, owners, ledger)
    prior = {
        int(r["ordinal"]): r
        for r in read_tsv(checked(args.root / PRIOR[0], PRIOR[1]))
        if r["predicate"] == "METPO:2000032" and (not pilot or int(r["ordinal"]) == CONTROL)
    }
    found = [
        (w["ordinal"], r, w)
        for r in rows
        for w in r["release_witnesses"]
        if w["predicate"] == "METPO:2000032"
    ]
    require(
        len(found) == len(prior) == (1 if pilot else 48) and {n for n, _, _ in found} == set(prior),
        "Prior positive aerobic population differs",
    )
    for n, source, w in found:
        old = prior[n]
        require(
            old["row_sha256"] == w["row_sha256"]
            and old["occurrence_id"] == w["occurrence_id"]
            and old["raw_field_pointer"] == source["field_pointer"]
            and old["object"] == w["object"]
            and any(
                h["ref"] == old["reference_id"] and h["item"] == old["numbered_item_pointer"]
                for h in w["owner_matches"]
            ),
            "Prior aerobic source differs",
        )
    (control,) = [r for r in rows if r["field_pointer"] == PILOT]
    require(
        [w["row_sha256"] for w in control["release_witnesses"]] == [PILOT_ROW],
        "Pilot physical row differs",
    )
    control_bytes = tsv([control])
    if pilot:
        save_once(args.out / "pilot.tsv", control_bytes)
        return
    require((args.out / "pilot.tsv").read_bytes() == control_bytes, "Persisted pilot differs")
    ordinals = [w["ordinal"] for r in rows for w in r["release_witnesses"]]
    counts = Counter((r["bacdive_id"], r["condition"], r["activity"], r["status"]) for r in rows)
    summary = {
        "source_observations": len(rows),
        "distinct_physical_originals": len(set(ordinals)),
        "source_to_occurrence_links": len(ordinals),
        "subject_primary_source_release_rows": len(released),
        "represented_in_exact_779": sorted(ledger.keys() & set(ordinals)),
        "prior_aerobic_originals_reproduced": len(found),
        "statuses": dict(Counter(r["status"] for r in rows)),
        "groups": [
            {"bacdive_id": s, "condition": c, "activity": a, "status": status, "observations": v}
            for (s, c, a, status), v in sorted(counts.items(), key=lambda item: str(item[0]))
        ],
    }
    save_once(args.out / "observations.tsv", tsv(rows))
    save_once(
        args.out / "summary.json",
        (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode(),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    for arg in ("root", "upstream", "census", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    run(p.parse_args())


if __name__ == "__main__":
    main()
