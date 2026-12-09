"""Compare field-owned and same-record bibliography DOIs for matching titles, 2026-12-09.

Inputs are the frozen #359 pairs, retained raw BacDive array and verified DOI catalog.
Write one private receipt with aggregate path counts and source pointers for discrepancies.
The #366 case is the one-occurrence pilot. Title matches alone do not resolve a paper.
"""

import argparse
import json
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from count_bacdive_shape_paper_reuse_20261209 import RELEASE_SHA256
from link_bacdive_cell_shape_citations_20261209 import CATALOG
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from summarize_bacdive_shape_reference_metadata_20261209 import at, checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

from edgemech.storage.parquet import file_hash

PAIRS = "8487325980a7ef76357b3b8e246d492b9b1eb80d3015a0021278b22c67a87da7"


def title_key(text):
    if isinstance(text, str):
        return " ".join(unicodedata.normalize("NFC", text).casefold().split())
    return ""


def bibliography(raw, index, db):
    """Index titles only within the selected strain's External links/literature entries."""
    tokens = defaultdict(list)
    for ptr, start, end, literal, doi in db.execute(
        """SELECT pointer, start_char, end_char, raw_token, normalized_doi FROM doi_occurrences
           WHERE record_index=? AND role='bibliography_doi' ORDER BY pointer,start_char""", (index,)
    ):
        if at(raw, index, ptr)[start:end] != literal:
            raise ValueError("Bibliographic DOI span differs from the retained record")
        tokens[ptr].append({"pointer": ptr, "start": start, "end": end, "literal": literal, "doi": doi})
    titles = defaultdict(list)
    for base, ext in nested_entries(raw, "External links", f"/{index}"):
        for ptr, item in nested_entries(ext, "literature", base):
            key = title_key(item.get("title"))
            if key:
                titles[key].append({"title_pointer": ptr + "/title", "doi_tokens": tokens[ptr + "/DOI"]})
    return titles


def classify(title, matches, literal_doi):
    if not title:
        return "field_reference_without_title"
    if not matches:
        return "no_same_record_title_match"
    values = {token["doi"] for match in matches for token in match["doi_tokens"]}
    if not values:
        return "matched_title_without_bibliographic_doi"
    if values == {literal_doi}:
        return "matched_title_same_doi"
    if len(values) > 1:
        return "matched_title_multiple_dois"
    return "matched_title_different_doi"


def compare(raw_path, pairs_path, catalog, ordinal):
    selected = defaultdict(list)
    for line in checked(pairs_path, PAIRS).splitlines():
        pair = json.loads(line)
        if ordinal is None or pair["row_number"] == ordinal:
            index, = pair["raw_record_indices"]
            selected[index].append(pair)
    if not selected or file_hash(catalog) != CATALOG:
        raise ValueError("Unknown ordinal or incorrect DOI catalog")
    counts = Counter()
    discrepancies = []
    seen_records = set()
    with closing(sqlite3.connect(catalog.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        for index, raw in iter_records(raw_path):
            if index not in selected:
                continue
            seen_records.add(index)
            titles = bibliography(raw, index, db)
            for pair in selected[index]:
                if pair["bacdive_id"] != raw["General"]["BacDive-ID"]:
                    raise ValueError("BacDive record differs from occurrence")
                for path in pair["source_paths"]:
                    owner = at(raw, index, path["reference_pointer"])
                    source = at(raw, index, path["pointer"])
                    if (source[path["start_char"]:path["end_char"]] != path["raw_token"]
                            or owner["@id"] != path["entry_raw_reference_id"]
                            or at(raw, index, path["ref_pointer"]) != path["field_raw_reference_id"]):
                        raise ValueError("Field, reference or DOI differs from the pinned path")
                    title = title_key(owner.get("title"))
                    matches = titles.get(title, [])
                    outcome = classify(title, matches, pair["normalized_doi"])
                    counts[outcome] += 1
                    if outcome in {"matched_title_different_doi", "matched_title_multiple_dois"}:
                        discrepancies.append({
                            "ordinal": pair["row_number"], "occurrence_id": pair["occurrence_id"],
                            "row_sha256": pair["row_sha256"], "bacdive_id": pair["bacdive_id"],
                            "field_source": path, "reference_title_pointer": path["reference_pointer"] + "/title",
                            "normalized_title_sha256": digest(title.encode()), "matched_bibliography": matches,
                            "status": outcome,
                        })
    if seen_records != selected.keys() or file_hash(catalog) != CATALOG:
        raise ValueError("Missing raw records or changed DOI catalog")
    return {
        "release_manifest_sha256": RELEASE_SHA256, "retained_raw_sha256": RAW_SHA,
        "catalog_sha256": CATALOG, "pairs_sha256": PAIRS, "requested_ordinal": ordinal,
        "eligible_occurrences_with_field_doi": len({p["occurrence_id"] for rows in selected.values() for p in rows}),
        "selected_pairs": sum(map(len, selected.values())), "source_paths": counts.total(),
        "source_paths_by_outcome": dict(sorted(counts.items())),
        "occurrences_with_discrepancies": len({d["occurrence_id"] for d in discrepancies}),
        "discrepancies": discrepancies, "generating_raw_version_certified": False,
        "identifier_replacements": 0, "scientific_review_credit": 0, "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "pairs", "catalog", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    data = encoded(compare(args.raw, args.pairs, args.catalog, args.ordinal))
    save_once(args.output, data)
    checked(args.output, digest(data))
    print(digest(data))
