"""Count prospective originals covering BacDive fields and citation records, EdgeMech, 2026-12-13.

Read one sealed census, its field maps and a frozen one-record-per-original
locator bridge. Write candidate field choices, record representatives and a
matching certificate. Outputs describe source coverage, not case admission.
"""

import argparse
import csv
import json
import tempfile
from collections import Counter, deque
from pathlib import Path

import duckdb
import pyarrow as pa
from compare_field_witness_groups_20261213 import (
    candidate_membership,
    census_rows,
    field_pairs,
    file_hash,
    pinned,
    read_plan,
    require,
    rows,
)
from field_match_native_positions import verify_position_sources
from kg_microbe_curation.identity import occurrence_id


def matching(graph):
    """Find augmenting paths and certify the result with an equal-size vertex cover."""
    left, right = {}, {}
    for start in sorted(graph):
        queue = deque([start])
        parents = {}
        seen = {start}
        while queue:
            work = queue.popleft()
            for record in graph[work]:
                if record in parents:
                    continue
                parents[record] = work
                if record not in right:
                    while record is not None:
                        work = parents[record]
                        old = left.get(work)
                        right[record] = work
                        left[work] = record
                        record = old
                    queue.clear()
                    break
                if right[record] not in seen:
                    seen.add(right[record])
                    queue.append(right[record])
    reachable = graph.keys() - left.keys()
    queue = deque(reachable)
    records = set()
    while queue:
        work = queue.popleft()
        for record in graph[work]:
            if record == left.get(work) or record in records:
                continue
            require(record in right, "Unmatched endpoint on an augmenting path")
            records.add(record)
            other = right[record]
            if other not in reachable:
                reachable.add(other)
                queue.append(other)
    works = graph.keys() - reachable
    require(len(works) + len(records) == len(left) == len(right), "Cover/matching size mismatch")
    require(all(w in works or r in records for w in graph for r in graph[w]), "Uncovered edge")
    return left, works, records


def write_table(path, header, data):
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(data)


def manifest_file_path(member):
    # Path discards a terminal slash or '/.', which requires a directory in a checksum manifest.
    require(str(member).rsplit("/", 1)[-1] not in {"", ".", ".."}, f"Expected a file member: {member}")
    return Path(member)


def sealed_inputs(directory, seal):
    """Verify the original manifest bytes and look up members by their lexical paths."""
    handoff = directory / "HANDOFF.sha256"
    require(file_hash(handoff) == seal, "Wrong census manifest")
    files = {}
    for line in handoff.read_text().splitlines():
        digest, member = line.split("  ", 1)
        path = manifest_file_path(member)
        require(path not in files, f"Repeated manifest member: {member}")
        files[path] = digest

    def read(member):
        path = manifest_file_path(member)
        return pinned(directory, {"file": path, "sha256": files[path]})

    return read


def read_records(path, census, baseline):
    needed, recorded, records, expected_counts = {}, {}, {}, {}
    seen_ids = set()
    for row in rows(path):
        record, index = int(row["bacdive_id"]), int(row["raw_index"])
        require(record not in seen_ids and index not in records, "Repeated native record")
        seen_ids.add(record)
        route = row["route"]
        require(
            route
            in {
                "documented_record",
                "documented_witness",
                "planned_field_record",
                "additional_record_witness",
            },
            f"Unknown record route: {route}",
        )
        ordinal = int(row["representative_ordinal"])
        identity = row["occurrence_id"], row["row_sha256"]
        records[index] = (record, route, ordinal)
        total = 0
        for series in ("literal", "pmid_with_doi", "pmid_unresolved", "title_item"):
            count = int(row[series])
            require(count >= 0, "Negative citation position count")
            if count:
                expected_counts[index, series] = count
                total += count
        require(total > 0, "Record has no citation positions")
        selected = row["planned_field_ordinals"]
        for number in selected.split("|") if selected else ():
            field_ordinal = int(number)
            require(
                field_ordinal in baseline and field_ordinal not in recorded,
                f"Unknown or repeated planned field original: {field_ordinal}",
            )
            recorded[field_ordinal] = record
        if route.startswith("documented_"):
            require(
                census.get(ordinal) == identity, "Documented representative differs from census"
            )
        else:
            require(ordinal not in census, "Prospective representative already enrolled")
            needed[record] = (ordinal, *identity)
    require(recorded.keys() == baseline.keys(), "Baseline field-to-record mapping is incomplete")
    return needed, recorded, records, expected_counts


