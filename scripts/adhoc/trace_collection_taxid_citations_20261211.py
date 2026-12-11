"""Reconcile #794 collection assignments with archived NCBI citations and BacDive DOI roles.

Read the frozen collection sources, original accession fields and taxdump locally.
Write a private factored lookup after an independently saved one-original pilot. 2026-12-11.
"""

import argparse
import gzip
import hashlib
import json
import os
import sqlite3
import stat
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_private_report_20261210 import publish
from collection_taxid_deposit_owners_20261211 import add_encoding_witnesses, deposit_owners
from ncbi_taxdump_citation_rows_20261211 import native
from trace_bacdive_deposit_taxonomy_20261210 import checked
from trace_bacdive_direct_taxid_citations_20261211 import (
    GUARDS,
    ROSTER,
    TAXDUMP,
    checked_dump,
    encode,
)

PILOT_DIGEST = "389f5366c0ca28b9818654953525397c2203934d670754f1b825fb4dc0b0cc37"
TAXONOMY = (
    "6e12e4363a066be17d87b50450ad46de94d02294d3150bee1a7a6f87686cec2c",
    "d586980eb4c98c318675ca5e4aff14e486b957c378b3736a65158e3afd8fcf76",
)
DEPOSITS = (
    "a0e95e55069cabaf767f247cbd237e23d190757ffb65a4b33bd2601686b5faaa",
    "075992bce97618b50061ec4947fc35e8c449c32ca4bb16eaa9d930fa6e6e70e8",
)
DIRECT = (
    "28917692e254eb4d709ccd04b942f654ba419cd5c173d585a9078c985c4b65cb",
    "57fa5efece3b6f090c56e28cca92ed21d0be88fe99dc0be255b28100f2932418",
)
FALLBACK = "365d9e6757ce817f5f27a3538912e5e85b83d436267f815849d86569e8a3e9dc"
ENCODING = "0d45dc452e14ffa01f16eec19fd587c0d9daed92cccbaddb9957c8a376a4dd40"
CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
ID_FIELDS = ("ordinal", "occurrence_id", "row_sha256")
ROLES = ("reference_doi", "bibliography_doi", "record_doi", "text_candidate")


def packed(path, digest):
    return json.loads(gzip.decompress(checked(path, digest)))


def verified_pilot(path, digest):
    if not digest:
        raise ValueError("The pilot must be enrolled before expansion")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(opened.st_mode)
            or stat.S_IMODE(opened.st_mode) != 0o600
            or opened.st_uid != os.geteuid()
        ):
            raise ValueError("Expected an owned mode-0600 regular pilot")
        data = stream.read()
        after = path.lstat()
        if (
            not os.path.samestat(opened, after)
            or after.st_mode != opened.st_mode
            or after.st_uid != opened.st_uid
            or hashlib.sha256(data).hexdigest() != digest
        ):
            raise ValueError("Pilot identity, mode, owner or enrolled bytes differ")
    return json.loads(gzip.decompress(data))


def direct_identities(root, full):
    if full:
        path = root / "bacdive-direct-taxid-citations-20261211/verified/full.json.gz"
        rows = packed(path, DIRECT[1])["originals"]
    else:
        path = root / "bacdive-collection-taxid-source-pilot-20261211/same-record-and-target.json"
        rows = [json.loads(checked(path, DIRECT[0]))["original"]]
    return identity_sets(rows), {r["target"] for r in rows}


def identity_sets(rows):
    out = {key: {r[key] for r in rows} for key in ID_FIELDS}
    if any(len(s) != len(rows) for s in out.values()):
        raise ValueError("Repeated physical identity")
    return out


def cohort(rows, direct, full):
    primary = [r for r in rows if r["source"] == "infores:bacdive"]
    excluded = [r for r in rows if r["source"] != "infores:bacdive"]
    if (len(primary), len(excluded), len(direct["ordinal"])) != (
        (151558, 58, 99381) if full else (1, 0, 1)
    ):
        raise ValueError("Unexpected collection or direct-source population")
    collection = identity_sets(rows)
    if any(collection[k] & direct[k] for k in ID_FIELDS):
        raise ValueError("The collection and direct physical identities overlap")
    if any(r["source"] != "infores:metatraits" for r in excluded):
        raise ValueError("Unexpected excluded producer")
    return primary, [
        {k: r[k] for k in (*ID_FIELDS, "source", "subject", "predicate", "target", "producer")}
        for r in excluded
    ]


