"""Apply two independently sourced deposit equivalences to the original September citation ledger.

2026-12-09. Inputs are the full preserved v4 ledger and each subsequent assignment overlay,
the two reviewed case directories, census/scope, raw BacDive and DOI catalogue. The private
output preserves all raw roles and the prior holds; it gives no scientific or production credit.
"""

import argparse
import gzip
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from assign_verified_assembly_deposit_citations_20261209 import GTDB_FULL, release_source
from assign_verified_assembly_designation_citations_20261209 import (
    ACCEPT,
    DEPOSITS,
    HELD,
    add_layer,
)
from corroborate_residual_gtdb_strain_identifiers_20261209 import INPUTS
from inventory_assembly_bacdive_citations_20261209 import record_witness
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import (
    BASE_READBACK,
    differential,
    save_verified_private,
)
from triage_assembly_source_mismatches_20261209 import SUPPLEMENT
from verify_assembly_bacdive_k24_hold_20261209 import V4
from verify_assembly_citation_correction_20261209 import index, require
from verify_bacdive_citation_sidecars_20261208 import iter_records

PREVIOUS = "301f0576727234715c7e22dd0c58047e1cbfa701e4d362e2e078625ae6ea3ca2"
TERREUM, AMNICOLA = 7779195, 7961832
PROOFS = {
    TERREUM: "c38217c327a90ef9490baeb5fccb7636f2efdb0f8d7c24fd9bc18ff7d4b89fd6",
    AMNICOLA: "72c8d790822ae323ddf68fc06a523d150fc374bda8d32393a3a54949b63a4ef7",
}
AUTH_DOI = "10.1099/ijsem.0.006989"


def check_authority(n, directory, proof):
    def source(name):
        return checked(directory / name, proof["source_sha256"][name])

    if n == TERREUM:
        (paper,) = json.loads(source("epmc.json"))["resultList"]["result"]
        doi = "10.1099/ijs.0.043927-0"
        require(
            paper["doi"] == doi
            and paper["pmid"] == "23159755"
            and paper["abstractText"].endswith(
                "C3(T) (=CGMCC 1.10998(T)=NBRC 108789(T)) representing the type strain."
            ),
            "Primary type declaration differs",
        )
        # The independently reviewed receipt binds the catalogue's labelled deposit and designation.
        source("nbrc-108789.html")
        require(
            proof["independent_sources"]["collection"]["Other Culture Collection No."]
            == "CGMCC 1.10998=DSM 102222",
            "Reviewed NBRC alias differs",
        )
        name, raw_deposit, registry_deposit = "ncbi-assembly.json", "NBRC 108789", "CGMCC 1.10998"
        outside = []
    else:
        doi = "10.1099/ijsem.0.002422"
        pub = ET.fromstring(source("original-pubmed.xml"))
        abstract = " ".join("".join(node.itertext()) for node in pub.findall(".//AbstractText"))
        require(
            pub.findtext(".//PMID") == "29058644"
            and doi in [node.text for node in pub.findall(".//ArticleId[@IdType='doi']")]
            and abstract.endswith(
                "KYPY9T (=BCRC 81009T=LMG 29730T=KCTC 52442T) as the type strain."
            ),
            "Original paper does not establish all deposit aliases",
        )
        full = ET.fromstring(source("validation.xml"))
        require(
            full.findtext(".//article-meta/article-id[@pub-id-type='doi']") == AUTH_DOI,
            "Wrong independent nomenclature authority",
        )
        found = []
        for tr in full.findall(".//*[@id='IT1']//tr"):
            cells = [" ".join("".join(cell.itertext()).split()) for cell in tr.findall("td")]
            if cells and cells[0].startswith("Affinundibacterium amnicola "):
                found.append(cells)
        (cells,) = found
        require(
            "comb. nov." in cells[1]
            and "Undibacterium amnicola" in cells[1]
            and cells[2].startswith("KYPY9 (=BCRC 81009=KCTC 52442)"),
            "Wrong validation-list row",
        )
        name, raw_deposit, registry_deposit = "ncbi-original.json", "BCRC 81009", "KCTC 52442"
        outside = [AUTH_DOI]
    (report,) = json.loads(source(name))["reports"]
    gt = proof["gtdb"]
    require(
        report["accession"] == gt["accession"].removeprefix("RS_")
        and report["assembly_info"]["paired_assembly"]["accession"]
        == gt["ncbi_genbank_assembly_accession"]
        and report["assembly_info"]["biosample"]["accession"] == gt["ncbi_biosample"]
        and report["organism"]["infraspecific_names"]["strain"]
        == gt["ncbi_strain_identifiers"]
        == registry_deposit,
        "Versioned assembly metadata and GTDB identifying fields disagree",
    )
    return {
        "primary_doi": doi,
        "raw_collection_deposit": raw_deposit,
        "assembly_collection_deposit": registry_deposit,
        "separately_acquired_authority_dois": outside,
        "assembly": report["accession"],
    }


