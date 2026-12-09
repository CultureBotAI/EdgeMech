"""Recover bibliographic leads for strict compound designations, #321, 2026-12-09.

Join the frozen unsupported-only release subset to retained collection fields,
a qualified collection namespace, historical BacDive closeMatch edges and both
node files. Emit a private occurrence and provenance index. No paper judgments.
"""

import argparse
import hashlib
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path

import measure_release_accession_coverage_20261209 as original
from aggregate_release_accession_results_20261209 import BINDINGS, GRAPH_FIELDS, INDEX, LINEAGE
from bacdive_citation_json_20261208 import load_artifact_json
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import checked, locate, open_lookup
from lookup_release_collection_accession_20261209 import accession_route
from lookup_saved_accession_citations_20261209 import ACCEPTED, identifiers
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_release_accession_coverage_20261209 import require

from edgemech.evidence_campaign import references

INVENTORY = "2b2ea14ebeeca5b8216aef791d3d5c1556689fbd615437687810c83a3ec1a128"
READBACK = "57639de263c7aa88ee5642d94b87a53516a69e9bc079769d817daa649e2fa913"
NAMESPACES = "328ffe09bd7101db34ffdc841161fe310e68bf1c530b7045589f40e85a1f50b2"
FINALIZER = "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725"
FINGERPRINT = "5445a83540c511026e4a02531083c5292ca3b892a8b750532033388e03b9594f"
PILOT = 3001385
PREFIX = "kgmicrobe.strain:"
STRAIN = b"kgmicrobe.strain:bacdive_"
COMPOUND = re.compile(r"([A-Z][A-Z0-9]{1,15}) ([1-9][0-9]*-[0-9]+)", re.ASCII)


def namespace_match(curie, spelling, namespaces):
    if spelling["disposition"] != "one_raw_record_one_literal":
        return None, spelling["disposition"]
    (record,) = spelling["raw_records"]
    literals = {token["literal"] for token in record["tokens"]}
    require(len(literals) == 1 and bool(literals), "Inventory literal count differs")
    (literal,) = literals
    m = COMPOUND.fullmatch(literal)
    if not m or curie != PREFIX + literal.replace(" ", "-"):
        return None, "outside_compound_form"
    if m[1] not in namespaces:
        return None, "unqualified_collection_prefix"
    return (literal, m[1], record), None


def checked_rows(path, member):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.readline()
        checksum.update(header)
        for ordinal, raw in enumerate(stream, 1):
            checksum.update(raw)
            yield ordinal, raw
    require(checksum.hexdigest() == member["sha256"], "Source member hash mismatch")


def graph_sources(kg, wanted):
    release = kg / "data/merged/20260929"
    producer = kg / "data/transformed/bacdive"
    manifest = load_artifact_json(checked(release / "manifest.json", original.RELEASE))
    finalized = load_artifact_json(checked(producer / "source_finalization.json", FINALIZER))
    fingerprint = load_artifact_json(checked(producer / "source_fingerprint.json", FINGERPRINT))
    marker_values = {key: fingerprint[key][:20] for key in ("code", "shared", "data", "upstream")}
    marker_values["schema"] = fingerprint["schema"]["digest"][:20]
    marker = manifest["provenance"]["configured_source_markers"]["bacdive"]
    require(
        marker == " ".join(f"{k}={v}" for k, v in marker_values.items()), "Producer marker differs"
    )
    require(
        manifest["members"]["merged-kg_edges.tsv"]["sha256"] == original.MEMBER, "Wrong release"
    )
    targets = {value.encode() for value in wanted}
    facts = {
        value: {"producer_nodes": [], "release_nodes": [], "producer_close_matches": []}
        for value in wanted
    }
    for file, role, member in (
        (producer / "nodes.tsv", "producer_nodes", finalized["members"]["nodes.tsv"]),
        (
            release / "merged-kg_nodes.tsv",
            "release_nodes",
            manifest["members"]["merged-kg_nodes.tsv"],
        ),
    ):
        for n, raw in checked_rows(file, member):
            curie, category, name, _ = raw.split(b"\t", 3)
            if curie in targets:
                facts[curie.decode()][role].append(
                    {
                        "ordinal": n,
                        "row_sha256": digest(raw),
                        "name": name.decode(),
                        "category": category.decode(),
                    }
                )
    for n, raw in checked_rows(producer / "edges.tsv", finalized["members"]["edges.tsv"]):
        subject, predicate, obj, rest = raw.split(b"\t", 3)
        if predicate != b"biolink:close_match" or (subject not in targets and obj not in targets):
            continue
        for token, counterpart, orientation in (
            (obj, subject, "object"),
            (subject, obj, "subject"),
        ):
            if token not in targets or not counterpart.startswith(STRAIN):
                continue
            relation, source, _ = rest.split(b"\t", 2)
            facts[token.decode()]["producer_close_matches"].append(
                {
                    "ordinal": n,
                    "row_sha256": digest(raw),
                    "designation_role": orientation,
                    "bacdive_curie": counterpart.decode(),
                    "relation": relation.decode(),
                    "source": source.decode(),
                }
            )
    return facts