def add_record_mentions(catalog, raw_records, wanted):
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(catalog, CATALOG))
        db.row_factory = sqlite3.Row
        db.execute("CREATE TEMP TABLE selected(record_index INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO selected VALUES (?)", ((idx,) for idx in wanted))
        for entry in db.execute(
            "SELECT record_index, bacdive_id FROM selected JOIN records USING(record_index)"
        ):
            idx = entry["record_index"]
            if wanted[idx] != entry["bacdive_id"]:
                raise ValueError("Source catalog assigns a different BacDive identifier")
            raw_records[str(idx)].update(bacdive_id=wanted[idx], record_doi_mentions=[])
        if any("record_doi_mentions" not in r for r in raw_records.values()):
            raise ValueError("Source record absent from the authenticated catalog")
        for row in db.execute(
            "SELECT o.* FROM selected JOIN doi_occurrences AS o USING(record_index) "
            "ORDER BY o.record_index, o.pointer, o.start_char, o.end_char, o.rowid"
        ):
            item = dict(row)
            idx = item.pop("record_index")
            if item["role"] not in ROLES:
                raise ValueError("Unrecognized DOI occurrence role")
            raw_records[str(idx)]["record_doi_mentions"].append(item)


def attach(originals, raw, deposit_records):
    owners = {}
    for row in originals:
        if (
            row["predicate"] != "biolink:subclass_of"
            or not row["subject"].startswith("kgmicrobe.strain:")
            or row["subject"].startswith("kgmicrobe.strain:bacdive_")
            or not row["target"].startswith("NCBITaxon:")
            or not row["target"][10:].isdigit()
            or not row["producer_canonical"]
            or not row["owners"]
        ):
            raise ValueError("Original lies outside the canonical primary collection cohort")
        row["deposit_citation_owners"] = deposit_owners(row, deposit_records)
        for owner in row["owners"]:
            index, bid = owner["index"], owner["bacdive_id"]
            if owners.setdefault(index, bid) != bid or str(index) not in raw:
                raise ValueError("Inconsistent collection claimant identity")
    return owners


def one(report, row):
    indices = {str(o["index"]) for o in row["owners"]}
    target = row["target"].removeprefix("NCBITaxon:")
    taxon = report["taxa"][target]
    return dict(
        original=row,
        raw_records={i: report["raw_records"][i] for i in indices},
        rank_fallback=report["rank_fallback"].get(str(row["ordinal"])),
        taxon=taxon,
        citations={m["cit_id"]: report["citations"][m["cit_id"]] for m in taxon["citations"]},
    )


def summarize(rows, raw, taxa, citations, ranks, roster):
    counts, multiplicity, target_status, mention_counts = Counter(), Counter(), Counter(), Counter()
    keys = defaultdict(set)
    memberships = sum(len(t["citations"]) for t in taxa.values())
    for record in raw.values():
        for item in record["record_doi_mentions"]:
            role = item["role"]
            mention_counts[role] += 1
            keys[role].add(item["normalized_doi"])
    for r in rows:
        t = taxa[r["target"].removeprefix("NCBITaxon:")]
        states = [k for k in ("nodes", "merged", "deleted") if t[k]]
        if len(states) > 1:
            raise ValueError("Conflicting archive TaxID status")
        target_status[states[0] if states else "absent"] += 1
        original_citations = [citations[x["cit_id"]] for x in t["citations"]]
        native_keys = {item["key"] for c in original_citations for item in c["doi_literals"]}
        own = {key for owner in r["deposit_citation_owners"] for key in owner["strict_doi"]}
        possible = {key for owner in r["deposit_citation_owners"] for key in owner["possible_doi"]}
        name = set(r["strict_name_doi"])
        num = set(r["strict_numeric_doi"])
        rank = set(ranks.get(str(r["ordinal"]), {}).get("unique_rank_doi", []))
        rank_registry = set(ranks.get(str(r["ordinal"]), {}).get("unique_rank_registry", []))
        name_registry = set(r["strict_name_registry_doi"])
        for label, values in (
            ("strict_deposit", own),
            ("possible_deposit", possible),
            ("strict_name", name),
            ("strict_numeric", num),
            ("strict_name_registry", name_registry),
            ("rank_fallback", rank),
            ("rank_fallback_registry", rank_registry),
            ("native_taxon", native_keys),
        ):
            keys[label].update(values)
            counts[label + "_doi"] += bool(values)
        counts["native_citation"] += bool(original_citations)
        counts["strict_owner_token"] += r["qualified_single_owner"]
        for state in {owner["resolution"] for owner in r["deposit_citation_owners"]}:
            counts["any_deposit_owner_" + state] += 1
        qualified_dois = own | name | num | rank | name_registry | rank_registry
        counts["native_citation_without_qualified_field_doi"] += (
            bool(original_citations) and not qualified_dois
        )
        counts["native_citation_with_only_possible_deposit_doi_among_these_fields"] += (
            bool(original_citations) and not qualified_dois and bool(possible)
        )
        counts["native_medline_nonzero"] += any(c["medline_id"] != "0" for c in original_citations)
        counts["native_pubmed_nonzero"] += any(c["pubmed_id"] != "0" for c in original_citations)
        counts["strict_name_pmid"] += bool(r["strict_name_pmid"])
        counts["strict_numeric_pmid"] += bool(r["strict_numeric_pmid"])
        counts["strict_deposit_pmid"] += any(o["strict_pmid"] for o in r["deposit_citation_owners"])
        counts["contested"] += bool(r["contested_claim"])
        multiplicity[len(r["owners"])] += 1
    keys["record_typed_union"] = keys["reference_doi"] | keys["bibliography_doi"]
    return dict(
        originals=len(rows),
        record_count=len(raw),
        claimants=dict(multiplicity),
        original_counts=dict(counts),
        native_status_by_original=dict(target_status),
        rank_fallback_originals=len(ranks),
        released_taxids=len(taxa),
        taxids_with_citations=sum(bool(t["citations"]) for t in taxa.values()),
        distinct_citations=len(citations),
        native_taxid_citation_memberships=memberships,
        source_record_doi_occurrences_by_role=dict(mention_counts),
        distinct_keys={
            role: dict(total=len(v), in_roster=len(v & roster), outside=len(v - roster))
            for role, v in keys.items()
        },
        scientific_assessments_added=0,
    )


