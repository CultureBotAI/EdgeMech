"""Trace the WSM2073 shape field through its cited IJSEM compilation for #491, 2026-12-09.

Read the published Figshare v3 TSV on stdin, the mSphere JATS and the verified
strain-source projection. Emit only identifiers, shape and source locations.
"""

import argparse
import csv
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from check_metatraits_embedded_atcc_20261209 import checked, sha
from verify_bacdive_citation_sidecars_20261208 import require
from verify_gtdb_metatraits_2549277_context_20261209 import SOURCE_EVIDENCE

TABLE_SHA = "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26"
JATS_SHA = "4c1b88c218fe1ea3853ea9eb66cac2f8593b26fa65c78a649ce0b54112dd1489"
PAPER = "10.1128/msphere.00237-17"
PRIMARY = "10.1099/ijs.0.005728-0"
PDF_SHA = "6414c60a02a940f0518a257e82491d99ad8c0a0945b7df02c3940d7d78f53100"
FIELD_SHA = "3b33ce0591433e980f86f987b9c12909c1c7fb22afc5c263fc4fcbfbd019b8cb"
MODEL_SHA = "67dc410eb11f4d1d3455230e2573cc211195930681b7a1f40c51f3bcd352f74c"
NODE_HEADER_SHA = "e7bb637583fa4a3b67a9ab19e231cfe45e03419de6d6e645c504c3a06c96f1dc"
OCCURRENCE = (
    "urn:kg-microbe:occurrence:v1:dc3aea4ef35f48aa15b7a0e60e2f79bf6e5d758578311811bd69bc184b949f32"
)
DATASET = "10.6084/m9.figshare.4272392"
COLUMNS = (
    "Genus name",
    "species name",
    "strain name",
    "culture collection codes",
    "cell shape",
    "article doi",
)
ALIAS = re.compile(
    r"(?<![A-Z0-9])(?:WSM[ =-]*2073|LMG[ =-]*24608|HAMBI[ =-]*3006)(?:T)?(?![A-Z0-9])", re.I
)


def source_rows(raw):
    stream = io.TextIOWrapper(io.BytesIO(checked(raw, TABLE_SHA)), encoding="latin-1", newline="")
    reader = csv.DictReader(stream, delimiter="\t")
    require(all(reader.fieldnames.count(col) == 1 for col in COLUMNS), "Different dataset columns")
    selected = []
    for n, row in enumerate(reader, 1):
        species = " ".join((row["Genus name"].strip(), row["species name"].strip())).casefold()
        names = row["strain name"] + "|" + row["culture collection codes"]
        if species == "mesorhizobium australicum" or ALIAS.search(names):
            selected.append({"data_row": n, "fields": {col: row[col] for col in COLUMNS}})
    return selected


def primary_locations(pdf):
    """Bind morphology and deposits to the same named species section in the author's PDF."""
    pages = (
        subprocess.run(
            ["pdftotext", "-f", "11", "-l", "12", "-layout", "-", "-"],
            input=checked(pdf, PDF_SHA),
            stdout=subprocess.PIPE,
            check=True,
        )
        .stdout.decode()
        .split("\f")
    )
    require(len(pages) == 3 and not pages[2].strip(), "Different PDF page extraction")
    start = pages[0].index("Description of Mesorhizobium australicum sp. nov.")
    end = pages[1].index("Description of Mesorhizobium opportunistum sp. nov.")
    start_shape = pages[0].index("Cells are Gram-negative rods.", start)
    marker = "The type strain, WSM2073T (=LMG 24608T=HAMBI 3006T)"
    start_type = pages[1].index(marker, 0, end)
    return {
        "doi": PRIMARY,
        "pdf_sha256": PDF_SHA,
        "version": "Murdoch repository, Author's Version",
        "section": "Description of Mesorhizobium australicum sp. nov.",
        "pdf_page_morphology": 11,
        "pdf_page_deposit_equivalence": 12,
        "morphology_span_in_page": [
            start_shape,
            start_shape + len("Cells are Gram-negative rods."),
        ],
        "type_span_in_page": [start_type, start_type + len(marker)],
        "page_text_sha256": [sha(p.encode()) for p in pages[:2]],
        "offset_basis": "zero-based half-open Unicode character offsets in pdftotext -layout page text",
    }


def node_header(raw):
    return checked(raw, NODE_HEADER_SHA).decode().rstrip("\r\n").split("\t")


