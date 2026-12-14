"""Count bibliographic sources of the seven mapped September halophily classes.

Inputs are the fixed release, eligible scope, supplier, raw archive and DOI
index. Output is a private source-pointer report. EdgeMech, 2026-12-14.
"""

import argparse
import json
from pathlib import Path

from bacdive_oxygen_citation_paths import values_at
from bacdive_temperature_keyword_citations import audit, tag_positions
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output
from verify_bacdive_citation_sidecars_20261208 import nested_entries

TERMS = {"METPO:1000620": "halophilic", "METPO:1000621": "haloalkaliphilic",
         "METPO:1000622": "halotolerant", "METPO:1000623": "moderately halophilic",
         "METPO:1000624": "non-halophilic", "METPO:1000625": "slightly halophilic",
         "METPO:1000628": "extremely halophilic"}


def positions(record, index, label):
    # The shared General path matches the exact stripped synonym. A standalone
    # normalized keyword lookup also accepts case variants of single words.
    if label.isalpha():
        yield from tag_positions(record, index, label)
    else:
        for parent, general in nested_entries(record, "General", f"/{index}"):
            for pointer in values_at(general, "keywords", parent, label):
                yield "keyword", pointer, general.get("@ref")
    for parent, section in nested_entries(record, "Physiology and metabolism", f"/{index}"):
        for owner, item in nested_entries(section, "halophily", parent):
            for pointer in values_at(item, "halophily level", owner, label):
                yield "structured", pointer, item.get("@ref", section.get("@ref"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with staged_output(args.out) as staged:
        result = audit(args.kg, args.evidence, args.pilot, terms=TERMS, positions_for=positions,
                       pilot_ordinal=3385123, pilot_subject="kgmicrobe.strain:bacdive_132090",
                       pilot_endpoint="METPO:1000625")
        with staged.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
