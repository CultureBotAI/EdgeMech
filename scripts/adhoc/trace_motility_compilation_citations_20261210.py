"""Trace #763 compilation-cited motility originals through Figshare v3 and frozen BacDive, 2026-12-10.

Write private, occurrence-level citation and identity witnesses. No article contents are read.
The #621/#499 matcher supplies conservative identity, deposit and collision checks.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from match_ijsem_shape_source_rows_20261209 import COMPILATION, DATASET_SHA, exact, original_doi
from trace_compilation_gram_dois_20261210 import (
    CompactCompilation,
    compilation_signs,
    dereference,
    encoded,
    identity,
    private_bytes,
    raw_identities,
    save_once,
)
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

MOTILITY = "cb3c46aec7d4968d69aec83297ea3b530ea2dde5f22527f406680d7901c06a34"
COLUMNS = ("Genus name", "species name", "strain name", "culture collection codes", "motility", "article doi")
PILOT = 3068024
SIGNS = {"motile": "yes", "motile, but unspecified structure": "yes", "non-motile": "no"}
BIBLIOGRAPHY = re.compile(r"/[0-9]+/External links(?:/[0-9]+)?/literature(?:/[0-9]+)?/(?:doi|DOI)")
REFERENCE = re.compile(r"/[0-9]+/Reference(?:/[0-9]+)?")


def selected(roster, pilot):
    rows = []
    records = {}
    for entry in roster["rows"]:
        if COMPILATION not in entry["direct_doi_keys"] or (pilot and entry["ordinal"] != PILOT):
            continue
        strain = entry["bacdive_id"]
        record, = roster["records"][str(strain)]
        index = record["raw_index"]
        pair = dict(record, observations=record["fields"], bacdive_id=strain)
        links = dict(compilation_signs(pair)).get(entry["sign"], [])
        if not links or not all(link["field"] in entry["matching_fields"] for link in links):
            raise ValueError("Compilation must belong to the enrolled same-sign field")
        records[index] = pair
        rows.append((entry, index, links))
    if (len(rows) != (1 if pilot else 3601) or len({r[0]["ordinal"] for r in rows}) != len(rows)
            or len({r[0]["occurrence_id"] for r in rows}) != len(rows)):
        raise ValueError("Enrolled compilation population differs")
    return rows, records


def joined_row(entry, index, links, source, resolved, table, mentions):
    status, candidates, witness = resolved
    number = witness["dataset_row"] if witness else None
    fields = table.rows[number] if number is not None else {}
    value = fields.get("motility")
    sign = SIGNS.get(exact(value))
    key = original_doi(fields.get("article doi", ""))
    if key == COMPILATION:
        key = None
    if witness is None:
        comparison = "unresolved_identity"
    elif exact(value) == "gliding":
        comparison = "named_movement_mode" if entry["sign"] == "yes" else "opposite_movement_mode"
    elif exact(value) in {"flagella", "axial filament"}:
        comparison = "structure_only"
    elif sign is None:
        comparison = "missing_or_other_motility"
    elif entry["sign"] == sign:
        comparison = "same_sign"
    else:
        comparison = "opposite_sign"
    cited = key if comparison == "same_sign" else None
    # Expose only the six selected compilation columns via the qualified identity witness.
    return {"ordinal": entry["ordinal"], "occurrence_id": entry["occurrence_id"],
            "row_sha256": entry["row_sha256"], "raw_index": index, "raw_sign": entry["sign"],
            "compilation_links": links, "identity_status": status,
            "candidate_dataset_rows": [c["data_row"] for c in candidates],
            "qualified_dataset_row": number, "identity_witness": witness, "raw_identity": source,
            "dataset_motility": value, "comparison": comparison, "literal_dataset_doi_cell": fields.get("article doi"),
            "identity_linked_doi": key, "same_sign_article_lead": cited,
            "raw_mentions_for_identity_linked_article": [m for m in mentions if m["normalized_doi"] == key]}


def verify_mentions(raw_path, rows):
    """Check each reported same-record token against the actual source bytes and its role."""
    by_index = defaultdict(list)
    for row in rows:
        for mention in row["raw_mentions_for_identity_linked_article"]:
            by_index[row["raw_index"]].append(mention)
    for index, record in iter_records(raw_path):
        for mention in by_index.pop(index, []):
            pointer = mention["pointer"]
            text = dereference(record, index, pointer)
            start, end = mention["start_char"], mention["end_char"]
            if not (0 <= start < end <= len(text) and text[start:end] == mention["raw_token"]
                    and mention["raw_token"].lower() == mention["normalized_doi"]):
                raise ValueError("Raw DOI occurrence differs")
            role = mention["role"]
            if role == "bibliography_doi":
                if not BIBLIOGRAPHY.fullmatch(pointer) or mention["reference_pointer"] is not None:
                    raise ValueError("DOI lacks a same-record bibliography witness")
            elif role == "reference_doi":
                owner = mention["reference_pointer"]
                if not owner or not REFERENCE.fullmatch(owner) or pointer != owner + "/doi~1url":
                    raise ValueError("Reference DOI owner differs")
    if by_index:
        raise ValueError("Unverified raw record")


def summarize(rows):
    leads = [r for r in rows if r["same_sign_article_lead"]]
    roles = Counter()
    for r in leads:
        evidence = {m["role"] for m in r["raw_mentions_for_identity_linked_article"]}
        roles["+".join(sorted(evidence)) if evidence else "absent_from_this_raw_record"] += 1
    by_label = defaultdict(list)
    for row in rows:
        if row["qualified_dataset_row"] is not None:
            by_label[row["dataset_motility"]].append(row)
    return {"originals": len(rows), "distinct_source_records": len({r["raw_index"] for r in rows}),
            "by_resolved_literal_motility": {
                label: {"originals": len(group),
                        "with_article_doi": sum(bool(r["identity_linked_doi"]) for r in group),
                        "in_raw_bibliography": sum(any(m["role"] == "bibliography_doi"
                                                       for m in r["raw_mentions_for_identity_linked_article"])
                                                   for r in group)}
                for label, group in by_label.items()},
            "identity_status": dict(Counter(r["identity_status"] for r in rows)),
            "comparison": dict(Counter(r["comparison"] for r in rows)),
            "comparison_by_raw_sign": {s: dict(Counter(r["comparison"] for r in rows if r["raw_sign"] == s))
                                       for s in ("yes", "no")},
            "same_sign_article_leads": len(leads),
            "same_sign_article_keys": len({r["same_sign_article_lead"] for r in leads}),
            "same_sign_without_usable_article_doi": sum(r["comparison"] == "same_sign"
                                                       and r["same_sign_article_lead"] is None for r in rows),
            "raw_roles_for_same_sign_leads": dict(roles)}


def product(rows):
    return {"inputs": {"motility": MOTILITY, "bacdive_raw": RAW_SHA, "figshare_v3": DATASET_SHA},
            "occurrences": rows, "summary": summarize(rows),
            "individual_scientific_reviews_added": 0, "calibration_credit_added": 0, "production_credit_added": 0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("motility", "dataset", "raw", "out"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--verified-pilot", type=Path)
    args = p.parse_args()
    blob = private_bytes(args.motility)
    if hashlib.sha256(blob).hexdigest() != MOTILITY:
        raise ValueError("Wrong motility inventory")
    selected_rows, records = selected(json.loads(gzip.decompress(blob)), args.verified_pilot is None)
    with args.dataset.open("rb") as stream:
        table = CompactCompilation.read(stream, fields=COLUMNS)
    sources, owners, aliases = raw_identities(args.raw, records)
    resolutions = {k: identity(table, v, owners, aliases) for k, v in sources.items()}
    rows = sorted((joined_row(r, k, links, sources[k], resolutions[k], table, records[k]["record_doi_mentions"])
                   for r, k, links in selected_rows), key=lambda r: r["ordinal"])
    verify_mentions(args.raw, rows)
    pilot, = [r for r in rows if r["ordinal"] == PILOT]
    if not pilot["same_sign_article_lead"] or not any(m["role"] == "bibliography_doi"
                                                       for m in pilot["raw_mentions_for_identity_linked_article"]):
        raise ValueError("Pilot must exercise a strain-matched, same-sign article and its raw bibliography")
    result = product(rows)
    if args.verified_pilot is not None:
        prior = private_bytes(args.verified_pilot)
        if gzip.decompress(prior) != encoded(product([pilot])):
            raise ValueError("Prior one-original pilot differs")
        result["pilot_sha256"] = hashlib.sha256(prior).hexdigest()
    content = gzip.compress(encoded(result), compresslevel=6, mtime=0)
    save_once(args.out, content, allow_existing_identical=False)
    if private_bytes(args.out) != content:
        raise ValueError("Persisted trace differs")
    print(hashlib.sha256(content).hexdigest(), json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
