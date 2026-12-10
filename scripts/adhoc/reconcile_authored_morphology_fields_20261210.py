"""Reconcile the 167 authored originals with BacDive cell-shape and Gram observations.

2026-12-10, #345/#619/#699/#711. Read authenticated private evidence on M1.
Write private per-original source paths; no biological judgments are produced.
"""

import argparse
import gzip
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from replay_authored_bacdive_citations_20261210 import prepare_output_directory

DIRECT_INDEX = "authored-bacdive-citation-replay-20261210/final/index-full.json"
INPUTS = {
    DIRECT_INDEX: "255496781032882de66f962c3df0b7bfe605629bb538fdd433d8101d7698dc2f",
    "bacdive-shape-field-full-v2/occurrences.jsonl": "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514",
    "shape-field-doi-identification-20261210/full-700.json.gz": "b87d965b5944754eaab275bd1543499dfe7ffa0158200156f8b07af2d0002a0c",
    "signed-gram-field-coverage-20261210/full-620.json.gz": "4a8f0943df2f24d299084edf1977b6012ad1b8c47388b54ff58d991a45693686",
}
COMPILATION = "10.1128/msphere.00237-17"
GRAM = {"positive": "METPO:1000698", "negative": "METPO:1000699"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_inputs(root):
    direct_path, shape_path, shape_dois_path, gram_path = INPUTS

    def content(key):
        return checked(root / key, INPUTS[key])

    direct = json.loads(content(direct_path))
    shapes = {r["row_number"]: r for r in map(json.loads, content(shape_path).splitlines())}
    shape_dois = {
        r["row_number"]: r for r in json.loads(gzip.decompress(content(shape_dois_path)))["rows"]
    }
    gram = json.loads(gzip.decompress(content(gram_path)))
    grains = {r["ordinal"]: r for r in gram["occurrences"]}
    require(
        shapes.keys() == shape_dois.keys()
        and len(shapes) == 15576
        and len(grains) == 15615
        and not shapes.keys() & grains.keys(),
        "Wrong family inventory",
    )
    return direct["rows"], shapes, shape_dois, grains, gram["records_by_bacdive_id"]


def physical(reader, entry):
    n = entry["ordinal"]
    result = reader.lookup(n, entry["occurrence_id"])
    require(
        result["row_sha256"] == entry["row_sha256"] and result["scope_disposition"] == "eligible",
        "Released row or eligibility differs",
    )
    i = bisect_left(reader.ends, n)
    table, _ = reader.shard(i)
    raw = (
        table.slice(n - reader.census["partitions"][i]["first_row"], 1)
        .column("source_row")[0]
        .as_py()
    )
    fields = dict(
        zip(
            reader.census["source"]["header"], raw.rstrip(b"\r\n").decode().split("\t"), strict=True
        )
    )
    return {
        k: fields[k] for k in ("subject", "predicate", "object", "primary_knowledge_source")
    }, result


def normalized_fields(family, fields):
    """Retain each selected raw owner, its ordered references and their resolution."""
    shape = family == "cell_shape"
    result = []
    for field in fields:
        links = []
        for binding in field["reference_links" if shape else "bindings"]:
            items = []
            for item in binding["entries" if shape else "items"]:
                items.append(
                    {
                        "reference_pointer": item["reference_pointer" if shape else "pointer"],
                        "doi_mentions": item["doi_occurrences" if shape else "doi_mentions"],
                        **(
                            {
                                "reported_pmid": item["pubmed"],
                                "catalogue": item["catalogue"],
                                "doi_or_url": item["doi_or_url"],
                            }
                            if not shape
                            else {}
                        ),
                    }
                )
            links.append(
                {
                    "resolution": binding["resolution"],
                    "raw_reference": binding["raw_reference_id" if shape else "raw_id"],
                    "reference_locator": binding["ref_pointer"]
                    if shape
                    else field["reference_field"],
                    "candidate_items": items,
                }
            )
        result.append(
            {
                "field_pointer": field["field_pointer"],
                "raw_value": field["raw_shape" if shape else "raw_value"],
                "references": links,
            }
        )
    return result


def ownership(fields, mentions):
    direct = []
    for field in fields:
        for ref in field["references"]:
            if ref["resolution"] != "unique":
                continue
            (item,) = ref["candidate_items"]
            for m in item["doi_mentions"]:
                if m["role"] != "reference_doi":
                    continue
                match = [
                    x
                    for x in mentions
                    if x["role"] == m["role"]
                    and x["pointer"] == m["pointer"]
                    and x["normalized_doi"] == m["normalized_doi"]
                    and x["character_span"] == [m["start_char"], m["end_char"]]
                    and x["reference_pointer"] == item["reference_pointer"]
                ]
                require(
                    len(match) == 1, "Field-owned DOI does not bind a single direct-source item"
                )
                direct.append(
                    {
                        "field_pointer": field["field_pointer"],
                        "reference_locator": ref["reference_locator"],
                        "source_mention": match[0],
                    }
                )
    return direct


def make_row(entry, fields, release, family, source, links, expected_keys, direct_dir):
    require(
        release["subject"] == f"kgmicrobe.strain:bacdive_{source['bacdive_id']}"
        and release["predicate"] == "biolink:has_phenotype"
        and release["primary_knowledge_source"] == "infores:bacdive"
        and release["object"]
        == (source["object"] if family == "cell_shape" else GRAM[source["sign"]])
        and entry["occurrence_id"] == source["occurrence_id"]
        and entry["row_sha256"] == source["row_sha256"],
        "Original source, ordinal or endpoint differs",
    )
    direct = json.loads(checked(direct_dir / entry["file"], entry["report_sha256"]))
    require(
        all(entry[k] == direct[k] for k in ("ordinal", "occurrence_id", "row_sha256")),
        "Different direct report",
    )
    mentions = [
        m
        for s in direct["strains"]
        if s["bacdive_id"] == source["bacdive_id"] and s["resolution"] == "unique_raw_record"
        for r in s["records"]
        for m in r["doi_occurrences"]
    ]
    owners = normalized_fields(family, fields)
    exact = ownership(owners, mentions)
    keys = sorted({r["source_mention"]["normalized_doi"] for r in exact})
    require(
        keys == sorted(expected_keys), "Matched observation and enrolled field identifiers differ"
    )
    unique_ref = any(r["resolution"] == "unique" for field in owners for r in field["references"])
    if keys:
        status = (
            ("compilation_and_other" if len(keys) > 1 else "compilation_only")
            if COMPILATION in keys
            else "other_field_doi"
        )
    elif unique_ref:
        status = "resolved_field_reference_without_typed_doi"
    else:
        status = "field_without_resolved_reference" if owners else "no_matching_field"
    return {
        **{k: entry[k] for k in ("ordinal", "occurrence_id", "row_sha256", "report_sha256")},
        "family": family,
        "release": release,
        "source_disposition": source.get("status", source.get("disposition")),
        "field_class": status,
        "observations": owners,
        "field_paths": exact,
        "field_keys": keys,
        "shape_identifier_readback": links,
        "record_mentions": mentions,
    }


def summarize(rows):
    pairs = {(r["ordinal"], key) for r in rows for key in r["field_keys"]}
    roles = defaultdict(set)
    for row in rows:
        for m in row["record_mentions"]:
            roles[m["role"]].add(m["normalized_doi"])
    without = [r for r in rows if not r["field_keys"]]
    return {
        "originals": len(rows),
        "field_classes": dict(Counter(r["field_class"] for r in rows)),
        "field_linked_originals": len({n for n, _ in pairs}),
        "field_original_key_pairs": len(pairs),
        "distinct_field_keys": len({k for _, k in pairs}),
        "field_paths": sum(len(r["field_paths"]) for r in rows),
        "record_distinct_keys_by_role": {role: len(keys) for role, keys in sorted(roles.items())},
        "without_field_doi_record_role_combinations": dict(
            Counter(
                "+".join(sorted({m["role"] for m in r["record_mentions"]})) or "none"
                for r in without
            )
        ),
    }


def run(root, census, ordinal):
    enrolled, shapes, shape_dois, grams, gram_records = checked_inputs(root)
    candidates = [e for e in enrolled if ordinal is None or e["ordinal"] == ordinal]
    require(len(candidates) == (167 if ordinal is None else 1), "Unexpected enrollment")
    rows = []
    outside = Counter()
    with open_lookup(
        census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        for entry in candidates:
            n = entry["ordinal"]
            release, _ = physical(reader, entry)
            if n in shapes:
                src, ids = shapes[n], shape_dois[n]
                require(
                    all(src[k] == ids[k] for k in ("row_sha256", "occurrence_id")),
                    "Different shape identity",
                )
                family, fields, links, keys = (
                    "cell_shape",
                    src["matching_field_observations"],
                    ids["links"],
                    [x["literal_doi"] for x in ids["links"]],
                )
            elif n in grams:
                src = grams[n]
                records = gram_records[str(src["bacdive_id"])]
                fields = records[0]["observations"][src["sign"]] if len(records) == 1 else []
                require(
                    [f["field_pointer"] for f in fields] == src["fields"],
                    "Different signed field selection",
                )
                family, links, keys = "signed_gram", [], src["direct_doi_keys"]
            else:
                variable = (
                    release["primary_knowledge_source"] == "infores:bacdive"
                    and release["predicate"] == "biolink:has_phenotype"
                    and release["object"] == "METPO:1000700"
                )
                outside[
                    "variable_gram_outside_signed_inventory"
                    if variable
                    else "outside_field_inventories"
                ] += 1
                continue
            rows.append(
                make_row(
                    entry,
                    fields,
                    release,
                    family,
                    src,
                    links,
                    keys,
                    (root / DIRECT_INDEX).parent,
                )
            )
    return {
        "sources": INPUTS,
        "ordinal": ordinal,
        "physically_checked_originals": len(candidates),
        "outside": dict(outside),
        "rows": rows,
        "summary": summarize(rows),
        "by_family": {
            f: summarize([r for r in rows if r["family"] == f])
            for f in sorted({r["family"] for r in rows})
        },
        "new_review_credit": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for opt in ("evidence", "census", "output"):
        p.add_argument("--" + opt, type=Path, required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--ordinal", type=int)
    group.add_argument("--pilot", type=Path)
    args = p.parse_args()
    prepare_output_directory(args.output.parent)
    pilot = json.loads(gzip.decompress(checked(args.pilot, PILOT))) if args.pilot else None
    result = run(args.evidence, args.census, args.ordinal)
    if pilot:
        (case,) = pilot["rows"]
        require(
            [r for r in result["rows"] if r["ordinal"] == case["ordinal"]] == [case],
            "Pilot membership differs",
        )
    encoded = gzip_bytes(
        (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    publish(args.output, encoded)
    print(digest(encoded))


PILOT = "9b2c48314e0ce470fb324db9e0e7787569f821109df3ef254fe90fd593e552c5"
if __name__ == "__main__":
    main()