def run(root, kg, guards, full):
    path = "full.json.gz" if full else "pilot-enrolled.json.gz"
    direct, direct_taxids = direct_identities(root, full)
    source = packed(root / "bacdive-deposit-taxonomy-sources-20261210" / path, TAXONOMY[full])
    rows, excluded = cohort(source["rows"], direct, full)
    selected = {r["target"].removeprefix("NCBITaxon:") for r in rows}
    direct_comparison = dict(
        direct_originals=len(direct["ordinal"]),
        primary_collection_originals=len(rows),
        excluded_other_producer_originals=len(excluded),
        shared_identities={k: 0 for k in ID_FIELDS},
        direct_taxids=len(direct_taxids),
        collection_taxids_shared_with_direct=len(selected & direct_taxids),
        collection_taxids_outside_direct=len(selected - direct_taxids),
    )
    raw = source["candidate_taxonomy_records"]
    deposits = packed(root / "bacdive-deposit-field-citations-20261210" / path, DEPOSITS[full])[
        "raw_records"
    ]
    if full:
        encoded = packed(
            root / "bacdive-deposit-field-citations-20261210/encoding-full.json.gz", ENCODING
        )
        add_encoding_witnesses(deposits, encoded["rows"])
    owners = attach(rows, raw, deposits)
    del deposits, direct
    if set(raw) != {str(i) for i in owners}:
        raise ValueError("Taxonomy candidate records differ from enrolled owners")
    add_record_mentions(root / "doi-full.sqlite", raw, owners)
    taxa, citations, members = native(checked_dump(kg, guards), selected)
    rank_rows = (
        packed(
            root / "bacdive-deposit-taxonomy-sources-20261210/rank-full-historical.json.gz",
            FALLBACK,
        )["rows"]
        if full
        else []
    )
    identities = {r["ordinal"]: r for r in rows}
    ranks = {}
    for extra in rank_rows:
        row = identities[extra["ordinal"]]
        if any(row[k] != extra[k] for k in (*ID_FIELDS, "target")) or str(row["ordinal"]) in ranks:
            raise ValueError("Rank fallback physical identity differs")
        ranks[str(row["ordinal"])] = extra
    roster = set(
        gzip.decompress(
            checked(root / "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz", ROSTER)
        )
        .decode()
        .splitlines()
    )
    summary = summarize(rows, raw, taxa, citations, ranks, roster)
    summary["physical_comparison"] = direct_comparison
    return dict(
        originals=rows,
        raw_records=raw,
        taxa=taxa,
        citations=citations,
        rank_fallback=ranks,
        excluded_other_source=excluded,
        summary=summary,
        inputs=dict(
            collection=TAXONOMY[full],
            deposits=DEPOSITS[full],
            direct=DIRECT[full],
            catalog=CATALOG,
            taxdump=TAXDUMP,
            raw_guards=GUARDS,
            taxdump_members=members,
            historical_rank_fallback=FALLBACK if full else None,
            deposit_encoding=ENCODING if full else None,
            roster=ROSTER,
            previous_source=source["sources"],
        ),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "guards", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    phase = p.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    a = p.parse_args()
    prior = verified_pilot(a.verified_pilot, PILOT_DIGEST) if a.verified_pilot else None
    result = run(a.root, a.kg, a.guards, prior is not None)
    reference = prior if prior else result
    (pilot_row,) = reference["originals"]
    sample = [r for r in result["originals"] if r["ordinal"] == pilot_row["ordinal"]]
    if len(sample) != 1:
        raise ValueError("Missing or duplicate physical pilot")
    if prior and (
        one(prior, prior["originals"][0]) != one(result, sample[0])
        or result["inputs"]["taxdump_members"] != prior["inputs"]["taxdump_members"]
    ):
        raise ValueError("Full lookup differs on the original pilot or the archived source")
    publish(a.out, encode(result))
    print(json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
