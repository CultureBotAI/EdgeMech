"""Replay the six food-isolate morphology source selections from #345/#359/#390 (2026-12-09).

Inputs are three frozen projections and the #383 collection index. Outputs are
private field/DOI bindings and collection identifiers. Publication passages and
review judgments are outside this metadata lookup.
"""

import argparse
import csv
import gzip
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from lookup_bacdive_shape_field_evidence_20261209 import checked, digest, require, save_once

TAXONOMY = "48fcdbbd3b60aeec1a63a6589772ccaddbbd709c79c72d8426b9db695a461a56"
PAIRS = "8487325980a7ef76357b3b8e246d492b9b1eb80d3015a0021278b22c67a87da7"
FIELDS = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
ACCESSIONS = "eed7c10103e5c81929520d6d0e06d75294d6505e32376bc94eca7f8fd1c8c4bc"
PILOT = 5991599
CASES = {
    4381744: (140403, 63501, "Levilactobacillus cerevisiae"),
    4442647: (141152, 64148, "Lactobacillus musae"),
    5826708: (159749, 82752, "Komagataeibacter cocois"),
    5991599: (167746, 90770, "Lactococcus kimchii"),
    6611515: (23, 75, "Acetobacter fabarum"),
    6746600: (3207, 3217, "Corynebacterium casei"),
}
BINDINGS = {
    "canary": "76c1503f2c98bb44efafbcbdf053a5627e833c57d7017f9e27ac85befa20e8c9",
    "full": "e8763f3e20fea4cfadf4849094b851594cc55f2cc8507a67a8d1c5850dd58a07",
}


def field_paths(observations):
    paths = []
    for observation in observations:
        for link in observation["reference_links"]:
            if link["resolution"] != "unique":
                continue
            (entry,) = link["entries"]
            for item in entry["doi_occurrences"]:
                if item["role"] in {"reference_doi", "bibliography_doi"}:
                    paths.append(
                        dict(
                            item,
                            field_pointer=observation["field_pointer"],
                            owner_pointer=observation["owner_pointer"],
                            field_raw_reference_id=link["raw_reference_id"],
                            ref_pointer=link["ref_pointer"],
                            reference_id=link["reference_id"],
                            reference_pointer=entry["reference_pointer"],
                            entry_raw_reference_id=entry["raw_reference_id"],
                        )
                    )
    return paths


def bindings(args, selected):
    expected_taxa = {(CASES[n][0], CASES[n][1]): CASES[n][2] for n in selected}
    seen = set()
    with gzip.GzipFile(fileobj=io.BytesIO(checked(args.taxonomy, TAXONOMY))) as taxonomy:
        for line in taxonomy:
            row = json.loads(line)
            identity = (row["bacdive_id"], row["record_index"])
            if identity in expected_taxa:
                names = {owner["species"] for owner in row["classification"] if owner["species"]}
                require(
                    names == {expected_taxa[identity]} and identity not in seen,
                    "Taxon identity differs",
                )
                seen.add(identity)
    require(seen == expected_taxa.keys(), "Missing taxon identity")
    found = {}
    for line in io.BytesIO(checked(args.fields, FIELDS)):
        row = json.loads(line)
        ordinal = row["row_number"]
        if ordinal not in selected:
            continue
        bacdive_id, index, name = CASES[ordinal]
        require(
            ordinal not in found
            and row["bacdive_id"] == bacdive_id
            and row["raw_record_indices"] == [index],
            "Original occurrence has an unexpected source",
        )
        found[ordinal] = dict(
            ordinal=ordinal,
            bacdive_id=bacdive_id,
            record_index=index,
            name=name,
            occurrence_id=row["occurrence_id"],
            release_row_sha256=row["row_sha256"],
            shape_object=row["object"],
            field_observations=row["matching_field_observations"],
            producer_rows=row["producer_rows"],
            field_doi_pairs=[],
        )
    require(found.keys() == selected, "Missing original field observation")
    for line in io.BytesIO(checked(args.pairs, PAIRS)):
        row = json.loads(line)
        item = found.get(row["row_number"])
        if item is None:
            continue
        require(
            (row["bacdive_id"], row["raw_record_indices"], row["occurrence_id"], row["row_sha256"])
            == (
                item["bacdive_id"],
                [item["record_index"]],
                item["occurrence_id"],
                item["release_row_sha256"],
            ),
            "Original field-pair identity differs",
        )
        require(
            all(p["normalized_doi"] == row["normalized_doi"] for p in row["source_paths"]),
            "Pair key and field DOI differ",
        )
        item["field_doi_pairs"].append({"doi": row["normalized_doi"], "paths": row["source_paths"]})
    for item in found.values():
        actual = [p for pair in item["field_doi_pairs"] for p in pair["paths"]]
        require(
            actual and actual == field_paths(item["field_observations"]),
            "Field-owner DOI paths differ",
        )
    return b"".join((json.dumps(found[n], sort_keys=True) + "\n").encode() for n in sorted(found))


def deposits(index_bytes, selected):
    """Execute the retained SQL on exactly the authenticated in-memory database."""
    sql = Path(__file__).with_name("food_shape_shortlist_deposit_readback_20261209.sql").read_text()
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    indices = sorted(CASES[n][1] for n in selected)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(index_bytes)
        result = db.execute(sql, (json.dumps(indices),))
        writer.writerow([c[0] for c in result.description])
        records = list(result)
    require(set(indices) == {i for i, _ in records}, "Missing selected collection record")
    writer.writerows(records)
    return output.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("taxonomy", "pairs", "fields", "accessions", "output-directory"):
        parser.add_argument("--" + opt, required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    args = parser.parse_args()
    selected = {PILOT} if args.phase == "canary" else set(CASES)
    data = bindings(args, selected)
    require(digest(data) == BINDINGS[args.phase], "Field-binding receipt differs")
    table = deposits(checked(args.accessions, ACCESSIONS), selected)
    if args.phase == "full":
        require(
            digest(table) == "51bf231a607043d2ae026d7b346795c4d47988154818f0f30c029234e8d38796",
            "Collection-identifier receipt differs",
        )
    save_once(args.output_directory / "field-bindings.jsonl", data)
    save_once(args.output_directory / "deposits.tsv", table)
    print(f"{digest(data)}  field-bindings.jsonl\n{digest(table)}  deposits.tsv")


if __name__ == "__main__":
    main()
