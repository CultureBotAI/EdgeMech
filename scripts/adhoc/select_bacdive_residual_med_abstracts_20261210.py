"""Inventory exact September BacDive MED pairs beyond prior abstract work, December 10.

Uses only pinned local sources. Each output pair retains its key roles, prior
CORE evidence, competing work reservation and publication text availability.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import BODY, encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import (
    ENDPOINT,
    FIELDS,
    HOLDINGS,
    MED,
    REUSED,
    indexed_row,
    read_json,
    records,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FIELD = (
    "bacdive-field-med-abstracts-20261210/full-item.json",
    "def4a0bf57771559ac05989246a86b08b5a8becb8c7e2b1eedcbbe401c391a50",
)
ACTIVE = (
    "bacdive-current-reference-3527-20261210/joined-full.json",
    "4c0967b89ad1e4843a1351a88d13f83af0aac45400b9c077df61ced98b44108b",
)
PRIOR_PAGES = (
    "compiler-med-abstract-access-20261210/one.json",
    "7086b0d0fdf81a72f5d795990231355bcd6a998853b6a0430e5aedb632e08bdb",
)
LEGACY = (
    "microbedecoder-paper-evidence-20261210/sealed-ledger-456.json",
    "7a843efdcd51735165085a6c230a8799f6c35b78ece3d5b3bd23c51bdccfb9db",
)
STOCK = (
    "bacdive-residual-med-abstracts-20261210/m1-stock-2114.json",
    "a6f5627425684cefdb71eeff1d21150d8fb652e749c29dffb1a4029494b9cf3c",
)


def old_sources(root, library, field, catalog, expected, pairs):
    pages, found = {}, defaultdict(list)

    def inspect(raw, sha):
        if sha in pages:
            return
        page = json.loads(raw)
        if str(page.get("request", {}).get("resultType", "")).lower() != "core":
            return
        _, items = records(raw)
        pages[sha] = len(items)
        for item in items:
            key = (item.get("doi") or "").strip().lower(), item.get("pmid")
            if key in pairs and item.get("source") == "MED" and item.get("id") == key[1]:
                obs = indexed_row(item, sha)
                require(
                    all(old["abstract_sha256"] == obs["abstract_sha256"] for old in found[key]),
                    "Earlier CORE sources disagree for the same exact pair",
                )
                found[key].append(obs)

    for page in field["queried_pages"]:
        sha = page["sha256"]
        file = root / "bacdive-field-med-abstracts-20261210/responses" / page["response_file"]
        inspect(checked_file(file, sha), sha)
    for name, sha in REUSED.items():
        inspect(checked_file(root / "literature-463-epmc-abstracts-20261210" / name, sha), sha)
    for record in catalog.values():
        if record.get("source_url") == ENDPOINT and record.get("media_type") == "application/json":
            sha = record["object_sha256"]
            inspect(checked_file(library / "objects/sha256" / sha[:2] / sha, sha), sha)
    require(set(expected) <= pages.keys(), "An existing authenticated CORE page is missing")
    return found, pages


def prior_text(holdings, stock, legacy):
    sources = defaultdict(set)
    pmid_sources = defaultdict(set)
    for key, record in holdings["resources"].items():
        for host in ("m1", "m5"):
            for artifact in record[host]:
                if artifact["kind"] in BODY | {"abstract"}:
                    sources[key].add(host + "_2000_" + artifact["kind"])
    for record in stock.values():
        if record["kind"] in BODY | {"abstract"}:
            for ident in record["identifiers"]:
                if ident.startswith("doi:"):
                    sources[ident[4:].lower()].add("m1_2114_" + record["kind"])
                if ident.startswith("pmid:"):
                    pmid_sources[ident[5:]].add("m1_2114_pmid_" + record["kind"])
    for row in legacy["rows"]:
        for key, article in row["articles"].items():
            if article["role"] == "historical_correction_notice":
                continue
            for kind in article["prior_text_kinds"]:
                sources[key].add("historical_" + kind)
            if article["indexed_abstract"]:
                sources[key].add("historical_indexed_abstract")
            if "reading" in article:
                sources[key].add("historical_" + article["reading"]["extent"])
    return sources, pmid_sources


def rows_for(pairs, roles, active, observations, doi_text, pmid_text):
    rows = []
    for doi, pmid in sorted(pairs):
        found = observations.get((doi, pmid), [])
        old_text = sorted(set(doi_text.get(doi, ())) | set(pmid_text.get(pmid, ())))
        if doi in active:
            state = "active_separate_owner"
        elif found:
            state = "previously_measured_CORE"
        elif old_text:
            state = "other_retained_publication_text"
        else:
            state = "unmeasured_for_this_enrollment"
        raw_roles = roles[doi]
        rows.append(
            {
                "doi": doi,
                "pmid": pmid,
                "raw_role_counts": raw_roles,
                "selection": state,
                "active_owner": doi in active,
                "prior_core": found,
                "prior_text_sources": old_text,
            }
        )
    return rows


def selection(root, library):
    med = read_json(root, MED)
    pairs = {(r["doi"], r["pmid"]) for r in med["pairs"]}
    keys = {d for d, _ in pairs}
    require(
        len(med["pairs"]) == len(pairs) == len({p for _, p in pairs}) == 38287
        and len(keys) == 38286,
        "Wrong exact pair roster",
    )
    field = read_json(root, FIELD)
    active = {
        d for r in read_json(root, ACTIVE)["rows"] for d in r["current_candidate_dois"]
    } & keys
    roles = read_json(root, FIELDS)["doi_mention_counts"]
    require(
        len(active) == 3472
        and len(field["field_keys"]) == 3300
        and {d for d in keys if roles[d].get("unique_field_link")} == set(field["field_keys"]),
        "Changed active or prior scope",
    )
    stock = read_json(root, STOCK)
    old, pages = old_sources(
        root, library, field, stock, read_json(root, PRIOR_PAGES)["old_core_pages"], pairs
    )
    require(
        all((d, p["pmid"]) in old for d, r in field["field_keys"].items() for p in r["pairs"]),
        "Previously investigated field-pair missing",
    )
    r = rows_for(
        pairs,
        roles,
        active,
        old,
        *prior_text(read_json(root, HOLDINGS), stock, read_json(root, LEGACY)),
    )
    remaining = [v for v in r if v["selection"] == "unmeasured_for_this_enrollment"]
    return {
        "source_sha256": dict(
            (s, p) for s, p in (MED, FIELDS, HOLDINGS, FIELD, ACTIVE, PRIOR_PAGES, LEGACY, STOCK)
        ),
        "prior_core_pages": pages,
        "rows": r,
        "distinct_keys": len(keys),
        "pairs": len(pairs),
        "eligible_pairs": len(remaining),
        "eligible_keys": len({v["doi"] for v in remaining}),
        "selection_pairs": dict(Counter(v["selection"] for v in r)),
        "new_assessments": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "library", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    result = selection(args.root, args.library)
    blob = gzip.compress(encoded(result), mtime=0)
    publish(args.out, blob)
    print(digest(blob), result["selection_pairs"], result["eligible_keys"])


if __name__ == "__main__":
    main()
