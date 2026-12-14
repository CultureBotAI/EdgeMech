"""Count current source records for September edge 295154 (KG-Microbe #2174, 2026-12-10).

Inputs are the archived MetaTraits species row and two dated public table
responses. Print aggregate counts to stdout, keeping genome record names private.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

SPECIES_ROW_SHA = "f7c86390b1e47d31ac47f8dd95465766ec0935231b89270cabc0da888e6500c7"
FIRST_SHA = "d235b252fcc78f87c4d1c2d1f0297782c95d1884c7a8e39cb94cce16440cba8e"
TABLE_SHA = "999bf7f5655101c33aa49db87c40820f7e01193e28e7b9dd5f8e1f02325c20b2"


def pinned_json(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected source bytes: {path.name}")
    return json.loads(data)


def summarize(species_path, first_path, table_path):
    archived = pinned_json(species_path, SPECIES_ROW_SHA)
    first = pinned_json(first_path, FIRST_SHA)
    table = pinned_json(table_path, TABLE_SHA)
    summary = archived["summaries"][20]
    rows = table["data"]
    if len(rows) != table["recordsFiltered"] or first["data"] != rows[:1]:
        raise ValueError("Incomplete table or first observation differs")

    sources = Counter()
    signs = Counter()
    models_by_accession = defaultdict(set)
    for row in rows:
        if (row["name"], row["trait"]) != (archived["tax_name"], summary["name"]):
            raise ValueError("Species or trait differs from the September summary")
        source = row["database_record"]
        model, _ = source.split(":", 1)
        accession = row["record_name"]
        if model in models_by_accession[accession]:
            raise ValueError("Repeated record name within one prediction model")
        models_by_accession[accession].add(model)
        sources[source] += 1
        signs[row["value"]] += 1

    return {
        "release_ordinal": 295154,
        "archived_summary": summary,
        "current_rows": len(rows),
        "current_rows_by_source": dict(sorted(sources.items())),
        "current_rows_by_value": dict(sorted(signs.items())),
        "current_distinct_record_names": len(models_by_accession),
        "current_record_names_by_model_count": dict(sorted(
            Counter(map(len, models_by_accession.values())).items()
        )),
        "historical_accession_membership": "not provided in the archived summary",
        "scientific_review_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archived_species_row", type=Path)
    parser.add_argument("first_observation", type=Path)
    parser.add_argument("current_table", type=Path)
    args = parser.parse_args()
    result = summarize(args.archived_species_row, args.first_observation, args.current_table)
    print(json.dumps(result, indent=2))
