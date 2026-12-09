"""Check two release producers for collection-identifier routes (#335/#398/#472, 2026-12-09).

Read original TSV endpoint and primary-source fields, #335 counts and #472's union.
Use one read-only binary stream. Write public aggregate counts and a previously
published control ordinal. The receipt includes no field values or research records.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once

BASE_SHA = "e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc"
UNION_SHA = "3c08e47e0fe03e758449f3ebb2ac372d10b7a786c6cfe513e44bb9da86e7a52e"
RELEASE_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
PILOT, PILOT_SHA = 649340, "83030d27e384dec17299e840571297dfcb6b29559d87f3294bf0deda94c26c92"
SOURCES = ("infores:metatraits", "infores:gtdb-metatraits")
PREFIX = b"kgmicrobe.strain:"
SIMPLE = re.compile(rb"kgmicrobe\.strain:[A-Z][A-Z0-9]*-[1-9][0-9]*")
COMPOUND = re.compile(rb"kgmicrobe\.strain:[A-Z][A-Z0-9]{1,15}-[1-9][0-9]*-[0-9]+")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def authenticated_json(path, expected):
    content = path.read_bytes()
    require(hashlib.sha256(content).hexdigest() == expected, f"Changed evidence: {path.name}")
    return json.loads(content)


def summarize_pair(counts, subject, obj):
    counts["occurrences"] += 1
    subj_hit, obj_hit = subject.startswith(PREFIX), obj.startswith(PREFIX)
    counts["subject_namespace"] += subj_hit
    counts["object_namespace"] += obj_hit
    if subj_hit or obj_hit:
        counts["either_namespace"] += 1
        simple = any(SIMPLE.fullmatch(t) for t in (subject, obj))
        compound = any(COMPOUND.fullmatch(t) for t in (subject, obj))
        counts["either_simple_form"] += simple
        counts["either_compound_form"] += compound
        counts["either_collection_form"] += simple or compound


def empty_counts():
    return dict.fromkeys(("occurrences", "subject_namespace", "object_namespace", "either_namespace",
                          "either_simple_form", "either_compound_form", "either_collection_form"), 0)


def run(kg, baseline_file, union_file, phase):
    base = authenticated_json(baseline_file, BASE_SHA)
    union = authenticated_json(union_file, UNION_SHA)["full_differential"]
    require(base["edge_member_sha256"] == RELEASE_SHA and base["eligible"] == union["eligible"],
            "Scope or release differs")
    counters = {s.encode(): empty_counts() for s in SOURCES}
    digest, control = hashlib.sha256(), None
    with (kg / "data/merged/20260929/merged-kg_edges.tsv").open("rb") as source:
        header = source.readline()
        digest.update(header)
        names = header.rstrip(b"\r\n").split(b"\t")
        require(names[:5] == [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"],
                "Required release-column layout differs")
        ordinal = 0
        for ordinal, raw in enumerate(source, 1):
            if phase == "full":
                digest.update(raw)
            if ordinal != PILOT and (phase == "canary" or b"metatraits\t" not in raw):
                continue
            fields = raw.split(b"\t", 5)
            require(len(fields) == 6, "Original row lacks expected columns")
            subj, obj, primary = fields[0], fields[2], fields[4]
            if ordinal == PILOT:
                require(hashlib.sha256(raw).hexdigest() == PILOT_SHA and primary == b"infores:metatraits",
                        "Different original pilot occurrence or producer")
                first = empty_counts()
                summarize_pair(first, subj, obj)
                control = {"ordinal": PILOT, "row_sha256": PILOT_SHA, "producer": primary.decode(), "counts": first}
            if primary in counters:
                summarize_pair(counters[primary], subj, obj)
            if phase == "canary":
                break
    require(control is not None, "Missing canary")
    results = {k.decode(): v for k, v in counters.items()}
    if phase == "full":
        require(digest.hexdigest() == RELEASE_SHA and ordinal == base["eligible"] + base["excluded"],
                "Original release hash or terminal row count differs")
        for name, counts in results.items():
            old = base["by_source"][name]
            require(counts["occurrences"] == old["eligible"] == old["overlap"]["neither"] and old["excluded"] == 0,
                    "Incompatible historical producer scope")
            counts["residual_lower_bound"] = counts["occurrences"] - counts["either_collection_form"]
            counts["residual_upper_bound"] = counts["occurrences"]
    return {"format": "metatraits-accession-namespace-extent/1", "phase": phase,
            "whole_graph_authenticated": phase == "full", "release_sha256": RELEASE_SHA,
            "baseline_sha256": BASE_SHA, "later_union_sha256": UNION_SHA, "scoped_residual": union["residual"],
            "canary": control, "producer_counts": results, "production_credit": 0, "scientific_review_credit": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("kg", "baseline", "union", "output"):
        parser.add_argument("--" + opt, required=True, type=Path)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    data = encoded(run(args.kg, args.baseline, args.union, args.phase))
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Persisted result differs")
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
