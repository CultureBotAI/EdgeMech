"""Count eligible September LPSN taxon-to-publication close matches, 2026-12-10.

Read the original edge and node files, review-scope bitmaps, 18 previous row
identities and the full BacDive typed DOI key roster. Emit aggregate counts
and a single row witness containing only cryptographic identifiers.
"""

import argparse
import gzip
import hashlib
import json
from bisect import bisect_left
from collections import Counter
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once
from select_release_review_scope_20261209 import MEMBER, RELEASE, SELECTED_MANIFESTS, read, unpack

NODES = "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"
SCOPE_REPLAY = "3ee8ffc808f8fb08f31943bf59bc5af6244d95ecd6415d5baf6828d3a7108028"
PRIOR = "4f647ab1fac288072cfef41a1f3d79bc71dfda8a4bb8b2fda19e4dd28948d345"
DOIS = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
PILOT = 16_836_062
CANARY = "d0778d6dfa6ba09710868c853aecbac2cf621b9543de6906c93f67f3e55ef64d"
MATCH = "biolink:close_match"
SOURCE = "infores:lpsn"
TAXON = "biolink:OrganismTaxon"
PUBLICATION = "biolink:Publication"
KEYS = ("subject", "predicate", "object", "relation", "primary_knowledge_source")
ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def scheme(node):
    prefix, sep, local = node.partition(":")
    key = prefix.lower()
    if sep and local and key in {"doi", "pmid"}:
        return key
    return None


def doi_key(node):
    # BacDive's typed-key index folds ASCII letters and preserves all other characters.
    return node.split(":", 1)[1].translate(ASCII_LOWER)


def nodes(path, ids):
    categories = {}
    with path.open("rb") as stream:
        header = stream.readline()
        if header.split(b"\t", 2)[:2] != [b"id", b"category"]:
            raise ValueError("Different node header")
        digest = hashlib.sha256(header)
        selected = {i.encode() for i in ids}
        for count, line in enumerate(stream, 1):
            digest.update(line)
            key, category, _ = line.split(b"\t", 2)
            if key in selected:
                key = key.decode()
                if key in categories:
                    raise ValueError("Duplicate selected node")
                categories[key] = category.decode()
        if count != 3_354_500 or digest.hexdigest() != NODES:
            raise ValueError("Different September node member")
    return categories


def edge_rows(path, only, prior, *, physical=None):
    selected, reverse = [], []
    verified = {}
    with path.open("rb") as stream:
        header = stream.readline()
        if tuple(header.decode().split("\t")[:5]) != KEYS:
            raise ValueError("Different edge header")
        digest = hashlib.sha256(header)
        for n, line in enumerate(stream, 1):
            digest.update(line)
            if (only and n != PILOT) or b"\tinfores:lpsn\t" not in line or b"\tbiolink:close_match\t" not in line:
                continue
            subj, pred, obj, rel, source = line.decode().split("\t", 5)[:5]
            if pred != MATCH or source != SOURCE:
                continue
            if scheme(subj):
                reverse.append((n, subj, obj))
            if not scheme(obj):
                continue
            selected.append((n, subj, obj, rel))
            if n in prior or physical is not None:
                sha = hashlib.sha256(line).hexdigest()
                oid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv",
                                    member_sha256=MEMBER, row_number=n, row_sha256=sha)
                if physical is not None:
                    physical[n] = (sha, oid)
            if n in prior:
                if (sha, oid) != (prior[n]["row_sha256"], prior[n]["occurrence_id"]):
                    raise ValueError("Previous original identity differs")
                verified[n] = {"ordinal": n, "row_sha256": sha, "occurrence_id": oid}
        if n != 17_637_435 or digest.hexdigest() != MEMBER:
            raise ValueError("Different September edge member")
    if verified.keys() != ({PILOT} if only else prior.keys()):
        raise ValueError("Previous original absent from the selected source rows")
    return selected, reverse, verified