def checked_source_positions(path, records, expected_counts):
    counts, numbered, works = Counter(), {}, set()
    for row in rows(path):
        index, record = int(row["raw_index"]), int(row["bacdive_id"])
        require(
            records[index] == (record, row["record_route"], int(row["representative_ordinal"])),
            f"Position and representative differ for raw record {index}",
        )
        series, doi = row["series"], row["doi"]
        if series == "pmid_item":
            series = "pmid_with_doi" if doi else "pmid_unresolved"
        counts[index, series] += 1
        if doi:
            works.add(doi)
        if row["series"] == "literal" and row["source_role"] == "reference_doi":
            key = row["pointer"], doi
            require(numbered.setdefault(key, record) == record, "Ambiguous numbered item")
    require(counts == expected_counts, "Per-record position counts differ")
    return numbered, sum(counts.values()), len(works)


def ranked_records(path, strict, identities, numbered):
    result = {}
    for row in rows(path):
        doi = row["doi"]
        if doi not in strict:
            continue
        ordinal = int(row["ordinal"])
        require(
            ordinal in strict[doi]
            and identities[ordinal] == (row["occurrence_id"], row["row_sha256"]),
            f"Ranked alternative is not a qualifying physical field: {ordinal}",
        )
        records = {numbered[pointer, doi] for pointer, _ in json.loads(row["numbered"])}
        require(len(records) == 1, f"Multiple or missing numbered source records: {ordinal}")
        (record,) = records
        require(result.setdefault(ordinal, record) == record, "Conflicting ranked record links")
    return result


def verify_physical_triples(release_pin, member, member_spec, identities):
    for ordinal, (occurrence, digest) in identities.items():
        require(0 < ordinal <= member_spec["rows"], f"Original outside release: {ordinal}")
        computed = occurrence_id(
            manifest_sha256=release_pin,
            member=member,
            member_sha256=member_spec["sha256"],
            row_number=ordinal,
            row_sha256=digest,
        )
        require(computed == occurrence, f"Row digest and frozen occurrence differ: {ordinal}")


def verify_documented_records(case_path, census, records, bridge):
    links = set()
    for row in rows(case_path):
        ordinal = int(row["ordinal"])
        require(
            census.get(ordinal) == (row["occurrence_id"], row["row_sha256"]),
            "Case record differs from census triple",
        )
        links.add((ordinal, int(row["bacdive_id"])))
    already_covered = {record for _, record in links} | {bridge[o] for o in census if o in bridge}
    for record, route, ordinal in records.values():
        if route == "documented_record":
            require((ordinal, record) in links, "Documented case has no link to this record")
        elif route == "documented_witness":
            require(bridge.get(ordinal) == record, "Documented witness has no native record link")
        else:
            require(record not in already_covered, "Prospective record already has a census link")


def verify_baseline_routes(deposits, ranked, chosen, recorded, numbered):
    observed = {}
    for path in (deposits, ranked):
        for row in rows(path):
            if path == ranked and row["rank"] != "1":
                continue
            ordinal, doi = int(row["ordinal"]), row["doi"]
            require(
                chosen.get(doi) == (ordinal, row["occurrence_id"], row["row_sha256"]),
                "Baseline source differs from chosen field",
            )
            if path == deposits:
                record = numbered[row["native_doi_path"], doi]
                require(record == int(row["bacdive_id"]), "Deposit has a different source record")
            else:
                record_ids = {numbered[ptr, doi] for ptr, _ in json.loads(row["numbered"])}
                require(len(record_ids) == 1, "Baseline ranked choice lacks a unique source record")
                (record,) = record_ids
            require(ordinal not in observed, "Duplicate baseline source locator")
            observed[ordinal] = record
    require(observed == recorded, "Planned record routes differ from the field source locators")


