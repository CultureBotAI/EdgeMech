"""Verify the optional per-occurrence v10 citation lookup for #321, 2026-12-12.

Read the pinned 774-case ledger and original release inputs. Write the private
pilot, the ordered case/item projection and the 774 per-case counts.
"""

import argparse
import json
from pathlib import Path

from append_pubmed_doi_spellings_20261211 import as_tsv
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from verify_bacdive_med_completeness_20261210 import require

LEDGER = "task170-census-283-20261212/handoff/exact-774.tsv"
LEDGER_SHA = "4d4b3e8da399728148c3f61ba1767dfbe1aeb1b4f617a8897303f8e1db6ee64c"
INDEX = "bacdive-citation-item-witnesses-774-20261212/verified/positions.tsv.gz"
COLUMNS = ("ordinal", "occurrence_id", "row_sha256", "bacdive_id", "record_pointer", "item_pointer", "role",
           "native_pmid_fields", "attributed_pmid", "attributed_doi", "reference_id")
CONTROL_ID = "urn:kg-microbe:occurrence:v1:f4adc5d878403bb919ae398cf0c360100ae49ebaec4e86a73b658820d7291a49"


def case_items(report):
    rows = []
    for strain in report["strains"]:
        for record in strain["records"]:
            for item in record["v10_citation_items"]:
                fields = json.dumps(item["native_pmid_fields"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                rows.append((report["ordinal"], report["occurrence_id"], report["row_sha256"], strain["bacdive_id"],
                             record["record_pointer"], item["item_pointer"], item["role"], fields,
                             item["attributed_pmid"], item["attributed_doi"], item["reference_id"]))
    return sorted(rows, key=lambda r: (r[3], r[4], r[5]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("census", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--v10-items", type=Path, help="Use the compact citation item table for the same snapshot")
    args = parser.parse_args()
    root, out = args.root, args.out
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open_lookup(args.census, root / "selected-review-scope-v1", root / "doi-full.sqlite",
                     root / "doi-full-readback-v2.json", v10_items=args.v10_items or root / INDEX) as reader:
        control = reader.lookup(1643043, CONTROL_ID)
        pilot = case_items(control)
        require(control["scope_disposition"] == "eligible" and
                [(r[3], r[5], r[7], r[8], r[9]) for r in pilot if r[8] == "16335227"] ==
                [(5118, "/5080/External links/literature/3", '{"Pubmed-ID":"16335227"}', "16335227",
                  "10.37527/2005.55.2.009")], "Native source or release control differs")
        pilot_bytes = as_tsv(COLUMNS, pilot)
        if args.phase == "pilot":
            publish(out / "pilot.tsv", pilot_bytes, allow_identical=True)
            return
        require((out / "pilot.tsv").read_bytes() == pilot_bytes, "Saved occurrence control differs")
        ledger = checked(root / LEDGER, LEDGER_SHA).decode().splitlines()
        rows, counts = [], []
        for line in sorted(ledger, key=lambda s: int(s.partition("\t")[0])):
            ordinal, occurrence, row_sha, role = line.split("\t")
            report = reader.lookup(int(ordinal), occurrence)
            require(report["scope_disposition"] == "eligible" and report["row_sha256"] == row_sha,
                    "Ledger row or eligible scope differs")
            items = case_items(report)
            rows.extend(items)
            assigned = sum(item[9] is not None for item in items)
            counts.append((ordinal, occurrence, row_sha, role, len(items), assigned, len(items) - assigned))
        require(len(counts) == len({r[0] for r in counts}) == 774, "Case ledger population differs")
        publish(out / "case-items.tsv", as_tsv(COLUMNS, rows), allow_identical=True)
        publish(out / "case-counts.tsv", as_tsv(("ordinal", "occurrence_id", "row_sha256", "census_role",
                "items", "assigned_items", "unresolved_items"), counts), allow_identical=True)


if __name__ == "__main__":
    main()