def scope_check(root):
    data = json.loads(read(root / "selected-scope-manifest.json", SELECTED_MANIFESTS["full"]))
    verification = json.loads(read(root / "verification-receipt.json", SCOPE_REPLAY))
    if (data["edge_member_sha256"] != MEMBER or data["release_manifest_sha256"] != RELEASE
            or not verification["compared_every_ordinal_to_source"]
            or verification["selected_manifest_sha256"] != SELECTED_MANIFESTS["full"]):
        raise ValueError("Different release scope")
    parts = data["partitions"]
    ends = [p["last"] for p in parts]
    bitmaps = {}

    def eligible(n):
        i = bisect_left(ends, n)
        part = parts[i]
        if i not in bitmaps:
            bitmaps[i] = unpack(root, part)
        offset = n - part["first"]
        if offset < 0:
            raise ValueError("Ordinal outside source partition")
        return bool(bitmaps[i][offset // 8] & (1 << (offset % 8)))

    return eligible


def population(rows, categories, dois):
    pubs = {r[2] for r in rows}
    taxa = {r[1] for r in rows}
    overlap = {p for p in pubs if scheme(p) == "doi" and doi_key(p) in dois}
    pairs = Counter((r[1], r[2]) for r in rows)
    return {
        "occurrences": len(rows), "distinct_taxon_ids": len(taxa), "distinct_publication_ids": len(pubs),
        "distinct_taxon_publication_pairs": len(pairs), "duplicate_pair_occurrences": sum(pairs.values()) - len(pairs),
        "occurrences_by_identifier": dict(Counter(scheme(r[2]) for r in rows)),
        "distinct_ids_by_identifier": dict(Counter(scheme(p) for p in pubs)),
        "distinct_taxa_by_identifier": {k: len({r[1] for r in rows if scheme(r[2]) == k}) for k in ("doi", "pmid")},
        "occurrences_by_relation": dict(Counter(r[3] for r in rows)),
        "taxon_category_profiles": dict(Counter(categories[r[1]] for r in rows)),
        "publication_category_profiles": dict(Counter(categories[r[2]] for r in rows)),
        "doi_ids_also_in_bacdive": len(overlap),
        "normalized_doi_keys_also_in_bacdive": len({doi_key(p) for p in overlap}),
        "occurrences_with_doi_also_in_bacdive": sum(r[2] in overlap for r in rows),
        "taxa_with_doi_also_in_bacdive": len({r[1] for r in rows if r[2] in overlap}),
    }


def matched(subj, obj, categories):
    return TAXON in categories.get(subj, "").split("|") and PUBLICATION in categories.get(obj, "").split("|")


def run(args):
    pilot = None
    if args.phase == "full":
        if not args.canary:
            raise ValueError("Full run requires the accepted physical pilot")
        pilot = json.loads(read(args.canary, CANARY))
    prior = {r["ordinal"]: r for r in json.loads(read(args.prior, PRIOR))}
    if len(prior) != 18:
        raise ValueError("Unexpected prior size")
    keys = set(gzip.decompress(read(args.dois, DOIS)).decode().splitlines())
    if len(keys) != 84_671:
        raise ValueError("Different BacDive catalogue")
    eligible = scope_check(args.scope)
    rows, reverse, verified = edge_rows(args.edges, args.phase == "one", prior)
    ids = {x for _, s, o, _ in rows for x in (s, o)} | {x for _, s, o in reverse for x in (s, o)}
    cats = nodes(args.nodes, ids)
    pop = [r for r in rows if matched(r[1], r[2], cats)]
    kept = [r for r in pop if eligible(r[0])]
    known = [r for r in kept if r[0] in prior]
    if len(known) != len(verified):
        raise ValueError("Earlier group lacks taxonomy, publication category or eligibility")
    pilot_rows = [r for r in known if r[0] == PILOT]
    witness = {**verified[PILOT], "counts": population(pilot_rows, cats, keys)}
    if pilot is not None and witness != pilot["canary"]:
        raise ValueError("Full result disagrees with accepted pilot")
    return {
        "phase": args.phase, "edge_member_sha256": MEMBER, "node_member_sha256": NODES,
        "scope_manifest_sha256": SELECTED_MANIFESTS["full"], "scope_verification_sha256": SCOPE_REPLAY,
        "bacdive_typed_doi_keys": len(keys), "bacdive_typed_doi_gzip_sha256": DOIS, "previous_18_sha256": PRIOR,
        "canary": witness, "physical_with_doi_or_pmid_object": len(rows),
        "physical_outside_selected_endpoint_categories": len(rows) - len(pop),
        "forward_endpoint_category_pairs_before_filter": dict(Counter(
            json.dumps([cats.get(s), cats.get(o)], separators=(",", ":")) for _, s, o, _ in rows)),
        "physical_taxon_to_publication": len(pop), "excluded_ontology_taxon_to_publication": len(pop) - len(kept),
        "eligible": population(kept, cats, keys), "eligible_previous_18": population(known, cats, keys),
        "eligible_outside_previous_18": population([r for r in kept if r[0] not in prior], cats, keys),
        "reverse_eligible_publication_to_taxon_close_match": sum(
            matched(o, s, cats) and eligible(n) for n, s, o in reverse),
        "scientific_review_credit": 0, "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("edges", "nodes", "scope", "prior", "dois", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--phase", choices=("one", "full"), required=True)
    parser.add_argument("--canary", type=Path)
    args = parser.parse_args()
    encoded = (json.dumps(run(args), sort_keys=True, indent=2) + "\n").encode()
    save_once(args.out, encoded)
    if args.out.read_bytes() != encoded:
        raise ValueError("Persisted exposure receipt differs")
    print(hashlib.sha256(encoded).hexdigest())
