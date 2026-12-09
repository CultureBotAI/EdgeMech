"""Independently reopen a saved unsupported-endpoint projection, issue #321, 2026-12-09.

Check release rows and eligibility against the census, then reconstruct every
collection token position directly from the entire frozen BacDive JSON array.
Save counts and source digests after verifying semantic equality.
"""

import argparse
import json
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

import lookup_release_bacdive_citations_20261209 as lookup
from bacdive_citation_json_20261208 import load_artifact_json
from locate_unsupported_strain_sources_20261209 import INDEX, INDEX_RECEIPT, PREFILTER
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records, raw_accessions, same_json

PREFIX = "kgmicrobe.strain:"


def raw_spellings(raw_path, wanted):
    grouped = defaultdict(dict)
    for index, record in iter_records(raw_path):
        for pointer, field, _ in raw_accessions(record, index):
            offset = 0
            for token_index, segment in enumerate(field.split(",")):
                literal = segment.strip()
                cleaned = re.sub(r'[()"]', "", literal).strip()
                term = PREFIX + re.sub(r"[ :]", "-", cleaned)
                if literal and term in wanted:
                    source = grouped[term].setdefault(
                        index, {"index": index, "bacdive_id": record["General"]["BacDive-ID"],
                                "tokens": []},
                    )
                    start = offset + len(segment) - len(segment.lstrip())
                    source["tokens"].append({"pointer": pointer, "literal": literal,
                                             "token_index": token_index,
                                             "character_span": [start, start + len(literal)]})
                offset += len(segment) + 1
    expected = {}
    for term in sorted(wanted):
        values = list(grouped[term].values())
        literals = {item["literal"] for source in values for item in source["tokens"]}
        if len(values) > 1:
            state = "multiple_raw_records"
        elif len(literals) > 1:
            state = "multiple_literal_spellings_in_one_record"
        elif values:
            state = "one_raw_record_one_literal"
        else:
            state = "no_raw_collection_match"
        expected[term] = {"disposition": state, "raw_records": values}
    return expected


def selected_rows(report, reader, prefilter, phase):
    parts = [p for p in prefilter["partitions"] if p["counts"]["unsupported_only"]
             and (phase == "full" or p["partition"] == 150)]
    if not same_json(report["partitions"], [p["partition"] for p in parts]):
        raise ValueError("Unexpected partitions in saved projection")
    wanted = set()
    actual_counts = Counter()
    previous = 0
    header = reader.census["source"]["header"]
    for row in report["rows"]:
        ordinal = row["ordinal"]
        if type(ordinal) is not int or not previous < ordinal <= reader.ends[-1]:
            raise ValueError("Duplicated, reordered or invalid occurrence")
        previous = ordinal
        pi = bisect_left(reader.ends, ordinal)
        table, bits = reader.shard(pi)
        pos = ordinal - reader.census["partitions"][pi]["first_row"]
        if not bits[pos // 8] & (1 << (pos % 8)):
            raise ValueError("An excluded occurrence entered the report")
        original = table.slice(pos, 1).to_pylist()[0]
        data = original["source_row"]
        values = data.decode().rstrip("\r\n").split("\t")
        fields = {role: values[header.index(role)] for role in ("subject", "object")}
        terms = {}
        for role, term in fields.items():
            slug = term.removeprefix(PREFIX)
            if term.startswith(PREFIX) and not slug.startswith("bacdive_"):
                if len(slug) > 3 and re.fullmatch(r"[A-Z][A-Z0-9]*-[1-9][0-9]*", slug, re.ASCII):
                    raise ValueError("Previously supported endpoint in the projection")
                terms[role] = term
        if not terms or original["row_number"] != ordinal or not same_json(row, {
            "ordinal": ordinal, "row_sha256": lookup.digest(data), "endpoints": terms,
            "explicit_locator": bool(lookup.locate(data, header)[0]),
        }):
            raise ValueError("Saved endpoint differs from the frozen original release row")
        wanted.update(terms.values())
        actual_counts[pi] += 1
    expected = {p["partition"]: p["counts"]["unsupported_only"] for p in parts}
    if actual_counts != expected:
        raise ValueError("Count of distinct eligible occurrences differs by partition")
    return wanted


def verify(path, raw_path, prefilter_path, census_dir, scope_dir, phase):
    data = path.read_bytes()
    report = load_artifact_json(data)
    prefilter = json.loads(lookup.checked(prefilter_path, PREFILTER))
    census = json.loads(lookup.checked(census_dir / "census-manifest.json", lookup.CENSUS))
    scope = json.loads(lookup.checked(scope_dir / "selected-scope-manifest.json", lookup.SCOPE))
    reader = lookup.ReleaseLookup(census_dir, scope_dir, census, scope, None, None)
    wanted = selected_rows(report, reader, prefilter, phase)
    expected = raw_spellings(raw_path, wanted)
    counts = Counter("+".join(sorted({expected[t]["disposition"] for t in r["endpoints"].values()}))
                     for r in report["rows"])
    metadata = {
        "phase": phase, "census_sha256": lookup.CENSUS, "scope_sha256": lookup.SCOPE,
        "release_member_sha256": lookup.MEMBER, "prefilter_sha256": PREFILTER,
        "raw_bacdive_sha256": lookup.RAW, "index_sha256": INDEX,
        "index_receipt_sha256": INDEX_RECEIPT, "occurrences": sum(counts.values()),
        "distinct_endpoint_spellings": len(expected), "by_endpoint_disposition": dict(counts),
        "explicit_locators": sum(r["explicit_locator"] for r in report["rows"]),
        "scientific_review_credit": 0, "additional_bibliographic_coverage_awarded": 0,
    }
    if not same_json(report, {**metadata, "partitions": report["partitions"], "rows": report["rows"],
                              "spellings": expected}):
        raise ValueError("Saved raw token positions, dispositions or source bindings differ")
    return {**metadata, "report_sha256": lookup.digest(data), "verification": "passed"}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "raw", "prefilter", "census", "scope", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--phase", choices=("canary", "full"), required=True)
    args = cli.parse_args()
    result = encoded(verify(args.report, args.raw, args.prefilter, args.census, args.scope,
                            args.phase))
    save_once(args.output, result)
    if args.output.read_bytes() != result:
        raise ValueError("Saved readback differs")
    print(lookup.digest(result))
