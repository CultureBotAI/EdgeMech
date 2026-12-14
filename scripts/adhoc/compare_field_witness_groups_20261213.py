"""Compare all eligible field witnesses with one chosen witness per DOI, 2026-12-13.

For the EdgeMech field-group alternatives audit. The pinned inputs JSON names
chosen, witnesses, groups, field_inputs, release_manifest and eligibility, each
as {file, sha256} relative to the evidence root. field_inputs pins the field
lookup, catalogue supplement and census. The release member and eligibility
shards reside beside their respective manifests. Output contains group-level
counts and a summary; no candidate list or scientific dispositions are emitted.
"""

import argparse
import csv
import gzip
import hashlib
import json
import sqlite3
import tempfile
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

from edgemech.storage.parquet import file_hash

BITMAP_ENCODING = ("One bit per one-based ordinal in shard order, least significant bit first. "
                   "1=eligible, 0=excluded, trailing padding bits=0. Each file is zlib-compressed.")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pinned(root, spec):
    path = root / spec["file"]
    require(file_hash(path) == spec["sha256"], f"Wrong input hash: {path}")
    return path


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def identity(row):
    return int(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def read_plan(chosen_path, witness_path, only):
    chosen = {}
    for row in rows(chosen_path):
        key = row["doi"]
        require(key and key not in chosen, f"Repeated or empty chosen DOI: {key}")
        chosen[key] = identity(row)
    required = {}
    seen = set()
    for row in rows(witness_path):
        key = row["doi"]
        if row["scope"] != "all_keys":
            continue
        require(key and key not in seen, f"Repeated or empty roster DOI: {key}")
        seen.add(key)
        count, strict, inside = (
            int(row[col]) for col in ("indexed_pairs", "sole_or_all_pairs", "already_enrolled_pairs")
        )
        require(0 <= inside <= strict <= count, f"Invalid witness counts: {key}")
        if strict and not inside:
            require(row["witness_in_census"] == "0", f"Invalid outside witness: {key}")
            witness = int(row["witness_ordinal"]), row["occurrence_id"], row["row_sha256"]
            required[key] = count, strict, witness
    require(chosen.keys() == required.keys(), "Chosen DOI set differs from uncovered roster")
    if only is not None:
        require(only in chosen, f"Pilot DOI is not an uncovered key: {only}")
        return {only: chosen[only]}, {only: required[only]}
    return chosen, required


def field_pairs(database, supplement, only):
    sql = "SELECT ordinal, occurrence_id, row_sha256, doi, sole_or_all FROM lookup"
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        query = sql + (" WHERE doi=?" if only is not None else "")
        yield from conn.execute(query, (only,) if only is not None else ())
    yield from catalogue_pairs(supplement, only)


def catalogue_pairs(supplement, only):
    for row in rows(supplement):
        key = row["doi"]
        if only is not None and only != key:
            continue
        status = row["attribution"]
        require(status in {"unique_source_field", "alternative_fields_different_numbered_sources"},
                f"Unknown catalogue qualification: {status}")
        yield *identity(row), key, int(status == "unique_source_field")


def census_rows(path):
    roles, ids = {}, {}
    with path.open(encoding="utf-8", newline="") as stream:
        for number, occurrence, digest, role in csv.reader(stream, delimiter="\t"):
            ordinal = int(number)
            require(ordinal > 0 and ordinal not in ids, f"Invalid or repeated census row: {ordinal}")
            require(role in {"authored", "m1_only_six_axis", "authored_and_historical",
                             "historical_only", "reported_only"}, f"Unknown census role: {role}")
            roles[ordinal], ids[ordinal] = role, (occurrence, digest)
    return roles, ids


def candidate_membership(pairs, chosen, expected, census):
    indexed = defaultdict(set)
    strict = defaultdict(set)
    identities = dict(census)
    for ordinal, occurrence, digest, key, sufficient in pairs:
        require(ordinal > 0 and sufficient in (0, 1), f"Invalid field pair: {key}, {ordinal}")
        require(ordinal not in indexed[key], f"Duplicate field pair: {key}, {ordinal}")
        indexed[key].add(ordinal)
        if sufficient:
            strict[key].add(ordinal)
            if key in chosen or ordinal in census:
                value = occurrence, digest
                require(identities.setdefault(ordinal, value) == value,
                        f"Contradictory field identity: {ordinal}")
    uncovered = {key for key, ordinals in strict.items() if ordinals.isdisjoint(census)}
    require(uncovered == expected.keys(), "Lookup and census disagree with uncovered DOI set")
    for key, (total, needed, solver_witness) in expected.items():
        require((len(indexed[key]), len(strict[key])) == (total, needed),
                f"Field count mismatch: {key}")
        for ordinal, occurrence, digest in (solver_witness, chosen[key]):
            require(ordinal in strict[key] and identities[ordinal] == (occurrence, digest),
                    f"Selected identity is not a strict candidate: {key}")
    return {key: strict[key] for key in chosen}, identities


def shard_bits(directory, shard, first):
    require(shard["first"] == first and shard["last"] >= first, "Noncontiguous eligibility shards")
    length = shard["last"] - first + 1
    data = (directory / shard["file"]).read_bytes()
    require(hashlib.sha256(data).hexdigest() == shard["sha256"], "Wrong compressed shard hash")
    bits = zlib.decompress(data)
    require(len(bits) == (length + 7) // 8 and
            hashlib.sha256(bits).hexdigest() == shard["bitmap_sha256"], "Wrong eligibility bitmap")
    require(not length % 8 or not bits[-1] >> (length % 8), "Nonzero bitmap padding")
    eligible = sum(byte.bit_count() for byte in bits)
    require((eligible, length - eligible) == (shard["eligible"], shard["excluded"]),
            "Eligibility shard counts differ")
    return bits


def check_physical(manifest_path, member, scope_path, identities, roles, *, on_verified=None):
    manifest_sha = file_hash(manifest_path)
    member_spec = json.loads(manifest_path.read_text())["members"][member]
    scope = json.loads(scope_path.read_text())
    require(scope["format"] == "edgemech-release-eligibility/v1"
            and scope["encoding"] == BITMAP_ENCODING, "Unsupported eligibility bitmap format")
    require(scope["release_manifest_sha256"] == manifest_sha
            and scope["edge_member_sha256"] == member_spec["sha256"]
            and scope["occurrences"] == member_spec["rows"], "Eligibility/release mismatch")
    groups, eligible, reviewed = {}, Counter(), defaultdict(Counter)
    digest = hashlib.sha256()
    with (manifest_path.parent / member).open("rb") as stream:
        header = stream.readline()
        digest.update(header)
        names = header.rstrip(b"\r\n").split(b"\t")
        require(len(names) == len(set(names)), "Duplicate release header")
        source_col = names.index(b"primary_knowledge_source")
        predicate_col = names.index(b"predicate")
        maxsplit = max(source_col, predicate_col) + 1
        ordinal = 0
        for shard in scope["partitions"]:
            bits = shard_bits(scope_path.parent, shard, ordinal + 1)
            for offset in range(shard["last"] - ordinal):
                ordinal += 1
                raw = stream.readline()
                require(raw, f"Truncated member at ordinal {ordinal}")
                digest.update(raw)
                if not bits[offset // 8] & (1 << (offset % 8)):
                    require(ordinal not in identities, f"Excluded physical witness: {ordinal}")
                    continue
                # Release values are unquoted KG TSV. The last selected field may end at LF.
                cols = raw.rstrip(b"\r\n").split(b"\t", maxsplit)
                group = cols[source_col], cols[predicate_col]
                eligible[group] += 1
                if ordinal in identities:
                    row_hash = hashlib.sha256(raw).hexdigest()
                    oid = occurrence_id(manifest_sha256=manifest_sha, member=member,
                                        member_sha256=member_spec["sha256"], row_number=ordinal,
                                        row_sha256=row_hash)
                    require(raw.endswith(b"\n") and (oid, row_hash) == identities[ordinal],
                            f"Physical identity mismatch at ordinal {ordinal}")
                    groups[ordinal] = group
                    if on_verified is not None:
                        on_verified(ordinal, raw)
                    if ordinal in roles:
                        reviewed[group][roles[ordinal]] += 1
        require(not stream.read(1) and stream.tell() == member_spec["bytes"]
                and ordinal == member_spec["rows"] and digest.hexdigest() == member_spec["sha256"],
                "Physical release length, count or digest mismatch")
    require(groups.keys() == identities.keys(), "Physical witness missing from release")
    require(sum(eligible.values()) == scope["eligible"] == ordinal - scope["excluded"],
            "Release eligibility totals differ")
    return groups, eligible, reviewed


def group_table(group_path, physical, eligible, reviewed, chosen, candidates):
    chosen_keys, all_keys = defaultdict(set), defaultdict(set)
    chosen_ordinals, all_ordinals = defaultdict(set), defaultdict(set)
    all_pairs = Counter()
    multi_group = 0
    for key, ordinals in candidates.items():
        selected = chosen[key][0]
        chosen_group = physical[selected]
        chosen_keys[chosen_group].add(key)
        chosen_ordinals[chosen_group].add(selected)
        groups_for_work = {physical[o] for o in ordinals}
        multi_group += len(groups_for_work) > 1
        for ordinal in ordinals:
            group = physical[ordinal]
            all_keys[group].add(key)
            all_ordinals[group].add(ordinal)
            all_pairs[group] += 1
    output, seen = [], set()
    zero_all_keys, zero_chosen_keys = set(), set()
    zero_strict_ordinals = zero_chosen_ordinals = 0
    for row in rows(group_path):
        group = row["source"].encode(), row["predicate"].encode()
        require(group not in seen and group in eligible, f"Unknown or duplicate group: {group}")
        seen.add(group)
        roles = reviewed[group]
        overlap = roles["authored_and_historical"]
        authored = roles["authored"] + roles["m1_only_six_axis"] + overlap
        counts = dict(eligible=eligible[group], documented_or_reported=roles.total(),
                      authored=authored, historical=roles["historical_only"] + overlap,
                      authored_and_historical=overlap, public_report_only=roles["reported_only"],
                      outside_documented_or_reported=eligible[group] - roles.total())
        require(all(int(row[k]) == v for k, v in counts.items()), f"Group census mismatch: {group}")
        if not authored:
            zero_all_keys.update(all_keys[group])
            zero_chosen_keys.update(chosen_keys[group])
            zero_strict_ordinals += len(all_ordinals[group])
            zero_chosen_ordinals += len(chosen_ordinals[group])
        output.append(dict(source=row["source"], predicate=row["predicate"], **counts,
                           chosen_dois=len(chosen_keys[group]), all_strict_dois=len(all_keys[group]),
                           additional_dois_in_group=len(all_keys[group] - chosen_keys[group]),
                           chosen_originals=len(chosen_ordinals[group]),
                           all_strict_originals=len(all_ordinals[group]),
                           all_strict_original_doi_pairs=all_pairs[group]))
    require(seen == eligible.keys(), "Group table omits an eligible release group")
    return output, dict(
        eligible_groups=len(seen), uncovered_dois=len(chosen),
        distinct_strict_originals=sum(map(len, all_ordinals.values())),
        distinct_chosen_originals=sum(map(len, chosen_ordinals.values())),
        strict_original_doi_pairs=all_pairs.total(), dois_spanning_multiple_groups=multi_group,
        chosen_groups=sum(bool(r["chosen_dois"]) for r in output),
        all_strict_groups=sum(bool(r["all_strict_dois"]) for r in output),
        zero_authored_chosen_groups=sum(not r["authored"] and bool(r["chosen_dois"]) for r in output),
        zero_authored_all_strict_groups=sum(not r["authored"] and bool(r["all_strict_dois"])
                                           for r in output),
        zero_authored_distinct_chosen_dois=len(zero_chosen_keys),
        zero_authored_distinct_all_strict_dois=len(zero_all_keys),
        dois_reaching_zero_authored_groups_only_via_unchosen=len(zero_all_keys - zero_chosen_keys),
        zero_authored_distinct_chosen_originals=zero_chosen_ordinals,
        zero_authored_distinct_all_strict_originals=zero_strict_ordinals,
    )


def run(root, manifest_path, expected_hash, member, only, output):
    require(not output.exists(), f"Output already exists: {output}")
    require(file_hash(manifest_path) == expected_hash, "Wrong input manifest hash")
    paths = {name: pinned(root, spec) for name, spec in json.loads(manifest_path.read_text()).items()}
    field = json.loads(paths["field_inputs"].read_text())
    database, supplement, census = (pinned(root, field[k]) for k in ("map", "supplement", "census"))
    chosen, expected = read_plan(paths["chosen"], paths["witnesses"], only)
    roles, ids = census_rows(census)
    candidates, identities = candidate_membership(field_pairs(database, supplement, only),
                                                 chosen, expected, ids)
    physical, eligible, reviewed = check_physical(paths["release_manifest"], member,
                                                  paths["eligibility"], identities, roles)
    data, summary = group_table(paths["groups"], physical, eligible, reviewed, chosen, candidates)
    summary.update(input_manifest_sha256=expected_hash, only_doi=only, census_originals=len(ids))
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        with (stage / "groups.tsv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=data[0], delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
        (stage / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--inputs-sha256", required=True)
    parser.add_argument("--member", default="merged-kg_edges.tsv")
    parser.add_argument("--only-doi")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.inputs, args.inputs_sha256, args.member, args.only_doi, args.output)


if __name__ == "__main__":
    main()
