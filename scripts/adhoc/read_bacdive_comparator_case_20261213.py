"""Read one signed BacDive comparator case from retained evidence (2026-12-13).

Inputs: archived field and paper comparison, numbered edge and endpoint excerpts,
their headers, and dated census. Output: one checked JSON evidence record on stdout.
The reader serves the December comparator review and makes no scientific decisions.
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

PRODUCER_COLUMNS = frozenset(
    "subject predicate object relation primary_knowledge_source knowledge_level agent_type "
    "go_reference_context original_object original_subject publications unit value".split()
)


def one(items, description):
    matches = list(items)
    if len(matches) != 1:
        raise ValueError(f"Expected one {description}, found {len(matches)}")
    return matches[0]


def numbered_rows(path, header_path, expected_columns=None):
    header = header_path.read_text().splitlines()
    if len(header) != 1:
        raise ValueError(f"Expected one header in {header_path}")
    header = header[0].split("\t")
    if not all(header) or len(set(header)) != len(header):
        raise ValueError(f"Empty or duplicate column in {header_path}")
    if expected_columns is not None and set(header) != expected_columns:
        raise ValueError(f"Unexpected columns in {header_path}")
    result = {}
    for line in path.read_bytes().splitlines(keepends=True):
        number, row = line.split(b":", 1)
        position = int(number)
        if not number.isdigit() or position < 1 or position in result or not row.endswith(b"\n"):
            raise ValueError(f"Invalid numbered line in {path}")
        fields = row[:-1].decode().split("\t")
        result[position] = (dict(zip(header, fields, strict=True)), hashlib.sha256(row).hexdigest())
    return result


def check_companion(entry, row, release, producers, item, native, references):
    # The excerpts contain every row for this strain, primary predicate and compound.
    keys = ("Chebi-ID", "metabolite", "kind of utilization tested", "utilization activity")
    alternatives = [
        field
        for field in native["fields"]
        if field["i"] != int(entry["native_item"])
        and all(field["item"].get(key) == item[key] for key in keys)
    ]
    companion_ordinal = entry["strain_url_only_companion_ordinal"]
    companion_item = entry["companion_native_item"]
    if companion_ordinal == "." and companion_item == ".":
        if alternatives or len(release) != 1 or len(producers) != 1:
            raise ValueError("Unreported companion in case inputs")
        return
    if not companion_ordinal.isdecimal() or not companion_item.isdecimal():
        raise ValueError("Incomplete companion coordinates")
    other = one(alternatives, "alternative native field")
    if other["i"] != int(companion_item) or other["item"]["@ref"] == item["@ref"]:
        raise ValueError("Companion native identity mismatch")
    ref = one((r for r in references if r["@id"] == other["item"]["@ref"]), "companion reference")
    if ref.get("doi/url") or ref.get("pubmed"):
        raise ValueError("Companion has its own publication identifier")
    expected = {**row, "publications": f"https://bacdive.dsmz.de/strain/{native['record']}"}
    line = int(companion_ordinal) + 1
    if len(release) != 2 or release.get(line, (None,))[0] != expected:
        raise ValueError("Companion release row differs")
    if len(producers) != 2:
        raise ValueError("Incomplete companion producer excerpt")
    one(
        (p for p, _ in producers.values() if all(expected[k] == v for k, v in p.items())),
        "producer row for the companion",
    )


def read_case(evidence, case, ordinal, census):
    with (evidence / "paper-and-field.tsv").open() as stream:
        entry = one(
            (r for r in csv.DictReader(stream, delimiter="\t") if int(r["ordinal"]) == ordinal),
            "paper comparison for the ordinal",
        )
    with (case / "source-comparison.tsv").open() as stream:
        selected = one(csv.reader(stream, delimiter="\t"), "case comparison row")
    if list(entry.values()) != selected:
        raise ValueError("Case comparison differs from the retained table")
    release = numbered_rows(case / "release-numbered.tsv", evidence / "release-header.tsv")
    row, digest = release[ordinal + 1]
    if digest != entry["lf_row_sha256"] or int(entry["physical_release_line"]) != ordinal + 1:
        raise ValueError("Original release identity mismatch")
    snapshot = json.loads((evidence / "edge-member.json").read_text())
    derived_id = occurrence_id(**snapshot, row_number=ordinal, row_sha256=digest)
    if entry["occurrence_id"] != derived_id:
        raise ValueError("Occurrence identifier differs from release identity")
    with census.open() as stream:
        for member in csv.reader(stream, delimiter="\t"):
            if member[0] == str(ordinal) or member[1] == entry["occurrence_id"]:
                raise ValueError("Original already present in supplied census")
    for column in ("predicate", "object", "publications"):
        if row[column] != entry["release_" + column]:
            raise ValueError(f"Release {column} differs from selected comparison")
    if row["primary_knowledge_source"] != "infores:bacdive":
        raise ValueError("Unexpected primary knowledge source")

    producers = numbered_rows(
        case / "producer-numbered.tsv", evidence / "producer-header.tsv", PRODUCER_COLUMNS
    )
    line, (producer, producer_digest) = one(
        (
            (n, value)
            for n, value in producers.items()
            if all(row[k] == v for k, v in value[0].items())
        ),
        "producer row matching all shared fields",
    )
    previous = entry["doi_producer_line_for_paired_case"]
    if previous != "." and int(previous) != line:
        raise ValueError("Producer coordinate differs from archived comparison")

    native = json.loads((evidence / "native.json").read_text())
    item = one(
        (v["item"] for v in native["fields"] if v["i"] == int(entry["native_item"])), "native item"
    )
    expected = (
        entry["native_ref"],
        entry["native_substrate"],
        entry["native_assay"],
        entry["native_activity"],
        row["object"],
    )
    found = (
        str(item["@ref"]),
        item["metabolite"],
        item["kind of utilization tested"],
        item["utilization activity"],
        f"CHEBI:{item['Chebi-ID']}",
    )
    if found != expected or item["@ref"] != native["ref"]["@id"]:
        raise ValueError("Native item or reference mismatch")
    strain = json.loads((evidence / "strain.json").read_text())
    if (
        strain["record"] != native["record"]
        or row["subject"] != f"kgmicrobe.strain:bacdive_{native['record']}"
    ):
        raise ValueError("Subject differs from retained source record")
    citation = native["ref"]["doi/url"]
    if f"doi:{citation}" not in row["publications"].split("|"):
        raise ValueError("Numbered native DOI missing from released publication cell")
    references = json.loads((evidence / "references.json").read_text())
    full_ref = one((r for r in references if r["@id"] == item["@ref"]), "full reference")
    strain_ref = one(
        (r["value"] for r in strain["numbered_reference"] if r["value"]["@id"] == item["@ref"]),
        "numbered reference in the strain projection",
    )
    if full_ref != native["ref"] or strain_ref != full_ref:
        raise ValueError("Numbered citation metadata differs between sources")
    check_companion(entry, row, release, producers, item, native, references)
    nodes = numbered_rows(case / "nodes-numbered.tsv", evidence / "node-header.tsv")
    endpoints = {
        k: one((v[0] for v in nodes.values() if v[0]["id"] == row[k]), k + " endpoint")
        for k in ("subject", "object")
    }
    with (evidence / "metpo.tsv").open() as stream:
        model = one(
            (v for v in csv.DictReader(stream, delimiter="\t") if v["ID"] == row["predicate"]),
            "METPO property",
        )
    return {
        "ordinal": ordinal,
        "occurrence_id": entry["occurrence_id"],
        "row_sha256": digest,
        "release": row,
        "producer_line": line,
        "producer_sha256": producer_digest,
        "producer": producer,
        "nodes": endpoints,
        "property": model,
        "native": item,
        "numbered_reference": native["ref"],
        "comparison": entry,
        "same_activity_symbol": item["utilization activity"] == entry["comparator_result"],
        "same_model_sign": model["assay outcome"] == item["utilization activity"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--case-dir", required=True, type=Path)
    parser.add_argument("--ordinal", required=True, type=int)
    parser.add_argument("--census", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(read_case(args.evidence, args.case_dir, args.ordinal, args.census), indent=2))


if __name__ == "__main__":
    main()
