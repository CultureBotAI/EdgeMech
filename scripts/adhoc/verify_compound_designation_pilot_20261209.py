"""Independent M1 reopen of #321 compound-designation control, 2026-12-09.

Check one saved occurrence directly against the source graph files and the complete
raw BacDive download. The private receipt contains identifier and file hashes only.
"""

import argparse
from pathlib import Path

from bacdive_citation_json_20261208 import load_artifact_json
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records
from verify_release_accession_coverage_20261209 import require

CURIE = "kgmicrobe.strain:IFO-3283-01"
LITERAL = "IFO 3283-01"
FIELD_DOI = "10.1093/nar/gkp612"


def source_line(path, ordinal):
    with path.open("rb") as stream:
        next(stream)
        for n, line in enumerate(stream, 1):
            if n == ordinal:
                return line
    raise ValueError("Missing original row")


def run(report, kg):
    raw = report.read_bytes()
    value = load_artifact_json(raw)
    (occurrence,) = value["occurrences"]
    require(
        occurrence["ordinal"] == 3001385
        and occurrence["source_linked"] == [CURIE]
        and occurrence["endpoints"] == {"subject": CURIE}
        and not occurrence["explicit_locators"]
        and not occurrence["graph_identifiers"]
        and not occurrence["prior_explicit_bibliography"],
        "Wrong control",
    )
    facts = value["linked_or_held_sources"][CURIE]
    release = kg / "data/merged/20260929"
    producer = kg / "data/transformed/bacdive"
    edge = source_line(release / "merged-kg_edges.tsv", 3001385)
    require(
        digest(edge) == occurrence["row_sha256"] and edge.split(b"\t", 1)[0].decode() == CURIE,
        "Different release row",
    )
    checks = {}
    for name, path in (
        ("producer_nodes", producer / "nodes.tsv"),
        ("release_nodes", release / "merged-kg_nodes.tsv"),
        ("producer_close_matches", producer / "edges.tsv"),
    ):
        (step,) = facts["graph"][name]
        line = source_line(path, step["ordinal"])
        fields = line.decode().rstrip("\n").split("\t")
        expected = (
            [CURIE, "biolink:OrganismTaxon", LITERAL]
            if name.endswith("nodes")
            else [
                "kgmicrobe.strain:bacdive_140649",
                "biolink:close_match",
                CURIE,
                "skos:closeMatch",
                "infores:bacdive",
            ]
        )
        require(
            digest(line) == step["row_sha256"] and fields[: len(expected)] == expected,
            "Changed source chain",
        )
        checks[name] = step["row_sha256"]
    matched = 0
    for index, record in iter_records(kg / "data/raw/bacdive_strains.json"):
        if index != 63650:
            continue
        require(
            record["General"]["BacDive-ID"] == 140649
            and record["External links"]["@ref"] == 43358
            and record["External links"]["culture collection no."] == "NBRC 105184, IFO 3283-01",
            "Wrong raw field",
        )
        entries = [(i, r) for i, r in enumerate(record["Reference"]) if r["@id"] == 43358]
        require(
            len(entries) == 1
            and entries[0][0] == 1
            and str(entries[0][1]["pubmed"]) == "19638423"
            and entries[0][1]["doi/url"].lower().removeprefix("https://doi.org/") == FIELD_DOI,
            "Wrong raw field bibliography",
        )
        matched += 1
    require(matched == 1, "Raw record absent")
    require(
        facts["identifier_keys"]["field_literal_doi"] == [FIELD_DOI]
        and facts["identifier_keys"]["field_pmid"] == ["19638423"]
        and facts["identifier_keys"]["reference_doi"] == [FIELD_DOI, "10.1099/ijsem.0.004332"]
        and facts["identifier_keys"]["bibliography_doi"] == ["10.1016/j.bbrc.2011.04.126"],
        "Role mix-up",
    )
    (field,) = facts["retained_record"]["matched_collection_fields"]
    (reference,) = field["field_owner_references"]
    (resolved,) = reference["reference_candidates"]
    require(
        field["collection_field_pointer"] == "/63650/External links/culture collection no."
        and field["token_matches"] == [{"token_index": 1, "character_span": [13, 24]}]
        and reference["raw_reference_id"] == 43358
        and reference["reference_id_pointer"] == "/63650/External links/@ref"
        and resolved["reference_pointer"] == "/63650/Reference/1",
        "Wrong scope of source reference",
    )
    require(
        value["counts"]["lead_without_prior_graph_or_explicit_bibliography"] == 1
        and value["production_credit"] == value["scientific_review_credit"] == 0,
        "Control not held at bibliographic scope",
    )
    return {
        "verification": "passed",
        "report_sha256": digest(raw),
        "release_row_sha256": digest(edge),
        "graph_row_hashes": checks,
        "raw_bacdive_sha256": value["bindings"]["raw_sha256"],
        "ordinal": 3001385,
        "scope": "collection_field_bibliographic_association",
        "scientific_review_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("report", "kg", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    result = run(args.report, args.kg)
    save_once(args.output, encoded(result))
    print(digest(args.output.read_bytes()), result["verification"])
