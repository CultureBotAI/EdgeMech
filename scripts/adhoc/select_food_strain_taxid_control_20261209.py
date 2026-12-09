"""Select one taxonomic identity for the #489 food-strain control, 2026-12-09.

Use the admitted GTDB producer nodes and retained BacDive taxonomy projection.
Only names, source IDs, ranks, and bibliographic metadata enter selection.
No incident claim or strain ownership is assigned by this planning step.
"""

import argparse
import csv
import gzip
import io
import json
import re
from pathlib import Path

from check_metatraits_embedded_atcc_20261209 import checked
from screen_metatraits_direct_strain_taxids_20261209 import (
    BUILD,
    RAW_TAXONOMY,
    direct_id,
    owners,
    qualifies,
)

FOOD_NAMES = (
    "Lactiplantibacillus plantarum",
    "Lactococcus lactis",
    "Lactococcus cremoris",
    "Streptococcus thermophilus",
    "Lactobacillus delbrueckii",
    "Lactobacillus helveticus",
    "Lactobacillus kefiranofaciens",
    "Limosilactobacillus fermentum",
    "Oenococcus oeni",
    "Leuconostoc mesenteroides",
    "Pediococcus acidilactici",
    "Pediococcus pentosaceus",
    "Tetragenococcus halophilus",
    "Propionibacterium freudenreichii",
    "Fructilactobacillus sanfranciscensis",
    "Levilactobacillus brevis",
    "Acetobacter aceti",
    "Acetobacter pasteurianus",
    "Gluconobacter oxydans",
    "Komagataeibacter xylinus",
    "Komagataeibacter nataicola",
    "Lactiplantibacillus pentosus",
    "Weissella cibaria",
    "Leuconostoc citreum",
    "Bradyrhizobium diazoefficiens",
    "Bradyrhizobium japonicum",
    "Bradyrhizobium elkanii",
    "Bradyrhizobium canariense",
    "Mesorhizobium loti",
    "Mesorhizobium japonicum",
    "Mesorhizobium ciceri",
    "Rhizobium leguminosarum",
    "Rhizobium etli",
    "Rhizobium tropici",
    "Ensifer meliloti",
    "Azospirillum brasilense",
    "Azospirillum lipoferum",
    "Frankia alni",
    "Frankia casuarinae",
    "Frankia inefficax",
    "Frankia elaeagni",
)
LEGUME_GENERA = ("Bradyrhizobium", "Mesorhizobium")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("nodes", "taxonomy", "build"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    build = json.loads(checked(args.build.read_bytes(), BUILD))
    node_sha = build["producers"]["metatraits_gtdb"]["members"]["nodes.tsv"]["sha256"]
    nodes = checked(args.nodes.read_bytes(), node_sha).decode()
    selected = {}
    for row in csv.DictReader(io.StringIO(nodes), delimiter="\t"):
        number = direct_id(row["id"].encode())
        name = re.sub(r"_[A-Z]+$", "", row["name"])
        if number is not None and name in FOOD_NAMES:
            selected[number] = (FOOD_NAMES.index(name), row["name"])
        elif number is not None and name.partition(" ")[0] in LEGUME_GENERA and " sp" not in name:
            selected[number] = (len(FOOD_NAMES), row["name"])
    with gzip.GzipFile(
        fileobj=io.BytesIO(checked(args.taxonomy.read_bytes(), RAW_TAXONOMY))
    ) as rows:
        _, matches = owners(rows, set(selected))
    ordered = sorted(
        (i for i in selected if qualifies(matches[i])), key=lambda i: (*selected[i], i)
    )
    result = {
        "candidate_count": len(ordered),
        "screened_food_label_ids": len(selected),
        "first": None,
    }
    if ordered:
        number = ordered[0]
        result["first"] = {
            "taxid": number,
            "label": selected[number][1],
            "record": matches[number][0],
        }
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
