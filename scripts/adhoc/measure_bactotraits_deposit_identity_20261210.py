"""Audit unresolved #730 strain-record identities using frozen literal collection identifiers.

Inputs are the #730 result, native CSV, raw BacDive array and the release citation reader.
Output is a private identifier-only report with physical and source-row counts. 2026-12-10.
"""

import argparse
import csv
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from bactotraits_native_citations_20261210 import PINS
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from verify_bacdive_citation_sidecars_20261208 import accession_tokens, iter_records, raw_accessions

PREDECESSOR = "e06226a43d651346f642fa2a2b84357fb9fdb5ee201262d7d4bfe459d31963d8"
PILOT = "49442d95c7ea9ef2ef0cc1f5e21001f3edc0add8f4c24e827e9e64be4d0c9d71"
MIXED_ID = 17851
# Require two distinct named collections, not two versions of one collection prefix.
COLLECTIONS = {"ATCC", "BCCM", "CCUG", "CECT", "CIP", "DSM", "JCM", "KCTC", "LMG", "NCIMB",
               "NCTC", "VKM", "NBRC", "CGMCC", "KACC", "IAM", "IFO"}
INSTITUTIONS = {"BCCM": "BCCM/LMG", "LMG": "BCCM/LMG", "IFO": "NBRC", "NBRC": "NBRC"}
TOKEN = re.compile(r"([A-Z]+) [0-9][A-Za-z0-9.-]*")
ID = ("ordinal", "occurrence_id", "row_sha256")


def native_identifiers(path, wanted):
    data = checked(path, PINS["data/raw/BactoTraits_databaseV2_Jun2022.csv"]).splitlines(keepends=True)
    reader = csv.reader((line.decode("latin-1") for line in data), delimiter=";")
    next(reader)
    next(reader)
    header = [x.strip() for x in next(reader)]
    if header[1:3] != ["Bacdive_ID", "culture collection codes"] or header[8:10] != ["Genus", "Species"]:
        raise ValueError("Unexpected native identifier columns")
    native = {}
    native_owners = defaultdict(set)
    for row in reader:
        line = reader.line_num
        if len(row) > 2:
            for token in accession_tokens(row[2]):
                native_owners[token].add(line)
        if line in wanted:
            # The frozen candidate rows are all single physical lines. Check the exact prior digest.
            sha = digest(data[line - 1])
            if (sha, int(row[1])) != wanted[line]:
                raise ValueError("Native physical line or reported BacDive ID differs")
            native[line] = (int(row[1]), set(accession_tokens(row[2])), row[8], row[8] + " " + row[9])
    if wanted.keys() != native.keys():
        raise ValueError("Missing physical native row")
    return native, native_owners


def raw_identifiers(path, selected):
    ids = {value[0] for value in selected.values()}
    tokens = {token for value in selected.values() for token in value[1]}
    owners = defaultdict(set)
    raw = defaultdict(list)
    for idx, record in iter_records(path):
        bid = record["General"]["BacDive-ID"]
        seen = {token for _, text, _ in raw_accessions(record, idx) for token in accession_tokens(text)}
        for token in seen & tokens:
            owners[token].add(idx)
        if bid in ids:
            tax = record.get("Name and taxonomic classification", {})
            raw[bid].append((idx, tax.get("genus"), tax.get("species")))
    return raw, owners


def resolve(native, raw, owners, native_owners, line):
    bid, tokens, genus, species = native
    if len(raw) != 1:
        raise ValueError("Previous unique native-ID binding missing or ambiguous")
    idx, raw_genus, raw_species = raw[0]
    elsewhere = sorted(t for t in tokens if owners.get(t) and idx not in owners[t])
    absent = sorted(t for t in tokens if not owners.get(t))
    unique = sorted(t for t in tokens if owners.get(t) == {idx})
    reversible = sorted(t for t in unique if native_owners.get(t) == {line})
    collections = set()
    for token in reversible:
        match = TOKEN.fullmatch(token)
        if match and match[1] in COLLECTIONS:
            collections.add(INSTITUTIONS.get(match[1], match[1]))
    reasons = []
    if not tokens:
        reasons.append("no_native_deposit")
    if absent:
        reasons.append("native_token_absent_from_raw_array")
    if elsewhere:
        reasons.append("native_token_points_to_other_record")
    if not unique:
        reasons.append("no_unique_literal_deposit_on_target")
    if (genus, species) != (raw_genus, raw_species):
        reasons.append("native_and_raw_taxonomic_name_differ")
    if not reasons:
        raise ValueError("A selected row already satisfies the previous identity test")
    if bid == MIXED_ID:
        status = "historical_mixed_row_withheld"
    elif elsewhere:
        status = "deposit_points_to_other_record"
    elif absent:
        status = "deposit_not_recorded"
    elif len(collections) < 2:
        status = "fewer_than_two_corroborating_collections"
    else:
        status = "corroborated_record_identity"
    return dict(bacdive_id=bid, record_index=idx, previous_failure_reasons=reasons, status=status,
                native_deposits=sorted(tokens), unique_raw_deposits=unique,
                reversible_deposits=reversible, absent_deposits=absent,
                conflicting_deposits=elsewhere, unique_collections=sorted(collections))


