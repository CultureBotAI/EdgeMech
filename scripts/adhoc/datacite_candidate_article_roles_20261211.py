"""Attach seven individual registration dispositions to the exact native bibliography items (#321, 2026-12-11)."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from replay_seven_datacite_registrations_20261211 import MAP
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SOURCE = "41371bfa038269f44e2fc547a2ef31b5a056c29b087c90bf2e17c6c4b29160be"
NOTES = "a13c4c11082f2e0fe77bef41ddd5584426ca0db0255c9c2b908d230cf2d62e11"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root, out = args.root, args.out
    works = json.loads(checked_file(root / "nonmedra-15-census-coverage-20261211/full.json", MAP))["works"]
    source = json.loads(checked_file(out / "full.json", SOURCE))["rows"]
    notes = csv.DictReader(io.StringIO(checked_file(out / "individual-work-readbacks.tsv", NOTES).decode()), delimiter="\t")
    table = io.StringIO()
    result = []
    for record, note in zip(source, notes, strict=True):
        doi, pmid = note["doi"], note["pmid"]
        require((record["doi"], record["pmid"], works[doi]["pmid"], works[doi]["agency"]) == (doi, pmid, pmid, "DataCite"),
                "Mismatch between native occurrence, PubMed identity and registered resource")
        require(all(item["role"] == "bibliography" for item in works[doi]["native_items"]), "Unexpected native role")
        result.append(dict(note, native_items=works[doi]["native_items"], datacite_source_sha256=record["sha256"],
                           datacite_source_member=record["path"], pubmed_source_sha256=record["pubmed_sha256"],
                           pubmed_source_member=record["pubmed_member"], pubmed_pointer=record["pubmed_pointer"]))
    require(len(result) == len({r["doi"] for r in result}) == 7, "Different seven DOI names")
    items = [i["item_pointer"] for r in result for i in r["native_items"]]
    require(len(items) == len(set(items)) == 8, "Incorrect set of native bibliography items")
    roles = Counter(r["registered_object_role"] for r in result)
    item_roles = Counter(r["registered_object_role"] for r in result for _ in r["native_items"])
    report = {"source_map_sha256": MAP, "source_full_sha256": SOURCE, "individual_readbacks_sha256": NOTES,
              "doi_count_by_object_role": roles, "item_count_by_object_role": item_roles,
              "doi_count_by_identity": Counter(r["work_identity"] for r in result),
              "item_count_by_identity": Counter(r["work_identity"] for r in result for _ in r["native_items"]),
              "rows": result}
    fields = ("doi", "pmid", "registered_object_role", "work_identity", "primary_edition_doi", "item_count",
              "item_pointers", "datacite_source_sha256", "pubmed_source_sha256", "reason")
    writer = csv.DictWriter(table, fieldnames=fields, delimiter="\t", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    for row in result:
        writer.writerow(dict(row, item_count=len(row["native_items"]),
                             item_pointers=" | ".join(i["item_pointer"] for i in row["native_items"])))
    publish(out / "roles.json", encoded(report), allow_identical=True)
    publish(out / "work-roles.tsv", table.getvalue().encode(), allow_identical=True)
    members = ("plan.json", "pilot.json", "pilot-source.zip", "individual-work-readbacks.tsv", "full.json",
               "manifest.json", "datacite-seven-registrations.zip", "roles.json", "work-roles.tsv",
               "SOURCE-PROVENANCE.json", "local-registration.json", "catalog-selector.json", "catalog-status.json",
               "stock-started.utc", "stock-ended.utc", "stock-exit.txt", "stock.stderr", "stock.stdout", "stock-slot-return.txt")
    contents = "".join(f"{digest((out / name).read_bytes())}  {name}\n" for name in members)
    publish(out / "HANDOFF.sha256", contents.encode(), allow_identical=True)


if __name__ == "__main__":
    main()
