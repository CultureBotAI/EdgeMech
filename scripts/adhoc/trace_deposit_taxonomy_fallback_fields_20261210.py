"""Compare frozen raw rank labels with the released endpoint where the numeric selector had no ID.

Read the private taxonomy result and original BacDive download. Preserve the record's rank,
its own reference links and the limits of historical lookup evidence. 2026-12-10.
"""

import argparse
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import ijson
from audit_bacdive_deposit_references_20261210 import (
    ID,
    checked,
    digest,
    encoded,
    iter_records,
    publish,
    require,
)
from trace_bacdive_deposit_taxonomy_20261210 import ids
from trace_other_deposit_taxonomy_producer_20261210 import CORE
from verify_bacdive_citation_sidecars_20261208 import nested_entries
from verify_bacdive_doi_catalog_20261209 import reference_id

RANKS = ("species", "genus", "family", "order", "class", "phylum", "domain")
PILOT = 2907608
EARLIER = "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a"
EARLIER_CHECK = "c700ec95ab0e7ba3ad6950555ec94a158bc29c042b194a231df2904887e1d4ba"


def rank_matches(classification, record_info, idx, label):
    matches = []
    fields = dict(nested_entries(classification, "Name and taxonomic classification", f"/{idx}"))
    for item in record_info["classification"]:
        ptr = item["owner"]
        owner = fields[ptr]
        ref = owner.get("@ref", [])
        refs = ref if isinstance(ref, list) else [ref]
        require(
            [reference_id(r) for r in refs] == [r["id"] for r in item["links"]],
            "Classification reference changed",
        )
        for rank in RANKS:
            if label and owner.get(rank) == label:
                matches.append(
                    {
                        "rank": rank,
                        "pointer": ptr + "/" + rank,
                        "owner": ptr,
                        "links": item["links"],
                    }
                )
    return matches


def prior_witnesses(root):
    folder = root / "taxonomy-cache-review"
    prior = json.loads(checked(folder / "named-full.json", EARLIER))
    check = json.loads(checked(folder / "independent-named-full.json", EARLIER_CHECK))
    require(
        len(prior["rows"]) == check["counts"]["eligible_occurrences"] == 815,
        "Earlier cache review differs",
    )
    direct = defaultdict(list)
    deposits = {}
    for r in prior["rows"]:
        evidence = {
            k: r[k]
            for k in (
                "release_ordinal",
                "occurrence_id",
                "release_row_sha256",
                "automated_disposition",
                "individual_producer_review",
                "independent_rejection",
            )
        }
        if r["deposit"]:
            deposits[r["occurrence_id"]] = evidence
        else:
            direct[r["raw_index"], r["bacdive_id"], r["source"]["object"]].append(evidence)
    require(len(deposits) == check["counts"]["deposits"] == 2, "Wrong earlier deposit set")
    return direct, deposits


def report(root, source, raw, one):
    direct, deposits = prior_witnesses(root)
    blob = checked(source, CORE)
    with gzip.open(io.BytesIO(blob)) as fh:
        rows = [
            r
            for r in ijson.items(fh, "rows.item")
            if r["owners"] and all(o["selected_numeric_target"] is None for o in r["owners"])
        ]
    require(len(rows) == 1079, "Wrong native numeric-selector residual")
    if one:
        rows = [r for r in rows if r["ordinal"] == PILOT]
    wanted = {str(o["index"]) for r in rows for o in r["owners"]}
    with gzip.open(io.BytesIO(blob)) as fh:
        fields = {
            int(k): v for k, v in ijson.kvitems(fh, "candidate_taxonomy_records") if k in wanted
        }
    actual = {idx: rec for idx, rec in iter_records(raw) if idx in fields}
    require(len(fields) == len(wanted) == len(actual), "Missing enrolled raw record")
    result = []
    for row in rows:
        nodes = row["node_witnesses"]
        label = (
            nodes[0]["name"]
            if len(nodes) == 1 and nodes[0]["category"] == "biolink:OrganismTaxon"
            else None
        )
        evidence = []
        for owner in row["owners"]:
            idx = owner["index"]
            require(owner["bacdive_id"] == actual[idx]["General"]["BacDive-ID"], "Wrong raw owner")
            evidence.append(
                {
                    "index": idx,
                    "bacdive_id": owner["bacdive_id"],
                    "matches": rank_matches(actual[idx], fields[idx], idx, label),
                    "earlier_direct_originals": direct.get(
                        (idx, owner["bacdive_id"], row["target"]), []
                    ),
                }
            )
        strict = evidence[0]["matches"] if row["qualified_single_owner"] else []
        doi, pmid, registry = ids(strict)
        exact = deposits.get(row["occurrence_id"])
        if exact:
            require(
                (row["ordinal"], row["row_sha256"])
                == (exact["release_ordinal"], exact["release_row_sha256"]),
                "Earlier deposit identity differs",
            )
        result.append(
            {
                **{k: row[k] for k in ID},
                "target": row["target"],
                "node_label": label,
                "owners": evidence,
                "earlier_exact_deposit_original": exact,
                "unique_rank_doi": doi,
                "unique_rank_pmid": pmid,
                "unique_rank_registry": registry,
            }
        )
    return product(result)


def product(result):
    state = Counter()
    for r in result:
        ranks = sorted({m["rank"] for o in r["owners"] for m in o["matches"]})
        state["+".join(ranks) if ranks else "no_literal_rank"] += 1
    return {
        "source": CORE,
        "earlier_cache_review": EARLIER,
        "earlier_cache_independent_check": EARLIER_CHECK,
        "rows": result,
        "matched_rank_sets": dict(state),
        "shares_record_and_target_with_prior_cache_review": sum(
            any(o["earlier_direct_originals"] for o in r["owners"]) for r in result
        ),
        "earlier_exact_deposit_originals": sum(
            bool(r["earlier_exact_deposit_original"]) for r in result
        ),
        "originals_with_unique_rank_doi": sum(bool(r["unique_rank_doi"]) for r in result),
        "originals_with_unique_rank_pmid": sum(bool(r["unique_rank_pmid"]) for r in result),
        "originals_with_unique_rank_registry_doi": sum(
            bool(r["unique_rank_registry"]) for r in result
        ),
        "distinct_unique_rank_dois": sorted({k for r in result for k in r["unique_rank_doi"]}),
        "new_individual_assessments": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "raw", "out"):
        p.add_argument("--" + key, required=True, type=Path)
    phase = p.add_mutually_exclusive_group(required=True)
    phase.add_argument("--one", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = p.parse_args()
    data = report(args.root, args.source, args.raw, args.one)
    (pilot,) = (r for r in data["rows"] if r["ordinal"] == PILOT)
    require(
        any(m["rank"] == "family" for o in pilot["owners"] for m in o["matches"]),
        "Pilot does not exercise the family-level comparison",
    )
    if not args.one:
        first = args.verified_pilot.read_bytes()
        require(first == encoded(product([pilot])), "Private pilot differs")
        data["verified_pilot_sha256"] = digest(first)
    out = encoded(data)
    publish(args.out, out)
    print(digest(out))


if __name__ == "__main__":
    main()
