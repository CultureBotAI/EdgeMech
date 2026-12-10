"""Compare September #658 publication matches with a completed native LPSN API transform.

Inputs are the two authenticated release members, eligibility scope, #658 sources
and a completed native producer receipt and edge table. One private gzip stores
original/candidate row identities and aggregate coverage. December 2026.
"""

import argparse
import gzip
import hashlib
import json
import os
import stat
import tempfile
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path

import count_lpsn_publication_matches_20261210 as baseline

BASE = {"one": baseline.CANARY, "full": "282dac2542b1894a39c82a37671e13fe5e63f2c87d324028fc14ee9cad901f20"}
PRODUCER = "b2f628dda822999a520e591bb9536936d5d4a98d11d8ad72d6292a0c19a487f4"
CANARY = "f7da0396238fa22990a14619c52a0ba0fe0f7bd0e83fc5010237326ffe91e361"
HEADER = [*baseline.KEYS, "knowledge_level", "agent_type"]
MENTIONS = ("biolink:mentions", "IAO:0000142", baseline.SOURCE)
OLD = (baseline.MATCH, "skos:closeMatch", baseline.SOURCE)


def identification(key):
    namespace, value = key.split(":", 1)
    return (namespace.lower(), baseline.doi_key(key) if namespace.lower() == "doi" else value)


def native_index(path, checksum):
    """Retain complete physical evidence for matching ordered endpoints in either direction."""
    forward, backwards = defaultdict(list), defaultdict(list)
    with path.open("rb") as source:
        header = source.readline()
        if header.decode().rstrip("\r\n").split("\t") != HEADER:
            raise ValueError("Unexpected native edge header")
        digest = hashlib.sha256(header)
        total = 0
        for total, line in enumerate(source, 1):
            digest.update(line)
            s, pred, o, rel, info, level, agent = line.decode().rstrip("\r\n").split("\t")
            if not (baseline.scheme(s) or baseline.scheme(o)):
                continue
            observation = {"row_number": total, "row_sha256": hashlib.sha256(line).hexdigest(),
                           "subject": s, "predicate": pred, "object": o, "relation": rel,
                           "primary_knowledge_source": info, "knowledge_level": level, "agent_type": agent}
            if baseline.scheme(s):
                forward[(identification(s), o)].append(observation)
            if baseline.scheme(o):
                backwards[(s, identification(o))].append(observation)
    if not total or digest.hexdigest() != checksum:
        raise ValueError("Native member differs from completed producer")
    return forward, backwards, total


def claim(row):
    return row["predicate"], row["relation"], row["primary_knowledge_source"]


def compare_pair(taxon, publication, forward, backwards):
    key = identification(publication)
    candidates = forward.get((key, taxon), [])
    reverse = backwards.get((taxon, key), [])
    exact = [r for r in candidates if r["subject"] == publication and claim(r) == MENTIONS]
    aliases = [r for r in candidates if r["subject"] != publication and claim(r) == MENTIONS]
    if len(exact) > 1:
        status = "duplicate_exact"
    elif exact:
        status = "exact"
    elif len(aliases) == 1:
        status = "normalized_only"
    elif aliases:
        status = "multiple_normalized"
    elif candidates:
        status = "different_predicate_relation_or_source"
    else:
        status = "absent"
    return {"status": status, "exact_mentions": len(exact), "normalized_only_mentions": len(aliases),
            "other_forward_rows": len(candidates) - len(exact) - len(aliases),
            "old_exact_close_match_rows": sum(r["object"] == publication and claim(r) == OLD for r in reverse),
            "old_normalized_only_close_match_rows": sum(r["object"] != publication and claim(r) == OLD for r in reverse),
            "publication_to_taxon": candidates, "taxon_to_publication": reverse}


