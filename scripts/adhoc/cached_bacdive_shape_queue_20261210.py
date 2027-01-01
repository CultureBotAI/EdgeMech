"""Join frozen cell-shape citation routes to verified M5 bodies for nonblind intake, 2026-12-10."""

import argparse
import gzip
import json
import os
import stat
from collections import Counter, defaultdict
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

FILES = {
    "fields": ("bacdive-shape-field-full-v2/occurrences.jsonl",
               "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"),
    "compiler": ("m5-shape-original-citation-roster-20261209/source-rows.jsonl.gz",
                 "763169cfdcfbbedbdf764203732381ac7a73df4bb43ca86ca4f6a73a1656415b"),
    "cocci": ("singulisphaera-3221149-primary/overlay-full-v3.json",
              "4fce355c8841d2686806f591205e42b8f9d8d19626ebc4a405f22d048fe3d5f6"),
    "compact": ("compact-type-deposit-citations-493/full-post500.json",
                "905dc717d7034cd0453ef59276de32e4eabd99264a4e60fc3d4b8bc1d5bffaf5"),
    "availability": ("bacdive-library-availability-20261210/after-gluconobacter/bound-full.json",
                     "e020bf1830a974e3b47f045dc2c8efeea1e7ebe95ccb2aae1b4aa772ef537fb1"),
}
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
COMPILER = "10.1128/msphere.00237-17"
BIBLIOGRAPHIC = {"reference_doi", "bibliography_doi"}
PRIMARY_ROUTES = {"direct_field", "compiler_strain_shape", "compiler_cocci", "compiler_compact"}


def read_source(root, key):
    name, expected = FILES[key]
    data = (root / name).read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Source digest differs for {key}")
    return data


def indexed(rows, key):
    result = {}
    for row in rows:
        number = row[key]
        if number in result:
            raise ValueError(f"Repeated source ordinal {number}")
        result[number] = row
    return result


def bodies(resources):
    return {doi: found for doi, record in resources.items()
            if (found := [obj for obj in record["m5"]
                          if obj["kind"] in {"pdf", "fulltext"} and obj["size_bytes"] > 0])}


def field_routes(field):
    for observation in field["matching_field_observations"]:
        for link in observation["reference_links"]:
            for entry in link["entries"]:
                for token in entry["doi_occurrences"]:
                    if token["role"] not in BIBLIOGRAPHIC:
                        continue
                    doi = token["normalized_doi"]
                    route = "compiler_itself" if doi == COMPILER else "direct_field"
                    if link["resolution"] != "unique" or len(link["entries"]) != 1:
                        route = "ambiguous_field"
                    yield doi, route


def source_routes(compiler, cocci, compact):
    if compiler:
        if compiler["disposition"] == "strain_shape_and_original_article_doi_matched":
            yield compiler["computed_original_article_doi"], "compiler_strain_shape"
        else:
            for candidate in compiler["compilation_row_candidates"]:
                literal = candidate["fields"]["article doi"]
                if isinstance(literal, str):
                    yield literal.strip().lower(), "held_compiler_candidate"
        for references in compiler["raw_cross_references_by_compiler_owner"].values():
            for reference in references:
                if reference["state"] == "unique_target":
                    for target in reference["targets"]:
                        for token in target["doi_leads"]:
                            if token["role"] in BIBLIOGRAPHIC:
                                yield token["normalized_doi"], "compiler_raw_cross_reference"
    if cocci:
        yield cocci["normalized_doi"], "compiler_cocci"
    if compact:
        yield compact["doi"], "compiler_compact"


def case(field, compiler, cocci, compact, cached):
    for overlay in (compiler, cocci, compact):
        if overlay and any(overlay[k] != field[k] for k in ("occurrence_id", "row_sha256", "object")):
            raise ValueError("Shape and original-article identities differ")
    if (cocci or compact) and not compiler:
        raise ValueError("Missing compilation source for accepted row")
    routes = defaultdict(set)
    for doi, route in (*field_routes(field), *source_routes(compiler, cocci, compact)):
        if doi in cached:
            routes[doi].add(route)
    if not routes:
        return None
    matches = [{"doi": doi, "routes": sorted(roles), "m5_bodies": cached[doi],
                "eligible_paper_lead": bool(roles & PRIMARY_ROUTES)}
               for doi, roles in sorted(routes.items())]
    return {"field": field, "compiler_source": compiler, "cocci_source": cocci,
            "compact_source": compact, "cached_papers": matches,
            "qualifying": any(m["eligible_paper_lead"] for m in matches)}


