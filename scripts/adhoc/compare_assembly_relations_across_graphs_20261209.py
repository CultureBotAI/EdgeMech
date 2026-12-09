"""Compare eligible September assembly close matches with the retained October graph.

EdgeMech 2026-12-09, upstream KG-Microbe #1433. The remote retained subcommand
uses the standard library and streams only a projection to stdout. Original
occurrence accounting and final private readback run on the requesting machine.
"""

import argparse
import gzip
import hashlib
import json
import re
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

ARCHIVE = "3d529dd0024843f9278ecfbfc8703413061ef9c4c7474805ecec03aa8cfdfd4c"
MANIFEST = "20f6113edd39e29ff99787d545686411b74e3be7c9e167ea5f4b4d73249850c1"
OCT_EDGES = "89bc884207cae330185179a071707680887f67782128442fb38bbf3e1d902147"
OCT_ROWS = 17_927_641
OCT_BYTES = 2_938_972_607
PILOT_PAIR = ("lpsn:12054", "ncbi.assembly:GCF_027571405.1")
TAXON = re.compile(r"lpsn:[1-9][0-9]*")
ASSEMBLY = re.compile(r"ncbi\.assembly:GC[AF]_[0-9]+\.[0-9]+")
MEMBER = "merged-kg_edges.tsv"
SEPT_NODES = "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"
# Hash the uncompressed JSON so gzip implementation differences do not affect replay.
PROJECTIONS = {
    "original": {
        "d93f67ba8a4c4b6f27c242486ee5cad08afd2ff3f8b565913d65bf7459eac7d0",
        "883ec47d481c38cf6bb8f5d9b535c94533b377350342ad4a1357c4caea96140e",
    },
    "retained": {
        "2a35a7aefdafe6f02348c5ece4fd055d8b7c0c3e83d7964d299a41472a39c1a2",
        "478532358f0debe4e33a32b0f517f2f49d15ddd2d6c2a4625d882e5fbc7ba1f7",
    },
}