def graph_disposition(facts, literal, strain_id):
    for scope in ("producer_nodes", "release_nodes"):
        nodes = facts[scope]
        if len(nodes) != 1 or (nodes[0]["name"], nodes[0]["category"]) != (
            literal,
            "biolink:OrganismTaxon",
        ):
            return "held_" + scope
    linked = facts["producer_close_matches"]
    if not linked:
        return "held_no_producer_close_match"
    expected = (
        PREFIX + "bacdive_" + str(strain_id),
        "object",
        "skos:closeMatch",
        "infores:bacdive",
    )
    if any(
        (r["bacdive_curie"], r["designation_role"], r["relation"], r["source"]) != expected
        for r in linked
    ):
        return "held_conflicting_producer_close_match"
    return None


def source_bindings(reader, index, selected, source):
    literal, prefix, rec = selected
    held = graph_disposition(source, literal, rec["bacdive_id"])
    if held:
        return {"disposition": held, "graph": source}
    route = accession_route(
        reader.db, original.indexed_records(index, literal), reader.malformed, literal, [], []
    )
    if route["resolution"] != "unique_exact_accession" or route["producer_encoding_alternatives"]:
        return {"disposition": "held_" + route["resolution"], "graph": source}
    (candidate,) = route["candidate_records"]
    require(
        (candidate["record_index"], candidate["bacdive_id"]) == (rec["index"], rec["bacdive_id"]),
        "Indexed source identity differs",
    )
    locations = sorted(
        (f["collection_field_pointer"], t["token_index"], t["character_span"])
        for f in candidate["matched_collection_fields"]
        for t in f["token_matches"]
    )
    require(
        locations
        == sorted((t["pointer"], t["token_index"], t["character_span"]) for t in rec["tokens"]),
        "A collection-field token or position differs",
    )
    keys = defaultdict(set)
    for role in ("record_doi_observations", "record_malformed_doi_leads"):
        for kind, key in identifiers(role, candidate[role]):
            keys[kind].add(key)
    for field in candidate["matched_collection_fields"]:
        for kind, key in identifiers("field_owner_references", field["field_owner_references"]):
            keys[kind].add(key)
    return {
        "disposition": "source_linked_compound_designation",
        "literal": literal,
        "collection_prefix": prefix,
        "graph": source,
        "retained_record": candidate,
        "identifier_keys": {role: sorted(values) for role, values in keys.items()},
    }