def build(root, ordinal):
    resources = json.loads(read_source(root, "availability"))["resources"]
    cached = bodies(resources)
    fields = indexed(map(json.loads, read_source(root, "fields").splitlines()), "row_number")
    originals = indexed(map(json.loads, gzip.decompress(read_source(root, "compiler")).splitlines()),
                        "row_number")
    cocci = indexed(json.loads(read_source(root, "cocci"))["leads"], "ordinal")
    compact = indexed(json.loads(read_source(root, "compact"))["leads"], "ordinal")
    if set(originals) - fields.keys() or (set(cocci) | set(compact)) - originals.keys():
        raise ValueError("Orphan original-article inventory row")
    numbers = [ordinal] if ordinal is not None else sorted(fields)
    cases = []
    for n in numbers:
        field = fields[n]
        expected = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv",
                                 member_sha256=MEMBER, row_number=n, row_sha256=field["row_sha256"])
        if expected != field["occurrence_id"]:
            raise ValueError("Release occurrence identity differs")
        item = case(field, originals.get(n), cocci.get(n), compact.get(n), cached)
        if item:
            cases.append(item)
    qualifying = [c for c in cases if c["qualifying"]]
    route_counts = Counter(route for c in cases for route in
                           {r for m in c["cached_papers"] for r in m["routes"]})
    return {"schema": "private-bacdive-shape-cached-m5-v1", "selected_ordinal": ordinal,
            "input_sha256": {k: v[1] for k, v in FILES.items()},
            "release_manifest_sha256": RELEASE, "release_member_sha256": MEMBER,
            "eligibility_scope_sha256": SCOPE,
            "summary": {"eligible_shapes_examined": len(numbers), "verified_m5_body_keys": len(cached),
                        "qualifying_originals": len(qualifying),
                        "qualifying_records": len({c["field"]["bacdive_id"] for c in qualifying}),
                        "qualifying_dois": len({m["doi"] for c in qualifying for m in c["cached_papers"]
                                                if m["eligible_paper_lead"]}),
                        "context_or_ambiguous_only_originals": len(cases) - len(qualifying),
                        "originals_by_route_nonexclusive": dict(sorted(route_counts.items()))},
            "cases": cases, "scientific_credit": 0, "calibration_credit": 0, "production_credit": 0}


def private_read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        s = os.fstat(stream.fileno())
        if not stat.S_ISREG(s.st_mode) or stat.S_IMODE(s.st_mode) != 0o600:
            raise ValueError("Expected a private regular receipt")
        data = stream.read()
        end = path.lstat()
        if (end.st_dev, end.st_ino, end.st_mode) != (s.st_dev, s.st_ino, s.st_mode):
            raise ValueError("Receipt path changed")
        return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--ordinal", type=int)
    mode.add_argument("--verified-canary", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    pilot = None
    if args.verified_canary:
        data = private_read(args.verified_canary)
        if digest(data) != CANARY_SHA:
            raise ValueError("Use the verified one-original receipt first")
        pilot = json.loads(data)
    report = build(args.root, args.ordinal)
    if args.ordinal is not None and report["summary"]["qualifying_originals"] != 1:
        raise ValueError("Pilot has no qualifying paper")
    if pilot and pilot["cases"] != [c for c in report["cases"]
                                    if c["field"]["row_number"] == pilot["selected_ordinal"]]:
        raise ValueError("Full roster differs from the verified pilot")
    content = encoded(report)
    save_once(args.out, content)
    if private_read(args.out) != content:
        raise ValueError("Output readback mismatch")
    print(json.dumps({"sha256": digest(content), "summary": report["summary"]}, sort_keys=True))


CANARY_SHA = "94eb2783f1e87c143f229c1bc1580096c94f38092ac96518bb82ec552a7bc5f6"

if __name__ == "__main__":
    main()