def hash_file(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def projection(ordinal, row, edge):
    return {
        "ordinal": ordinal,
        "row_sha256": hashlib.sha256(row).hexdigest(),
        **{
            k: edge[k]
            for k in (
                "subject",
                "predicate",
                "object",
                "relation",
                "primary_knowledge_source",
                "source_record",
            )
        },
    }


def original(args):
    from kg_microbe_curation.identity import occurrence_id
    from plan_microbedecoder_assembly_locators_20261209 import plan
    from summarize_bacdive_locator_join_20261209 import MEMBER as sept_sha
    from summarize_bacdive_locator_join_20261209 import RELEASE

    rows = []

    def collect(ordinal, raw, edge):
        row = projection(ordinal, raw, edge)
        row["occurrence_id"] = occurrence_id(
            manifest_sha256=RELEASE,
            member=MEMBER,
            member_sha256=sept_sha,
            row_number=ordinal,
            row_sha256=row["row_sha256"],
        )
        rows.append(row)

    cohort = plan(args, on_eligible=collect)
    if len(rows) != cohort["counts"]["eligible"]:
        raise ValueError("Eligible occurrences lost")
    return {
        "phase": args.phase,
        "rows": rows,
        "member_sha256": sept_sha,
        "release_manifest_sha256": RELEASE,
        "selected_scope_sha256": cohort["selected_scope_sha256"],
    }


def scan_october(stream, phase):
    rows = []
    header = stream.readline()
    sha = hashlib.sha256(header)
    size = len(header)
    cols = header.decode().rstrip("\r\n").split("\t")
    if cols[:3] != ["subject", "predicate", "object"]:
        raise ValueError("Unknown release columns")
    for ordinal, line in enumerate(stream, 1):
        sha.update(line)
        size += len(line)
        if not line.startswith((b"lpsn:", b"ncbi.assembly:")):
            continue
        ends = line.split(b"\t", 3)
        if not (
            (ends[0].startswith(b"lpsn:") and ends[2].startswith(b"ncbi.assembly:"))
            or (ends[0].startswith(b"ncbi.assembly:") and ends[2].startswith(b"lpsn:"))
        ):
            continue
        first, second = ends[0].decode(), ends[2].decode()
        pair = (first, second) if first.startswith("lpsn:") else (second, first)
        if (
            not TAXON.fullmatch(pair[0])
            or not ASSEMBLY.fullmatch(pair[1])
            or (phase == "canary" and pair != PILOT_PAIR)
        ):
            continue
        edge = dict(zip(cols, line.decode().rstrip("\r\n").split("\t"), strict=True))
        rows.append(projection(ordinal, line, edge))
    if (sha.hexdigest(), size, ordinal) != (OCT_EDGES, OCT_BYTES, OCT_ROWS):
        raise ValueError("October merged edge member changed")
    return rows


def retained(args):
    if hash_file(args.archive) != ARCHIVE:
        raise ValueError("Unexpected October archive")
    rows, manifest_hash = None, None
    with tarfile.open(args.archive, "r|gz") as tar:
        for entry in tar:
            name = entry.name.removeprefix("./")
            if name not in (MEMBER, "manifest.json"):
                continue
            if not entry.isfile():
                raise ValueError("Unexpected archive member type")
            stream = tar.extractfile(entry)
            if name == MEMBER and rows is None:
                rows = scan_october(stream, args.phase)
            elif name == "manifest.json" and manifest_hash is None:
                manifest_hash = hashlib.sha256(stream.read()).hexdigest()
            else:
                raise ValueError("Duplicate archive member")
    if rows is None or manifest_hash != MANIFEST:
        raise ValueError("Incomplete retained archive")
    return {
        "phase": args.phase,
        "archive_sha256": ARCHIVE,
        "manifest_sha256": MANIFEST,
        "member_sha256": OCT_EDGES,
        "member_bytes": OCT_BYTES,
        "data_rows": OCT_ROWS,
        "rows": rows,
    }


def compare(old, new):
    if old["phase"] != new["phase"] or new["member_sha256"] != OCT_EDGES:
        raise ValueError("Cannot compare unpaired projections")
    by_pair = defaultdict(list)
    for row in new["rows"]:
        by_pair[frozenset((row["subject"], row["object"]))].append(row)

    def key(row):
        return row["subject"], row["object"], row["primary_knowledge_source"], row["source_record"]

    original_keys = Counter(key(row) for row in old["rows"])
    results, counts, cardinalities = [], Counter(), Counter()
    for row in old["rows"]:
        matches = by_pair[frozenset((row["subject"], row["object"]))]
        cardinalities[len(matches)] += 1
        revised = [
            r
            for r in matches
            if (r["object"], r["subject"], r["primary_knowledge_source"], r["source_record"])
            == key(row)
            and (r["predicate"], r["relation"]) == ("biolink:in_taxon", "RO:0002162")
        ]
        old_close = [r for r in matches if r["predicate"] == "biolink:close_match"]
        if original_keys[key(row)] != 1:
            status = "ambiguous_original_binding"
        elif len(revised) == 1 and not old_close:
            status = "verified_direction_relation_and_source_row"
        elif old_close:
            status = "close_match_still_present_for_pair"
        elif not matches:
            status = "pair_absent"
        else:
            status = "other_or_ambiguous_retained_binding"
        counts[status] += 1
        results.append({"original": row, "status": status, "october_pair_rows": matches})
    return {
        "phase": old["phase"],
        "september": {k: v for k, v in old.items() if k != "rows"},
        "october": {k: v for k, v in new.items() if k != "rows"},
        "counts": dict(counts),
        "october_pair_cardinalities": [
            {"rows_on_same_endpoints": n, "original_occurrences": count}
            for n, count in sorted(cardinalities.items())
        ],
        "original_occurrences": len(results),
        "results": results,
        "biological_membership_assessed": False,
        "public_release_verified": False,
        "scientific_credit": 0,
        "production_credit": 0,
    }


def verified_projection(path, role):
    data = gzip.decompress(path.read_bytes())
    if hashlib.sha256(data).hexdigest() not in PROJECTIONS[role]:
        raise ValueError(f"Unrecognized {role} projection")
    return json.loads(data)


def node_categories(old, path):
    wanted = {r[role].encode() for r in old["rows"] for role in ("subject", "object")}
    seen = defaultdict(list)
    with path.open("rb") as handle:
        header = handle.readline()
        sha = hashlib.sha256(header)
        cols = header.decode().rstrip("\r\n").split("\t")
        if cols[:2] != ["id", "category"]:
            raise ValueError("Unrecognized node table")
        for ordinal, line in enumerate(handle, 1):
            sha.update(line)
            if not line.startswith((b"lpsn:", b"ncbi.assembly:")):
                continue
            identifier, category, _ = line.split(b"\t", 2)
            if identifier in wanted:
                seen[identifier].append(
                    {
                        "ordinal": ordinal,
                        "category": category.decode(),
                        "row_sha256": hashlib.sha256(line).hexdigest(),
                    }
                )
    if (ordinal, sha.hexdigest()) != (3_354_500, SEPT_NODES):
        raise ValueError("Unexpected original node member")

    def category(identifier):
        rows = seen[identifier.encode()]
        return rows[0]["category"] if len(rows) == 1 else "missing_or_ambiguous"

    pairs = Counter((category(r["subject"]), category(r["object"])) for r in old["rows"])
    return {
        "phase": old["phase"],
        "original_node_member_sha256": SEPT_NODES,
        "unique_requested_nodes": len(wanted),
        "original_occurrences": len(old["rows"]),
        "category_pairs": [
            {"subject": s, "object": o, "occurrences": n} for (s, o), n in sorted(pairs.items())
        ],
        "nodes": {key.decode(): seen[key] for key in sorted(wanted)},
        "individual_identity_or_category_assessed": False,
        "production_credit": 0,
    }


def pack(obj):
    return gzip.compress(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode(), mtime=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="step", required=True)
    p = sub.add_parser("original")
    for option in ("scope", "edges", "microbedecoder", "join-policy", "out"):
        p.add_argument("--" + option, required=True, type=Path)
    p.add_argument("--phase", choices=("canary", "full"), required=True)
    p = sub.add_parser("retained")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--phase", choices=("canary", "full"), required=True)
    p = sub.add_parser("compare")
    for name in ("original", "retained", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p = sub.add_parser("nodes")
    for name in ("original", "nodes", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.step == "retained":
        sys.stdout.buffer.write(pack(retained(args)))
        return
    from prepare_bacdive_citation_20261208 import save_once

    if args.step == "original":
        result = original(args)
    elif args.step == "nodes":
        result = node_categories(verified_projection(args.original, "original"), args.nodes)
    else:
        result = compare(
            verified_projection(args.original, "original"),
            verified_projection(args.retained, "retained"),
        )
    data = pack(result)
    save_once(args.out, data)
    if args.out.is_symlink() or args.out.stat().st_mode & 0o077 or args.out.read_bytes() != data:
        raise ValueError("Private projection/readback differs")
    print(hashlib.sha256(data).hexdigest(), result.get("counts", {}))


if __name__ == "__main__":
    main()