def merged_history(v4, readback, layers):
    rows, records = {}, {}
    before = None
    for expected, layer in zip((2, 120, 52), layers, strict=True):
        added = index(layer["added_occurrences"], "ordinal")
        require(len(added) == expected, "Unexpected predecessor layer")
        if rows:
            require(before == layer["prior_differential"], "Discontinuous predecessor union")
        rows, records = add_layer(
            rows, records, added, index(layer["added_source_records"], "raw_index")
        )
        before = differential(v4, readback, rows, records)
        require(before == layer["full_differential"], "Recomputed predecessor differs")
    index([*v4["release_occurrences"], *rows.values()], "occurrence_id")
    return rows, records, before


def bind(row, proof, record, authority, reader):
    n, bid, idx = row["ordinal"], proof["bacdive_id"], proof["raw_index"]
    (candidate,) = row["raw_record_candidates"]
    require(
        proof["format"] == "edgemech-external-deposit-record-owner/v1"
        and proof["decision"] == ACCEPT
        and all(
            row[k] == proof[k]
            for k in (
                "ordinal",
                "occurrence_id",
                "row_sha256",
                "native_row",
                "native_lpsn",
                "released_lpsn",
            )
        )
        and not row["held_in_join_policy"]
        and not proof["cumulative_union_updated"]
        and proof["gtdb_receipt_sha256"] == GTDB_FULL
        and row["assembly"] == authority["assembly"]
        and all(
            proof[k] == 0 for k in ("scientific_credit", "calibration_credit", "production_credit")
        ),
        "Wrong occurrence, dossier or source status",
    )
    require(
        row["native_bacdive_id"] == str(bid)
        and idx == record["raw_index"] == candidate["raw_index"]
        and record["bacdive_id"] == bid
        and authority["raw_collection_deposit"] in candidate["shared_deposit_tokens"]
        and reader.db.execute(
            "SELECT record_index FROM records WHERE bacdive_id=?", (bid,)
        ).fetchall()
        == [(idx,)],
        "Wrong owner or deposit witness",
    )

    def keep(m):
        return {k: v for k, v in m.items() if k != "reference_title"}

    require(
        Counter(encoded(keep(m)) for m in proof["source_mentions"])
        == Counter(encoded(keep(m)) for m in record["typed_mentions"]),
        "Dossier citation spans or roles differ",
    )
    require(
        any(
            m["role"] == "bibliography_doi" and m["normalized_doi"] == authority["primary_doi"]
            for m in record["typed_mentions"]
        )
        and not set(authority["separately_acquired_authority_dois"])
        & {m["normalized_doi"] for m in record["typed_mentions"]},
        "Incorrect attribution of primary paper or external-only DOI",
    )
    return {
        "ordinal": n,
        "occurrence_id": row["occurrence_id"],
        "row_sha256": row["row_sha256"],
        "source_record": release_source(reader, row),
        "bacdive_id": bid,
        "assembly": row["assembly"],
        "citation_record_indices": [idx],
        "citation_record_basis": "case_specific_external_deposit_equivalence",
        "external_ownership_decision_sha256": PROOFS[n],
        **{k: v for k, v in authority.items() if k != "assembly"},
    }