def read_bridge(args, identities):
    manifest, expected_hash = args.bridge_manifest, args.bridge_sha256
    require(file_hash(manifest) == expected_hash, "Wrong locator bridge manifest")
    spec = json.loads(manifest.read_text())
    require(file_hash(args.release_manifest) == args.release_sha256, "Wrong release manifest")
    member_spec = json.loads(args.release_manifest.read_text())["members"][args.release_member]
    require(
        (spec["release_manifest_sha256"], spec["edge_member_sha256"], spec["release_rows"])
        == (args.release_sha256, member_spec["sha256"], member_spec["rows"]),
        "Locator bridge declares a different release",
    )
    verify_physical_triples(args.release_sha256, args.release_member, member_spec, identities)
    require(
        spec["counts"]["multiple_strain_rows"] == 0, "Bridge links an original to several records"
    )
    require(spec["release_partition_count"] == spec["selected_partition_count"], "Partial bridge")
    path = pinned(
        args.root,
        {"file": manifest.parent.resolve() / "locators.parquet", "sha256": spec["sha256"]},
    )
    query = """
        SELECT DISTINCT row_number, occurrence_id, bacdive_id FROM read_parquet(?)
        SEMI JOIN selected ON row_number = selected.ordinal
        ORDER BY row_number, bacdive_id
    """
    found = {}
    with duckdb.connect() as conn:
        conn.register(
            "selected", pa.table({"ordinal": pa.array(sorted(identities), type=pa.int64())})
        )
        for ordinal, occurrence, record in conn.execute(query, [str(path)]).fetchall():
            require(occurrence == identities[ordinal][0], f"Bridge occurrence mismatch: {ordinal}")
            require(ordinal not in found, f"Multiple record links: {ordinal}")
            found[ordinal] = record
    return found


def position_input_paths(args, member, ledger, census):
    source_specs = json.loads(member(f"inputs-{len(census)}.json").read_text())
    source_paths = {}
    for name in (
        "ledger",
        "chosen",
        "case_records",
        "mentions",
        "pmid_items",
        "pmid_inventory",
        "roster",
        "witnesses",
        "deposits",
        "other",
    ):
        spec = source_specs[name]
        # Historical position manifests contain sibling paths with a literal ".." component.
        relative = (args.root / spec["path"]).resolve(strict=True).relative_to(args.root.resolve())
        source_paths[name] = pinned(args.root, {"file": relative, "sha256": spec["sha256"]})
    require(source_paths["ledger"].resolve() == ledger.resolve(), "Inconsistent census operands")
    choice_path = member("chosen.tsv")
    require(source_paths["chosen"].resolve() == choice_path.resolve(), "Inconsistent field choices")
    member(str(source_paths["case_records"].resolve().relative_to(args.census.resolve())))
    return source_paths