def project(args):
    reference = json.loads(baseline.read(args.reference, BASE[args.phase]))
    proof = None
    if args.phase == "full":
        if not args.canary:
            raise ValueError("The completed one-row comparison is required")
        proof = json.loads(gzip.decompress(baseline.read(args.canary, CANARY)))
    producer = json.loads(baseline.read(args.producer_receipt, PRODUCER))
    forward, reverse, count = native_index(args.native, producer["edges_sha256"])
    previous = {r["ordinal"]: r for r in json.loads(baseline.read(args.prior, baseline.PRIOR))}
    keys = set(gzip.decompress(baseline.read(args.dois, baseline.DOIS)).decode().splitlines())
    eligible = baseline.scope_check(args.scope)
    physical = {}
    selected, _, _ = baseline.edge_rows(args.edges, args.phase == "one", previous, physical=physical)
    cats = baseline.nodes(args.nodes, {x for _, s, o, _ in selected for x in (s, o)})
    rows = [r for r in selected if baseline.matched(r[1], r[2], cats) and eligible(r[0])]
    if baseline.population(rows, cats, keys) != reference["eligible"]:
        raise ValueError("Reopened original population differs from accepted #658")
    originals = []
    totals, schemes = Counter(), defaultdict(Counter)
    previous_status = Counter()
    distinct = defaultdict(set)
    physical_forward, physical_reverse = set(), set()
    for n, s, o, _ in rows:
        result = compare_pair(s, o, forward, reverse)
        digest, oid = physical[n]
        originals.append({"ordinal": n, "occurrence_id": oid, "row_sha256": digest, "taxon": s,
                          "publication": o, "in_previous_18": n in previous, **result})
        status = result["status"]
        totals[status] += 1
        schemes[baseline.scheme(o)][status] += 1
        distinct[status].add((s, o))
        if n in previous:
            previous_status[status] += 1
        physical_forward.update(r["row_number"] for r in result["publication_to_taxon"])
        physical_reverse.update(r["row_number"] for r in result["taxon_to_publication"])
    pilot = next(r for r in originals if r["ordinal"] == baseline.PILOT)
    if proof is not None and (proof["originals"] != [pilot] or proof["native_edges_sha256"] != producer["edges_sha256"]):
        raise ValueError("Pilot original or native input differs")
    return {"release_reference_sha256": BASE[args.phase], "native_receipt_sha256": PRODUCER,
            "native_edges_sha256": producer["edges_sha256"], "native_edge_count": count, "phase": args.phase,
            "originals": originals, "summary": {"occurrences": len(originals), "by_status": dict(totals),
                "by_identifier": {k: dict(v) for k, v in schemes.items()},
                "distinct_original_pairs_by_status": {k: len(v) for k, v in distinct.items()},
                "distinct_original_publication_ids_by_status": {k: len({o for _, o in v}) for k, v in distinct.items()},
                "distinct_normalized_publication_keys_by_status": {
                    k: len({identification(o) for _, o in v}) for k, v in distinct.items()},
                "distinct_original_taxa_by_status": {k: len({s for s, _ in v}) for k, v in distinct.items()},
                "previous_18_by_status": dict(previous_status),
                "distinct_original_publication_ids": len({r[2] for r in rows}),
                "distinct_normalized_publication_keys": len({identification(r[2]) for r in rows}),
                "distinct_original_taxa": len({r[1] for r in rows}), "previous_18_present": sum(r[0] in previous for r in rows),
                "distinct_physical_forward_candidates": len(physical_forward),
                "distinct_physical_reverse_candidates": len(physical_reverse),
                **{k: sum(r[k] for r in originals) for k in (
                    "exact_mentions", "normalized_only_mentions", "other_forward_rows",
                    "old_exact_close_match_rows", "old_normalized_only_close_match_rows")},
                "new_scientific_reviews": 0, "new_credits": 0}}


def publish(path, packet):
    """Install the private receipt exclusively and check the installed file against the staging inode."""
    path = path.absolute()
    directory = path.parent
    if directory != directory.resolve(strict=True) or stat.S_IMODE(directory.stat().st_mode) != 0o700:
        raise ValueError("Private output directory must be mode 0700")
    # A fixed level and gzip header keep receipt bytes stable across supported Python versions.
    compressed = BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=compressed, compresslevel=9, mtime=0) as archive:
        archive.write((json.dumps(packet, sort_keys=True, separators=(",", ":")) + "\n").encode())
    data = compressed.getvalue()
    with tempfile.NamedTemporaryFile(dir=directory) as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
        ident = os.fstat(stream.fileno())
        os.link(stream.name, path)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as check:
            read_stat = os.fstat(check.fileno())
            if not os.path.samestat(ident, read_stat) or not stat.S_ISREG(read_stat.st_mode) or check.read() != data:
                raise ValueError("Private receipt changed during readback")
            published = path.lstat()
            if not os.path.samestat(ident, published) or published.st_mode != ident.st_mode or stat.S_IMODE(ident.st_mode) != 0o600:
                raise ValueError("Private receipt identity or mode changed")
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "edges", "nodes", "scope", "prior", "dois", "native", "producer-receipt", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--canary", type=Path)
    parser.add_argument("--phase", required=True, choices=("one", "full"))
    args = parser.parse_args()
    packet = project(args)
    print(json.dumps({"receipt_sha256": publish(args.out, packet), **packet["summary"]}, sort_keys=True))