def run(args):
    v4 = json.loads(gzip.decompress(checked(args.base, V4["full"])))
    base_read = json.loads(checked(args.base_readback, BASE_READBACK))
    require(base_read["v4_sha256"] == V4["full"], "Wrong v4 proof")
    layers = [
        json.loads(checked(path, sha))
        for path, sha in (
            (args.supplement, SUPPLEMENT),
            (args.deposit_overlay, DEPOSITS),
            (args.designation_overlay, PREVIOUS),
        )
    ]
    prior, prior_records, before = merged_history(v4, base_read, layers)
    (prior_hold,) = layers[-1]["held_decisions"]
    require(
        prior_hold["ordinal"] == HELD and prior_hold["hold_reasons"],
        "Wrong previous designation hold",
    )
    inventory = json.loads(checked(args.residual, INPUTS["full"]))
    rows = index(inventory["occurrences"], "ordinal")
    owners = index(inventory["raw_records"], "raw_index")
    selected = [TERREUM] if args.phase == "canary" else [TERREUM, AMNICOLA]
    paths = {TERREUM: args.terreum, AMNICOLA: args.amnicola}
    evidence = {n: json.loads(checked(paths[n] / "assessment.json", PROOFS[n])) for n in selected}
    indices = {p["raw_index"] for p in evidence.values()}
    raw = {i: r for i, r in iter_records(args.raw) if i in indices}
    additions, details = {}, {}
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        for n, p in evidence.items():
            i = p["raw_index"]
            original = record_witness(
                reader.db, i, raw[i], reader.malformed.get((i, p["bacdive_id"]), [])
            )
            require(original == owners[i], "Original BacDive record/DOIs changed")
            additions[n] = bind(rows[n], p, original, check_authority(n, paths[n], p), reader)
            details[i] = original
    new, source = add_layer(prior, prior_records, additions, details)
    index([*v4["release_occurrences"], *new.values()], "occurrence_id")
    result = differential(v4, base_read, new, source)
    require(
        result["distinct_raw_or_graph_route_union"] - before["distinct_raw_or_graph_route_union"]
        == len(selected),
        "Wrong incremental eligible occurrence count",
    )
    return {
        "format": "edgemech-two-external-deposit-citation-overlay/v1",
        "phase": args.phase,
        "prior_differential": before,
        "full_differential": result,
        "added_occurrences": list(additions.values()),
        "added_source_records": list(details.values()),
        "previous_designation_hold": prior_hold,
        "occurrence_accounting": {
            "assignment_ledger_including_k24_hold": result["considered_assembly_occurrences"],
            "including_separate_designation_hold": result["considered_assembly_occurrences"] + 1,
            "qualifying": result["qualifying_assembly_occurrences"],
            "held_across_these_ledgers": result["considered_assembly_occurrences"]
            + 1
            - result["qualifying_assembly_occurrences"],
        },
        "input_sha256": {
            "v4": V4["full"],
            "v4_readback": BASE_READBACK,
            "supplement": SUPPLEMENT,
            "deposits": DEPOSITS,
            "designations": PREVIOUS,
            "residual": INPUTS["full"],
            "selected_dossiers": {str(n): PROOFS[n] for n in selected},
        },
        "incremental_qualifying": len(selected),
        "evidence_extent": "original strain record-level literature and dataset leads",
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in (
        "base",
        "base-readback",
        "supplement",
        "deposit-overlay",
        "designation-overlay",
        "residual",
        "raw",
        "terreum",
        "amnicola",
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "out",
    ):
        parser.add_argument("--" + opt, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    payload = encoded(run(args))
    save_verified_private(args.out, payload)
    print(digest(payload))
