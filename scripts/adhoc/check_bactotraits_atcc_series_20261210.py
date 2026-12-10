"""Check one ATCC BAA series separator in #737's missing-deposit partition on 2026-12-10.

Inputs are the frozen native CSV, raw BacDive records, previous result, and release/citation lookup.
Outputs are private identifier-only physical occurrence and source-record witnesses and counts.
"""

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from measure_bactotraits_deposit_identity_20261210 import (
    COLLECTIONS,
    INSTITUTIONS,
    MIXED_ID,
    TOKEN,
    native_identifiers,
)
from verify_bacdive_citation_sidecars_20261208 import accession_tokens, iter_records, raw_accessions

PRIOR = "37c0124f51f527adc03d905334b155afb1d7c7662541a40869ca6f5d563617af"
PILOT_ORDINAL = 1778016
PILOT_SHA = "4f38f2eb57de9bfa61c39dd0988879194bf57e7dda52dbcffe4097d00d6e21e8"
BAA = re.compile(r"ATCC BAA ([1-9][0-9]*)")


def variant(token):
    match = BAA.fullmatch(token)
    return "ATCC BAA-" + match[1] if match else None


def raw_deposits(path, tokens):
    owners = defaultdict(lambda: defaultdict(list))
    ids = defaultdict(list)
    for idx, raw in iter_records(path):
        bid = raw["General"]["BacDive-ID"]
        ids[bid].append(idx)
        for ptr, text, _ in raw_accessions(raw, idx):
            for token in set(accession_tokens(text)) & tokens:
                owners[token][idx].append(ptr)
    return owners, ids


def identify(line, source, native, native_owners, owners, ids):
    idx = source["record_index"]
    bid, tokens, _, _ = native
    if (bid == MIXED_ID or ids[bid] != [idx] or tokens != set(source["native_deposits"])
            or any(owners.get(t) and idx not in owners[t] for t in tokens)):
        raise ValueError("Contradiction with the enrolled native/raw identity or known exclusion")
    missing = sorted(t for t in tokens if not owners.get(t))
    if not missing or missing != source["absent_deposits"]:
        raise ValueError("Original missing token set differs")
    evidence = dict(bacdive_id=bid, record_index=idx, native_row_sha256=source["native_row_sha256"],
                    missing_deposits=missing, status="outside_selected_literal_pattern")
    if len(missing) != 1 or not (paired := variant(missing[0])):
        return evidence
    token = missing[0]
    evidence.update(native_series_token=token, proposed_raw_series_token=paired)
    if set(native_owners[token]) | set(native_owners.get(paired, ())) != {line}:
        return {**evidence, "status": "series_not_unique_in_native_csv"}
    raw_match = owners.get(paired, {})
    if set(raw_match) != {idx}:
        return {**evidence, "status": "raw_series_absent_ambiguous_or_assigned_elsewhere",
                "raw_candidate_count": len(raw_match), "contains_expected_record": idx in raw_match}
    corroborating = []
    prefixes = set()
    for t in sorted(tokens - {token}):
        name = TOKEN.fullmatch(t)
        if (name and name[1] != "ATCC" and name[1] in COLLECTIONS and
                native_owners[t] == {line} and set(owners[t]) == {idx}):
            prefixes.add(INSTITUTIONS.get(name[1], name[1]))
            corroborating.append({"literal": t, "raw_field_pointers": owners[t][idx]})
    evidence.update(raw_token=paired, raw_field_pointers=raw_match[idx], corroborating_deposits=corroborating,
                    corroborating_collection_prefixes=sorted(prefixes))
    if len(prefixes) < 2:
        return {**evidence, "status": "fewer_than_two_unchanged_other_collections"}
    return {**evidence, "status": "verified_series_separator"}


def run(args):
    prior = json.loads(gzip.decompress(checked(args.prior, PRIOR)))
    held = {int(line): r for line, r in prior["sources"].items() if r["status"] == "deposit_not_recorded"}
    rows = [r for r in prior["occurrences"] if r["native_line"] in held]
    previously_added = {r["ordinal"] for r in prior["occurrences"]
                        if prior["sources"][str(r["native_line"])]["typed_record_keys"]}
    if (len(held) != 552 or len(rows) != 4682 or len({r["ordinal"] for r in rows}) != len(rows)
            or {r["ordinal"] for r in rows} & previously_added):
        raise ValueError("Previous missing-token partition or overlap differs")
    pilot = None
    if args.pilot:
        pilot = json.loads(gzip.decompress(checked(args.pilot, PILOT_SHA)))
    else:
        rows = [r for r in rows if r["ordinal"] == PILOT_ORDINAL]
        if len(rows) != 1:
            raise ValueError("Held pilot identity missing")
        line = rows[0]["native_line"]
        held = {line: held[line]}
    wanted = {line: (s["native_row_sha256"], s["bacdive_id"]) for line, s in held.items()}
    native, native_owners = native_identifiers(args.kg / "data/raw/BactoTraits_databaseV2_Jun2022.csv", wanted)
    tokens = {t for _, native_tokens, _, _ in native.values() for t in native_tokens}
    tokens |= {other for t in tokens if (other := variant(t))}
    owners, ids = raw_deposits(args.kg / "data/raw/bacdive_strains.json", tokens)
    results = {}
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        for line, source in held.items():
            evidence = identify(line, source, native[line], native_owners, owners, ids)
            keys = []
            if evidence["status"] == "verified_series_separator":
                idx, bid = source["record_index"], source["bacdive_id"]
                if list(reader.db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (bid,))) != [(idx,)]:
                    raise ValueError("Raw and frozen citation catalogue identities differ")
                keys = [key for key, in reader.db.execute(
                    "SELECT DISTINCT normalized_doi FROM doi_occurrences WHERE record_index=? "
                    "AND role IN ('reference_doi','bibliography_doi') ORDER BY normalized_doi", (idx,))]
            results[str(line)] = {**evidence, "typed_record_keys": keys}
        for row in rows:
            release = reader.lookup(row["ordinal"], row["occurrence_id"])
            if release["row_sha256"] != row["row_sha256"] or release["scope_disposition"] != "eligible":
                raise ValueError("Release identity changed")
    if pilot:
        first = [r for r in rows if r["ordinal"] == PILOT_ORDINAL]
        line = str(first[0]["native_line"])
        if (first != pilot["occurrences"] or pilot["sources"] != {line: results[line]}
                or not results[line]["typed_record_keys"]):
            raise ValueError("Successful pinned single-case outcome required")
    by_original = Counter(results[str(r["native_line"])]["status"] for r in rows)
    added = sum(bool(results[str(r["native_line"])]["typed_record_keys"]) for r in rows)
    keys = {k for s in results.values() for k in s["typed_record_keys"]}
    summary = dict(rows=len(held), originals=len(rows), by_occurrence=dict(by_original),
                   by_native_row=dict(Counter(s["status"] for s in results.values())), added_originals=added,
                   distinct_doi_records=len({s["record_index"] for s in results.values() if s["typed_record_keys"]}),
                   distinct_record_keys=len(keys), field_reviews=0)
    if pilot:
        summary["union"] = prior["summary"]["union"] + added
        summary["outside_union"] = prior["summary"]["eligible_release_total"] - summary["union"]
    report = dict(prior_sha256=PRIOR, sources=results, occurrences=rows, summary=summary)
    data = gzip.compress((json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode(), mtime=0)
    publish(args.out, data)
    print(digest(data), json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "prior", "census", "scope", "catalog", "verifier-receipt", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--pilot", type=Path)
    args = cli.parse_args()
    run(args)