def release_row(reader, saved):
    n = saved["ordinal"]
    part = bisect_left(reader.ends, n)
    table, bits = reader.shard(part)
    offset = n - reader.census["partitions"][part]["first_row"]
    require(bits[offset // 8] & (1 << (offset % 8)), "Excluded occurrence")
    row = table.slice(offset, 1).to_pylist()[0]
    raw = row["source_row"]
    sha = digest(raw)
    oid = occurrence_id(
        manifest_sha256=original.RELEASE,
        member="merged-kg_edges.tsv",
        member_sha256=original.MEMBER,
        row_number=n,
        row_sha256=sha,
    )
    require(
        row["row_number"] == n
        and row["row_sha256"] == saved["row_sha256"] == sha
        and row["occurrence_id"] == oid,
        "Release occurrence differs",
    )
    header = reader.census["source"]["header"]
    classic, unsupported = original.endpoints(raw, header)
    cells = dict(zip(header, raw.decode().rstrip("\r\n").split("\t"), strict=True))
    require(
        not classic and {role: cells[role] for role in unsupported} == saved["endpoints"],
        "Classical overlap or unsupported endpoint differs",
    )
    direct, _ = locate(raw, header)
    require(bool(direct) is saved["explicit_locator"], "Explicit BacDive role differs")
    graph, _ = references({k: cells.get(k, "") for k in GRAPH_FIELDS})
    return oid, direct, sorted(graph)


def run(args):
    inventory = load_artifact_json(checked(args.inventory, INVENTORY))
    proof = load_artifact_json(checked(args.readback, READBACK))
    require(
        proof["verification"] == "passed" and proof["report_sha256"] == INVENTORY,
        "Unbound source inventory",
    )
    classical = load_artifact_json(checked(args.classic, ACCEPTED))
    require(classical["bindings"] == BINDINGS, "Classic route has different source authorities")
    namespaces = load_artifact_json(checked(args.namespaces, NAMESPACES))["prefixes"]
    rows = inventory["rows"]
    if args.phase == "canary":
        rows = [row for row in rows if row["ordinal"] == PILOT]
    require(len(rows) == (1 if args.phase == "canary" else 56370), "Unexpected selected population")
    wanted = sorted({token for row in rows for token in row["endpoints"].values()})
    source_choices, dispositions = {}, {}
    for curie in wanted:
        choice, reason = namespace_match(curie, inventory["spellings"][curie], namespaces)
        if choice:
            source_choices[curie] = choice
        else:
            dispositions[curie] = reason
    facts = graph_sources(args.kg, source_choices)
    original.applicable_readback(args.index_readback, LINEAGE["index_readback_sha256"], INDEX)
    counters, source_info, outputs = Counter(), {}, []
    distinct = defaultdict(set)
    with ExitStack() as stack:
        reader = stack.enter_context(
            open_lookup(args.census, args.scope, args.catalog, args.catalog_readback)
        )
        index = stack.enter_context(original.open_index(args.index, INDEX))
        explicit = {
            r[0]
            for r in reader.db.execute(
                "SELECT DISTINCT r.bacdive_id FROM records r JOIN doi_occurrences d USING(record_index) "
                "WHERE d.role IN ('reference_doi','bibliography_doi')"
            )
        }
        for curie, choice in source_choices.items():
            source_info[curie] = source_bindings(reader, index, choice, facts[curie])
            dispositions[curie] = source_info[curie]["disposition"]
        last = 0
        for saved in rows:
            n = saved["ordinal"]
            require(n > last, "Duplicate or unordered occurrence")
            last = n
            oid, direct, graph = release_row(reader, saved)
            qualified = sorted(
                {
                    curie
                    for curie in saved["endpoints"].values()
                    if dispositions[curie] == "source_linked_compound_designation"
                }
            )
            roles = defaultdict(set)
            for curie in qualified:
                for role, keys in source_info[curie]["identifier_keys"].items():
                    roles[role].update(keys)
                    distinct[role].update(keys)
            record = bool(roles["reference_doi"] or roles["bibliography_doi"])
            field_doi, field_pmid = bool(roles["field_literal_doi"]), bool(roles["field_pmid"])
            lead = record or field_doi or field_pmid
            previous = any(loc["bacdive_id"] in explicit for loc in direct)
            for flag, present in {
                "occurrences": True,
                "source_linked": bool(qualified),
                "record_bibliography_doi": record,
                "field_doi": field_doi,
                "field_pmid": field_pmid,
                "field_doi_or_pmid": field_doi or field_pmid,
                "any_publication": lead,
                "with_explicit_locator": bool(direct),
                "with_prior_explicit_bibliography": previous,
                "with_graph_identifier": bool(graph),
                "lead_with_any_explicit_locator": lead and bool(direct),
                "lead_with_prior_explicit_bibliography": lead and previous,
                "lead_with_graph": lead and bool(graph),
                "lead_without_prior_graph_or_explicit_bibliography": lead
                and not previous
                and not graph,
            }.items():
                counters[flag] += int(present)
            outputs.append(
                dict(
                    ordinal=n,
                    occurrence_id=oid,
                    row_sha256=saved["row_sha256"],
                    endpoints=saved["endpoints"],
                    source_linked=qualified,
                    explicit_locators=direct,
                    prior_explicit_bibliography=previous,
                    graph_identifiers=graph,
                )
            )
    return {
        "phase": args.phase,
        "bindings": {
            **BINDINGS,
            "source_inventory": INVENTORY,
            "inventory_readback": READBACK,
            "classic_aggregate": ACCEPTED,
            "namespaces": NAMESPACES,
            "producer_finalizer": FINALIZER,
            "producer_fingerprint": FINGERPRINT,
        },
        "counts": dict(counters),
        "distinct_keys_by_role": {k: sorted(v) for k, v in distinct.items()},
        "spelling_disposition_counts": dict(Counter(dispositions.values())),
        "endpoint_spelling_dispositions": dispositions,
        "linked_or_held_sources": source_info,
        "occurrences": outputs,
        "scientific_review_credit": 0,
        "production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    for name in (
        "kg",
        "census",
        "scope",
        "index",
        "index-readback",
        "catalog",
        "catalog-readback",
        "classic",
        "inventory",
        "readback",
        "namespaces",
        "output",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    value = run(args)
    save_once(args.output, encoded(value))
    print(args.phase, digest(args.output.read_bytes()), value["counts"])


if __name__ == "__main__":
    main()