def enrollment(prior):
    rows = prior["rows"]
    covered = {r["ordinal"] for r in rows if r["record_typed_keys"]}
    selected = {}
    wanted = {}
    for r in rows:
        if r["disposition"] == "strain_identity_not_reconciled":
            n, line = r["ordinal"], r["native_line"]
            key = (r["native_row_sha256"], r["candidate_bacdive_id"])
            if (n in covered or n in selected or wanted.setdefault(line, key) != key
                    or r["scope_disposition"] != "eligible" or not r["outside_old_named_routes"]):
                raise ValueError("Overlap, duplicate occurrence or changed native row")
            selected[n] = r
    if len(covered) != 46672 or len(selected) != 40003 or len(rows) != 87856:
        raise ValueError("Prior partition changed")
    return selected, wanted


def audit(args):
    prior = json.loads(gzip.decompress(checked(args.prior, PREDECESSOR)))
    selected, wanted = enrollment(prior)
    if args.ordinal is not None:
        if args.ordinal not in selected:
            raise ValueError("Selected original is outside the frozen residual")
        r = selected[args.ordinal]
        wanted = {r["native_line"]: wanted[r["native_line"]]}
        selected = {args.ordinal: r}
    native, native_owners = native_identifiers(args.kg / "data/raw/BactoTraits_databaseV2_Jun2022.csv", wanted)
    raw, owners = raw_identifiers(args.kg / "data/raw/bacdive_strains.json", native)
    resolved = {line: resolve(v, raw[v[0]], owners, native_owners, line) for line, v in native.items()}
    if args.discover:
        for n, r in selected.items():
            if resolved[r["native_line"]]["status"] == "corroborated_record_identity":
                print("First eligible canary ordinal", n)
                return
        print("No qualifying identity")
        return
    pilot = None
    if args.pilot:
        pilot = json.loads(gzip.decompress(checked(args.pilot, PILOT)))
        if len(pilot["occurrences"]) != 1 or pilot["prior_sha256"] != PREDECESSOR:
            raise ValueError("Expected one verified canary")
    sources = {}
    occurrences = []
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        for line, result in resolved.items():
            bid, idx = result["bacdive_id"], result["record_index"]
            if list(reader.db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (bid,))) != [(idx,)]:
                raise ValueError("The independent citation catalogue disagrees with the raw record")
            typed = []
            if result["status"] == "corroborated_record_identity":
                typed = list(reader.db.execute(
                    "SELECT DISTINCT normalized_doi FROM doi_occurrences WHERE record_index=? "
                    "AND role IN ('reference_doi','bibliography_doi') ORDER BY normalized_doi", (idx,)))
            sources[str(line)] = dict(**result, native_row_sha256=wanted[line][0],
                                      typed_record_keys=[k for (k,) in typed])
        for n, r in sorted(selected.items()):
            report = reader.lookup(n, r["occurrence_id"])
            if report["row_sha256"] != r["row_sha256"] or report["scope_disposition"] != "eligible":
                raise ValueError("September physical occurrence or scope differs")
            occurrences.append({**{k: r[k] for k in ID}, "native_line": r["native_line"]})
    if pilot:
        x = pilot["occurrences"][0]
        line = str(x["native_line"])
        if (x not in occurrences or pilot["sources"].get(line) != sources[line]
                or not sources[line]["typed_record_keys"]):
            raise ValueError("A successful same-path pilot must reproduce for the full population")
    counts = Counter()
    failure_rows = Counter()
    failure_originals = Counter()
    source_counts = Counter()
    for data in sources.values():
        source_counts[data["status"]] += 1
        failure_rows.update(data["previous_failure_reasons"])
    added = 0
    for r in occurrences:
        data = sources[str(r["native_line"])]
        counts[data["status"]] += 1
        failure_originals.update(data["previous_failure_reasons"])
        added += bool(data["typed_record_keys"])
    if pilot and counts["historical_mixed_row_withheld"] != 21:
        raise ValueError("Historical exclusion differs")
    summary = dict(occurrences=len(occurrences), source_rows=len(sources), source_rows_by_status=dict(source_counts),
                   occurrences_by_status=dict(counts), nonexclusive_source_failure_counts=dict(failure_rows),
                   nonexclusive_occurrence_failure_counts=dict(failure_originals), added_originals=added,
                   distinct_added_records=len({v["record_index"] for v in sources.values() if v["typed_record_keys"]}),
                   distinct_typed_keys=len({k for v in sources.values() for k in v["typed_record_keys"]}),
                   previous_union=prior["summary"]["union"],
                   eligible_release_total=prior["summary"]["union"] + prior["summary"]["outside_named_union"],
                   scientific_credit=0)
    if pilot:
        summary["union"] = summary["previous_union"] + added
        summary["outside_union"] = summary["eligible_release_total"] - summary["union"]
    payload = dict(prior_sha256=PREDECESSOR, sources=sources, occurrences=occurrences, summary=summary)
    data = gzip.compress((json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode(), mtime=0)
    publish(args.out, data)
    print(digest(data), json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("kg", "prior", "census", "scope", "catalog", "verifier-receipt"):
        cli.add_argument("--" + key, type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--discover", action="store_true", help="Return only the first eligible candidate ordinal")
    mode.add_argument("--ordinal", type=int)
    mode.add_argument("--pilot", type=Path)
    cli.add_argument("--out", type=Path)
    opts = cli.parse_args()
    if not opts.discover and not opts.out:
        cli.error("Output path required")
    audit(opts)