def release_assessment(field, model, nodes):
    inventory = json.loads(checked(field, FIELD_SHA))["inventory_row"]
    require(
        (
            inventory["row_number"],
            inventory["occurrence_id"],
            inventory["bacdive_id"],
            inventory["object"],
        )
        == (3470816, OCCURRENCE, 133469, "METPO:1000681"),
        "Different release occurrence",
    )
    [row] = [r for r in json.loads(checked(model, MODEL_SHA))["rows"] if r["ordinal"] == 3470816]
    require(
        row["occurrence_id"] == OCCURRENCE
        and row["row_sha256"] == inventory["row_sha256"]
        and row["strict_domain"] == row["strict_range"] == "fails"
        and row["project_outcome"] == "accepted_under_house_rule"
        and row["object"]["ontology_definition_matches_node"],
        "Different model result",
    )
    members = {}
    for side in ("subject", "object"):
        [(n, digest)] = row[side]["members"]
        members[n] = side, digest
    originals = {}
    with nodes.open("rb") as handle:
        header = node_header(next(handle))
        for n, line in enumerate(handle, 1):
            if n in members:
                side, digest = members[n]
                node = dict(
                    zip(
                        header,
                        checked(line, digest).decode().rstrip("\r\n").split("\t"),
                        strict=True,
                    )
                )
                originals[side] = {k: node[k] for k in ("id", "name", "category")}
                require(
                    node["category"].split("|") == row[side]["categories"],
                    "Node categories differ from the frozen model result",
                )
            if n == max(members):
                break
    require(
        originals["subject"]["id"] == "kgmicrobe.strain:bacdive_133469"
        and originals["object"]["id"] == "METPO:1000681",
        "Different endpoint membership",
    )
    return {
        "ordinal": 3470816,
        "occurrence_id": OCCURRENCE,
        "row_sha256": row["row_sha256"],
        "producer_rows": inventory["producer_rows"],
        "nodes": originals,
        "node_member_header_sha256": NODE_HEADER_SHA,
        "node_members": {side: row[side]["members"] for side in ("subject", "object")},
        "model_result_sha256": MODEL_SHA,
        "field_evidence_sha256": FIELD_SHA,
        "axes": {
            "claim": {
                "category": "SUPPORTED_AS_STATED",
                "finding": "Rod morphology is reported for the named type strain.",
            },
            "literature": {
                "category": "SUPPORTS",
                "finding": "The original species description and the strain-specific compilation row agree.",
            },
            "relation": {
                "category": "INCORRECT",
                "finding": "Both endpoint categories fail strict Biolink 4.4.2 for has_phenotype. The project accepts the relation under its documented convention.",
            },
            "subject_node": {
                "category": "CORRECT",
                "finding": "The BacDive strain and OrganismTaxon category match WSM2073. Its display label points to a strain-level NCBI ID.",
            },
            "object_node": {
                "category": "CORRECT",
                "finding": "The rod-shaped quality matches the released METPO class definition and categories.",
            },
            "source_fidelity": {
                "category": "SUPPORTED",
                "finding": "The producing BacDive field, observation owner, retained raw input and released shape match.",
            },
        },
        "review_mode": "individual nonblind assessment",
        "formal_scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


def inspect(article, evidence, table):
    tree = ET.fromstring(checked(article, JATS_SHA))
    doi = tree.findtext("./front/article-meta/article-id[@pub-id-type='doi']")
    require(doi.casefold() == PAPER, "Different compilation DOI")
    [methods] = [
        s
        for s in tree.findall("./body//sec")
        if s.findtext("title") == "Database compilation and curation."
    ]
    links = {x.get("{http://www.w3.org/1999/xlink}href") for x in methods.iter("ext-link")}
    require("https://doi.org/" + DATASET in links, "Missing dataset attribution")
    fields = json.loads(checked(evidence, SOURCE_EVIDENCE))["bacdive"]
    [owner] = fields["shape_owners"]
    require(
        fields["bacdive_id"] == 133469
        and owner["source_ref"] == 29081
        and owner["literal"] == "rod-shaped",
        "Different BacDive field owner",
    )
    [ref] = owner["reference_entries"]
    require([m["doi"] for m in ref["doi_mentions"]] == [PAPER], "Different field-cited paper")
    candidates = source_rows(table)
    [matched] = candidates
    require(
        matched
        == {
            "data_row": 1877,
            "fields": dict(
                zip(
                    COLUMNS,
                    (
                        "Mesorhizobium",
                        "australicum",
                        "WSM2073T",
                        "LMG24608T|HAMBI3006T",
                        "rod",
                        PRIMARY,
                    ),
                    strict=True,
                )
            ),
        },
        "Different strain, deposits, shape or original paper in the compilation",
    )
    require(
        fields["deposits"][0]["literal"] == "LMG 24608, HAMBI 3006, WSM 2073",
        "Different raw strain identity",
    )
    return {
        "bacdive_id": fields["bacdive_id"],
        "field_source": owner,
        "compilation_article_doi": PAPER,
        "article_sha256": JATS_SHA,
        "article_dataset_section": methods.findtext("title"),
        "body_mentions_named_deposits": bool(ALIAS.search(" ".join(tree.find("body").itertext()))),
        "dataset_doi": DATASET + ".v3",
        "file_id": 6994457,
        "table_sha256": TABLE_SHA,
        "rows_matching_species_or_deposit_in_selected_columns": candidates,
        "raw_bacdive_doi_mentions": fields["record_doi_mentions"],
        "metatraits_original_observation_donor": "unresolved",
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--article", required=True, type=Path)
    parser.add_argument("--source-evidence", required=True, type=Path)
    parser.add_argument("--primary-pdf", required=True, type=Path)
    parser.add_argument("--field", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--nodes", required=True, type=Path)
    args = parser.parse_args()
    result = inspect(
        args.article.read_bytes(),
        args.source_evidence.read_bytes(),
        sys.stdin.buffer.read(1_955_557),
    )
    result["original_article"] = primary_locations(args.primary_pdf.read_bytes())
    result["bacdive_assessment"] = release_assessment(
        args.field.read_bytes(), args.model.read_bytes(), args.nodes
    )
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
