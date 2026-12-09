"""Verify one September record's bibliography via explicit deposited-strain equalities (2026-12-09).

Read the original producer, release roster, MicrobeDecoder, BacDive, GTDB, GSS and the three
selected public identity sources. Emit one private bibliographic ownership receipt, with no
scientific admission or union modification. No sequences, cultivation or functional fields.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from adjudicate_residual_designation_citation_owners_20261209 import GTDB_RECEIPT
from check_microbedecoder_assembly_bacdive_20261209 import raw_pointer
from corroborate_residual_gtdb_strain_identifiers_20261209 import (
    INPUTS,
    bound_native,
    metadata,
    tokens,
)
from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import GSS, save_verified_private
from verify_assembly_citation_correction_20261209 import require
from verify_bacdive_citation_sidecars_20261208 import iter_records

CASE = 7779195
IDX = 54244
DOI = "10.1099/ijs.0.043927-0"
TYPES = {"C3", "CGMCC 1.10998", "NBRC 108789"}
SOURCES = {
    "epmc.json": "2eb70951eb80a4665cb1389dae8a32ed1a68bd4ee157f16984c4b7a6a34ede69",
    "nbrc-108789.html": "f7a24d356f9b641184ea853c88d6d01af2fdfb315d3ba20f12e334218ba142a7",
    "ncbi-assembly.json": "6512cc00920a67749ed1c6a7390aecb3da175a796240ccf7a8e344684c58a1bd",
}
FINALIZER = "3f90d78188bdbe5680a5e80be7dcc35e131e5fa73518670bd56986eebd59743f"
SEPT = "7db0afbc4ed6e717a893869f7a5656a3661d1ec9b8c32b204371b8c7ef7fb0de"


class Catalog(HTMLParser):
    """Read the heading and two labelled identity columns on the selected catalogue page."""

    def __init__(self):
        super().__init__()
        self.cell = None
        self.fields = {}
        self.text = []
        self.label = ""

    def handle_starttag(self, tag, attrs):
        if tag in {"th", "td", "h3"}:
            self.cell, self.text = tag, []

    def handle_data(self, data):
        if self.cell:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag != self.cell:
            return
        value = " ".join("".join(self.text).split())
        if tag == "th":
            self.label = value
        elif tag == "h3":
            if value.startswith("NBRC "):
                require("heading" not in self.fields, "Ambiguous NBRC catalogue headings")
                self.fields["heading"] = value
        elif self.label in {"Other Culture Collection No.", "Other No."}:
            self.fields[self.label] = value
            self.label = ""
        self.cell = None


def public_identity(sources):
    epmc = json.loads(checked(sources / "epmc.json", SOURCES["epmc.json"]))["resultList"]["result"]
    (article,) = epmc
    require(article["doi"] == DOI and article["pmid"] == "23159755", "Wrong primary paper")
    phrase = "C3(T) (=CGMCC 1.10998(T)=NBRC 108789(T)) representing the type strain."
    require(
        article["abstractText"].endswith(phrase), "Primary abstract lacks exact type declaration"
    )
    html = checked(sources / "nbrc-108789.html", SOURCES["nbrc-108789.html"])
    parser = Catalog()
    parser.feed(html.decode("utf-8"))
    require(
        parser.fields["heading"].startswith("NBRC 108789:")
        and "Parundibacterium terreum" in parser.fields["heading"]
        and parser.fields["Other Culture Collection No."] == "CGMCC 1.10998=DSM 102222"
        and parser.fields["Other No."] == "C3",
        "Collection authority does not identify the deposits",
    )
    (asm,) = json.loads(checked(sources / "ncbi-assembly.json", SOURCES["ncbi-assembly.json"]))[
        "reports"
    ]
    asm_values = (
        asm["accession"],
        asm["assembly_info"]["paired_assembly"]["accession"],
        asm["assembly_info"]["biosample"]["accession"],
        asm["organism"]["infraspecific_names"]["strain"],
    )
    require(
        asm_values == ("GCF_014636315.1", "GCA_014636315.1", "SAMD00244915", "CGMCC 1.10998"),
        "Wrong NCBI assembly, version, BioSample, or deposit",
    )
    return {
        "primary": {
            "doi": DOI,
            "pmid": "23159755",
            "title": article["title"],
            "locator": "last sentence of indexed abstract",
            "excerpt": phrase,
            "access": "Europe PMC indexed abstract; full article not inspected",
            "url": "https://europepmc.org/abstract/MED/23159755",
        },
        "collection": {
            "url": "https://www.nite.go.jp/nbrc/catalogue/NBRCCatalogueDetailServlet?CAT=00108789&ID=NBRC",
            **parser.fields,
        },
        "assembly": {
            "url": "https://www.ncbi.nlm.nih.gov/datasets/genome/GCF_014636315.1/",
            "accession": asm_values[0],
            "paired": asm_values[1],
            "biosample": asm_values[2],
            "strain": asm_values[3],
            "organism_name": asm["organism"]["organism_name"],
        },
    }


def run(args):
    kg = args.kg
    inventory = json.loads(checked(args.inventory, INPUTS["full"]))
    (orig,) = (r for r in inventory["occurrences"] if r["ordinal"] == CASE)
    (owner,) = (r for r in inventory["raw_records"] if r["raw_index"] == IDX)
    require(
        owner["bacdive_id"] == 131260 and orig["raw_record_candidates"][0]["raw_index"] == IDX,
        "Unexpected BacDive record or array index",
    )
    bound_native(kg / "data/raw/database.csv", [orig])
    native_tokens = tokens(orig["native_strain_cell"], ";")
    require(
        native_tokens == TYPES
        and orig["native_assembly_cell"] == "RS_GCF_014636315.1"
        and orig["native_row"] == 20527
        and orig["native_bacdive_id"] == "131260",
        "Wrong native source",
    )
    (raw,) = (r for i, r in iter_records(kg / "data/raw/bacdive_strains.json") if i == IDX)
    deposits = raw_pointer(raw, IDX, f"/{IDX}/External links/culture collection no.")
    require(
        raw["General"]["BacDive-ID"] == 131260
        and tokens(deposits, ",") == {"DSM 102222", "NBRC 108789"},
        "Wrong raw deposits",
    )
    for mention in owner["typed_mentions"]:
        value = raw_pointer(raw, IDX, mention["pointer"])
        start, end = mention["span"]
        require(value[start:end] == mention["literal"], "Original DOI span differs")
    roles = Counter(m["role"] for m in owner["typed_mentions"])
    require(
        roles == {"reference_doi": 3, "bibliography_doi": 1, "record_doi": 1}
        and [
            m["normalized_doi"] for m in owner["typed_mentions"] if m["role"] == "bibliography_doi"
        ]
        == [DOI],
        "Raw DOI role assignment differs",
    )
    data = checked(kg / "data/raw/lpsn_gss.csv", GSS)
    taxon_rows = {
        r["record_no"]: r
        for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
        if r["record_no"] in {"70379", "790841"}
    }
    require(
        taxon_rows["790841"]["record_lnk"] == "70379"
        and all(tokens(row["nomenclatural_type"], ";") == TYPES for row in taxon_rows.values()),
        "GSS source link or nomenclatural type differs",
    )
    require(
        all(
            {k: r[k] for k in orig["gss_rows"][i]} == orig["gss_rows"][i]
            for i, r in taxon_rows.items()
        ),
        "Original GSS inventory differs",
    )
    (previous,) = (
        r
        for r in json.loads(checked(args.gtdb_receipt, GTDB_RECEIPT))["occurrences"]
        if r["ordinal"] == CASE
    )
    by_assembly, _ = metadata(kg / "data/raw/gtdb", args.guards, {"GCF_014636315.1"})
    require(
        previous["release_metadata_hits"] == by_assembly["GCF_014636315.1"]
        and previous["strain_status"] == "no_confirming_three_source_token",
        "Original GTDB crosswalk changed",
    )
    (gtdb,) = previous["release_metadata_hits"]
    selected = public_identity(args.sources)
    require(
        gtdb["ncbi_strain_identifiers"] == selected["assembly"]["strain"]
        and gtdb["ncbi_biosample"] == selected["assembly"]["biosample"]
        and gtdb["ncbi_genbank_assembly_accession"] == selected["assembly"]["paired"],
        "Public/frozen assembly differs",
    )
    (release,) = (
        r
        for r in json.loads(gzip.decompress(checked(args.september, SEPT)))["rows"]
        if r["ordinal"] == CASE
    )
    require(
        release["occurrence_id"] == orig["occurrence_id"]
        and release["row_sha256"] == orig["row_sha256"],
        "Original release row differs",
    )
    source_dir = kg / "data/transformed/microbedecoder"
    finalizer = json.loads(checked(source_dir / "source_finalization.json", FINALIZER))
    produc = checked(source_dir / "edges.tsv", finalizer["members"]["edges.tsv"]["sha256"])
    header = produc[: produc.index(b"\n")]
    columns = header.decode().split("\t")
    prefix = (
        "\t".join(
            release[k]
            for k in ("subject", "predicate", "object", "relation", "primary_knowledge_source")
        ).encode()
        + b"\t"
    )
    matches = [
        (n, dict(zip(columns, line.rstrip(b"\r\n").decode().split("\t"), strict=True)))
        for n, line in enumerate(io.BytesIO(produc), 0)
        if line.startswith(prefix)
    ]
    ((producer_row, fields),) = matches
    require(
        fields["source_record"]
        == release["source_record"]
        == "sha256:" + inventory["native_csv_sha256"] + "#record=20527",
        "Producer row lacks the original native record",
    )
    return {
        "format": "edgemech-external-deposit-record-owner/v1",
        "ordinal": CASE,
        "occurrence_id": orig["occurrence_id"],
        "row_sha256": orig["row_sha256"],
        "source_sha256": SOURCES,
        "release": release,
        "producer_finalizer_sha256": FINALIZER,
        "producer_member_sha256": finalizer["members"]["edges.tsv"]["sha256"],
        "producer_data_row": producer_row,
        "native_row": 20527,
        "native_strain": orig["native_strain_cell"],
        "native_lpsn": orig["native_lpsn"],
        "released_lpsn": orig["released_lpsn"],
        "gss": orig["gss_rows"],
        "gss_sha256": GSS,
        "raw_index": IDX,
        "bacdive_id": 131260,
        "raw_deposit_field": {f"/{IDX}/External links/culture collection no.": deposits},
        "raw_sha256": inventory["raw_sha256"],
        "input_inventory_sha256": INPUTS["full"],
        "gtdb_receipt_sha256": GTDB_RECEIPT,
        "gtdb": gtdb,
        "independent_sources": selected,
        "source_mentions": [
            {
                k: m[k]
                for k in (
                    "literal",
                    "normalized_doi",
                    "role",
                    "resource_type",
                    "pointer",
                    "span",
                    "reference_id",
                    "reference_pointer",
                )
            }
            for m in owner["typed_mentions"]
        ],
        "decision": "accept_record_bibliography_owner",
        "reason": "The original type paper and NBRC independently equate the assembly deposit to the raw record deposit. All original DOI roles are retained.",
        "scientific_credit": 0,
        "production_credit": 0,
        "calibration_credit": 0,
        "cumulative_union_updated": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("kg", "inventory", "gtdb-receipt", "guards", "september", "sources", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    payload = encoded(run(args))
    save_verified_private(args.out, payload)
    print(digest(payload))
