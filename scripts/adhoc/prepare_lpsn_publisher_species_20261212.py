"""Package a single LPSN species-to-publication row and its retained publisher passage.

December 12, 2026. Reuse the September release reader, M1 physical pilot and
archived page witness. All inputs are local and all outputs are neutral source metadata.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest
from replay_authored_bacdive_citations_20261210 import encoded
from stage_conditional_lpsn_publication_16814951_20261211 import read_release_row, require

ORDINAL = 8053242
OCCURRENCE = "urn:kg-microbe:occurrence:v1:5507e73b3dec28b29e690db2469e8da9cc1cf39694ba0a0c60289f96fa43ae18"
ROW = "b8890001fd043cb4fce76c757f7c7fad43e075a3b8110bdfeccad13e98daae3a"
DOI = "10.1007/s10482-020-01486-3"
TAXON = "lpsn:20287"
NAME = "Pirellulimonas nuda"
CASE = "lpsn-pirellulimonas-publication-8053242-20261212"
PREVIOUS = "wiegand-pla175-deposit-5847544-20261211"
PAGE_HEADING = "Description of Pirellulimonas nuda sp. nov."


def released_endpoints(path):
    wanted = {TAXON: (289316, "biolink:OrganismTaxon", NAME),
              "doi:" + DOI: (2788699, "biolink:Publication", "")}
    found = {}
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.readline()
        sha.update(header)
        for i, line in enumerate(stream, 2):
            sha.update(line)
            node_id = line.split(b"\t", 1)[0].decode()
            if node_id in wanted:
                require(node_id not in found, "Repeated released endpoint")
                fields = dict(zip(header.decode().rstrip("\n").split("\t"),
                                  line.decode().rstrip("\n").split("\t"), strict=True))
                require((i, fields["category"], fields["name"]) == wanted[node_id], "Different released endpoint")
                found[node_id] = {"id": node_id, "line": i, "category": fields["category"], "name": fields["name"],
                                  "row_sha256": digest(line)}
    require(sha.hexdigest() == "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"
            and found.keys() == wanted.keys(), "Different September node member or missing endpoint")
    return found


def prepare(root, data):
    out = root / CASE
    control = json.loads(checked(out / "operator/physical-pilot.json",
                                 "fc7f9ad9a4596f8a227b0616a123a2665b0e49e56b6c552198609805715198b9"))
    row, = control["rows"]
    require(row["ordinal"] == ORDINAL and row["row_sha256"] == ROW and row["occurrence_id"] == OCCURRENCE
            and row["eligible"] is True and all(row[k] is False for k in
            ("already_observed", "frozen_overlap", "historical_overlap")), "Different physical pilot")
    release = data / "merged/20260929"
    header, raw = read_release_row(release / "merged-kg_edges.tsv", ORDINAL, ROW)
    source = dict(zip(header.decode().rstrip("\n").split("\t"), raw.decode().rstrip("\n").split("\t"), strict=True))
    require([source[k] for k in ("subject", "predicate", "object", "relation", "primary_knowledge_source")] ==
            [TAXON, "biolink:close_match", "doi:" + DOI, "skos:closeMatch", "infores:lpsn"], "Different relationship")
    producer = checked(data / "transformed/lpsn_api/edges.tsv",
                       "a632b41cd360b31e2104496d249ba872426e27b406c79e528823a620f85ad339").splitlines(keepends=True)
    ph, *items = producer
    wanted = ("\t".join(source[k] for k in ph.decode().rstrip("\n").split("\t")) + "\n").encode()
    require([i for i, item in enumerate(items, 2) if item == wanted] == [11110], "Producer occurrence differs")
    native = json.loads(checked(data / "raw/lpsn/api_cache/20287.json",
                                "56abeaad89aa26cfd43d772825e509e9f3cc6e8796e464361d02b122617f4495"))
    require((native["id"], native["category"], native["full_name"], native["publication_doi"], native["publication_pmid"],
             native["publication_kind"], native["ijsem_list_doi"]) ==
            (20287, "species", NAME, DOI, 33151460, "effective", "10.1099/ijsem.0.004846"), "Different registry work")
    record = checked(root / PREVIOUS / "neutral/paper-record.json",
                     "1147019af0f5813e89c828be77b39532d52268fca5d9ae3af72caca8d9896c48")
    pdf = checked(root / "wiegand-eight-gram-20261210/publisher.pdf",
                  "d337665b9b8b1438674200d5e3f79af0d88814964a92c8b134c65ec0a9483e30")
    catalog = json.loads(record)
    require(len(pdf) == catalog["size_bytes"] and digest(pdf) == catalog["object_sha256"]
            and set(catalog["identifiers"]) == {"doi:" + DOI, "pmid:33151460"}, "Different retained PDF")
    page = subprocess.run(["pdftotext", "-f", "15", "-l", "15", "-layout", "-", "-"], input=pdf,
                          capture_output=True, check=True).stdout
    require(page.count(PAGE_HEADING.encode()) == 1, "Expected one exact nomenclatural heading on physical page 15")
    prior = checked(root / PREVIOUS / "neutral/SOURCE-LOCATORS.md",
                    "22197e452cede2e938921fccd60650d8742f76fc4fb9f5ec15605b23602e4cbd")
    crop = checked(root / PREVIOUS / "operator/page-1993-designation.png",
                   "8b57e7dd2397cf1d64074a8d227c00c2643839a80c921f66c7bb1fa00e408641")
    registry_keys = ("id", "full_name", "category", "authority", "lpsn_address", "publication_text",
                     "publication_kind", "publication_doi", "publication_pmid", "ijsem_list_kind", "ijsem_list_doi")
    outputs = {
        "RELEASE.tsv": header + raw, "PRODUCER.tsv": ph + wanted,
        "ENDPOINTS.json": encoded(released_endpoints(release / "merged-kg_nodes.tsv")),
        "LPSN.json": encoded({k: native[k] for k in registry_keys}), "PAPER-RECORD.json": record,
        "PAGE-1993-DESIGNATION.png": crop,
        "READING.json": encoded({"ordinal": ORDINAL, "occurrence_id": OCCURRENCE, "release_row_sha256": ROW,
                                 "producer_line": 11110, "physical_pdf_page": 15, "printed_page": 1993,
                                 "section_heading": PAGE_HEADING, "source_registry_pointer": "/publication_doi",
                                 "prior_M1_reading_receipt": PREVIOUS + "/neutral/SOURCE-LOCATORS.md",
                                 "prior_M1_reading_receipt_sha256": digest(prior), "page_crop_sha256": digest(crop),
                                 "source_pdf_sha256": digest(pdf), "source_pdf_size": len(pdf)}),
    }
    for name, content in outputs.items():
        publish(out / "neutral" / name, content, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--data", required=True, type=Path)
    args = cli.parse_args()
    prepare(args.root, args.data)