def run(args, out):
    member = sealed_inputs(args.census, args.handoff_sha256)
    field = json.loads(member("field/inputs.json").read_text())
    database, supplement, ledger = (
        pinned(args.root, field[k]) for k in ("map", "supplement", "census")
    )
    member(str(ledger.resolve().relative_to(args.census.resolve())))
    _, census = census_rows(ledger)
    source_paths = position_input_paths(args, member, ledger, census)
    choice_path = source_paths["chosen"]
    chosen, expected = read_plan(
        choice_path, member("field/full/work-witnesses.tsv.gz"), args.only_doi
    )
    strict, identities = candidate_membership(
        field_pairs(database, supplement, args.only_doi), chosen, expected, census
    )
    require(
        sum(map(len, strict.values())) == len(set().union(*strict.values())),
        "An outside original supports multiple outstanding works; simple matching does not apply",
    )
    baseline = {}
    baseline_by_work = {}
    for row in rows(choice_path):
        ordinal = int(row["ordinal"])
        require(
            ordinal not in baseline and ordinal not in census, "Non-distinct outside field choice"
        )
        baseline[ordinal] = (row["occurrence_id"], row["row_sha256"])
        baseline_by_work[row["doi"]] = (ordinal, *baseline[ordinal])
    needed, recorded, records, expected_counts = read_records(
        member("full/records.tsv"), census, baseline
    )
    position_path = member("full/positions.tsv")
    verify_position_sources(position_path, source_paths)
    numbered, positions, works = checked_source_positions(position_path, records, expected_counts)
    verify_baseline_routes(
        source_paths["deposits"], source_paths["other"], baseline_by_work, recorded, numbered
    )
    alternatives = ranked_records(source_paths["other"], strict, identities, numbered)
    for ordinal, value in baseline.items():
        require(
            identities.setdefault(ordinal, value) == value, f"Conflicting field choice: {ordinal}"
        )
    for ordinal, occurrence, digest in needed.values():
        require(
            identities.setdefault(ordinal, (occurrence, digest)) == (occurrence, digest),
            f"Representative identity differs from field map: {ordinal}",
        )
    bridge = read_bridge(args, identities)
    verify_documented_records(source_paths["case_records"], census, records, bridge)
    additional_source_links = 0
    for ordinal, record in recorded.items():
        additional_source_links += ordinal not in bridge
        require(
            bridge.setdefault(ordinal, record) == record, f"Bridge and source differ: {ordinal}"
        )
    ranked_only = 0
    for ordinal, record in alternatives.items():
        ranked_only += ordinal not in bridge
        require(
            bridge.setdefault(ordinal, record) == record, f"Ranked record link differs: {ordinal}"
        )
    require(
        all(bridge.get(triple[0]) == record for record, triple in needed.items()),
        "Prospective representative has no corresponding native or documented source locator",
    )

    graph = {}
    for work, ordinals in strict.items():
        edges = {}
        preferred = chosen[work][0]
        for ordinal in sorted(ordinals, key=lambda o: (o != preferred, o)):
            record = bridge.get(ordinal)
            if record in needed:
                edges.setdefault(record, ordinal)
        graph[work] = edges
    matched, cover_works, cover_records = matching(graph)
    field_choices, record_choices, selections = [], {}, set()
    for work in sorted(graph):
        ordinal = graph[work][matched[work]] if work in matched else chosen[work][0]
        field_choices.append((work, ordinal, *identities[ordinal]))
        selections.add(ordinal)
        record = bridge.get(ordinal)
        if record in needed:
            record_choices.setdefault(record, (ordinal, *identities[ordinal]))
    shared = len(record_choices)
    require(shared == len(matched), "Selected record count differs from maximum matching")
    for record, triple in needed.items():
        record_choices.setdefault(record, triple)
        selections.add(record_choices[record][0])
    minimum = len(needed) + len(graph) - len(matched)
    require(
        len(selections) == minimum, "Distinct physical choices differ from the certified minimum"
    )
    old_shared = {
        bridge[triple[0]] for triple in chosen.values() if bridge.get(triple[0]) in needed
    }
    write_table(
        out / "chosen.tsv", ["doi", "ordinal", "occurrence_id", "row_sha256"], field_choices
    )
    write_table(
        out / "records.tsv",
        ["bacdive_id", "ordinal", "occurrence_id", "row_sha256"],
        ((r, *v) for r, v in sorted(record_choices.items())),
    )
    write_table(
        out / "matching.tsv",
        ["doi", "bacdive_id", "ordinal"],
        ((w, r, graph[w][r]) for w, r in sorted(matched.items())),
    )
    write_table(
        out / "vertex-cover.tsv",
        ["side", "identifier"],
        [("doi", w) for w in sorted(cover_works)] + [("record", r) for r in sorted(cover_records)],
    )
    summary = dict(
        census_originals=len(census),
        only_doi=args.only_doi,
        uncovered_works=len(graph),
        qualifying_originals=sum(map(len, strict.values())),
        uncovered_records=len(needed),
        old_shared_records=len(old_shared),
        joint_witnesses=shared,
        minimum_distinct_originals=minimum,
        saved_selections=shared - len(old_shared),
        source_only_baseline_locators=additional_source_links,
        additional_ranked_locators=ranked_only,
        citation_positions=positions,
        doi_keys=works,
        route_scope="Frozen native bridge, baseline field-to-record links, and sealed ranked fields with a matching numbered citation.",
        handoff_sha256=args.handoff_sha256,
        bridge_manifest_sha256=args.bridge_sha256,
        release_manifest_sha256=args.release_sha256,
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "bridge-manifest", "release-manifest", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--handoff-sha256", required=True)
    parser.add_argument("--bridge-sha256", required=True)
    parser.add_argument("--release-sha256", required=True)
    parser.add_argument("--release-member", default="merged-kg_edges.tsv")
    parser.add_argument("--only-doi")
    args = parser.parse_args()
    require(not args.output.exists(), "Output already exists")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        run(args, stage)
        stage.rename(args.output)


if __name__ == "__main__":
    main()
