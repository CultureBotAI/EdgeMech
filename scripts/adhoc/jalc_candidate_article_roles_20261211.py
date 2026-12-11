"""Bind five JaLC dispositions to native bibliography positions (EdgeMech #321, 2026-12-11)."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from replay_seven_datacite_registrations_20261211 import MAP
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FULL = "2ed11a6bfeb65ce6f7a6a0a6927eac84448cf7682b2df92f0b5314aebf5ce22c"
ARCHIVE = "007a17e3446e83941813b94b76304e1e6833772a77bc3ebf353989e4800a1d78"
NOTES = "d845403147c365695a5b9d2622f76c8533fec25f03af541a000a1032015035af"
BOOK_GUIDE = "https://www.japanlinkcenter.org/manual/book_report/book_classification.html?page=book_report"
SOURCE_RECORD = "de11c7f0feb1767076277fca238a80d95a1273d8888584107ead02bb9ff8e86b"


def object_role(data):
    if data.get("content_type") == "BK" and data.get("book_classification") == "03":
        return "distinct_degree_thesis_with_matching_title"
    if (data.get("content_type") == "JA" and data.get("article_type") == "pub"
            and data.get("edition", {}).get("variation") == "VoR"):
        return "indexed_article_version_of_record"
    raise ValueError("Source resource type differs from the individually compared cohort")


def verify_registration(raw, exit_bytes, archive):
    receipt = json.loads(raw)
    require(exit_bytes == b"2\n" and receipt.get("status") == "pending" and receipt.get("reason") == "deferred"
            and receipt.get("record_sha256") == SOURCE_RECORD and receipt.get("object_sha256") == digest(archive)
            and type(receipt.get("size_bytes")) is int and receipt["size_bytes"] == len(archive),
            "Receipt or exit differs from the deferred JaLC source registration")


def run(root, directory):
    works = json.loads(checked_file(root / "nonmedra-15-census-coverage-20261211/full.json", MAP))["works"]
    rows = json.loads(checked_file(directory / "full.json", FULL))["rows"]
    notes = csv.DictReader(io.StringIO(checked_file(directory / "individual-work-readbacks.tsv", NOTES).decode()), delimiter="\t")
    archive = checked_file(directory / "jalc-five-registrations.zip", ARCHIVE)
    registration = {"local-registration.json": (directory / "local-registration.json").read_bytes(),
                    "registration-exit.txt": (directory / "registration-exit.txt").read_bytes()}
    verify_registration(registration["local-registration.json"], registration["registration-exit.txt"], archive)
    final = []
    with ZipFile(io.BytesIO(archive)) as bundle:
        for record, note in zip(rows, notes, strict=True):
            doi, pmid = note["doi"], note["pmid"]
            item = works[doi]
            require((doi, pmid, "JaLC", pmid) == (record["doi"], record["pmid"], item["agency"], item["pmid"]),
                    "Registration, individual note and native PMID differ")
            raw = bundle.read(record["path"])
            data = json.loads(raw)["data"]
            require(digest(raw) == record["sha256"] and data["doi"].casefold() == doi
                    and all(i["role"] == "bibliography" for i in item["native_items"])
                    and note["role"] == object_role(data), "Source member, role or individual note differs")
            final.append(dict(note, native_items=item["native_items"], content_type=data["content_type"],
                              book_classification=data.get("book_classification"), edition=data.get("edition"),
                              article_type=data.get("article_type"), pubmed_response_sha256=record["pubmed_sha256"],
                              pubmed_response_member=record["pubmed_member"], pubmed_pointer=record["pubmed_pointer"],
                              source_member=record["path"], source_sha256=record["sha256"]))
    items = [i["item_pointer"] for row in final for i in row["native_items"]]
    require(len(final) == len({row["doi"] for row in final}) == 5 and len(set(items)) == len(items) == 7,
            "Different work or native item count")
    output = {"source_map_sha256": MAP, "source_zip_sha256": ARCHIVE, "source_full_sha256": FULL,
              "individual_readbacks_sha256": NOTES, "book_classification_guide": BOOK_GUIDE,
              "counts_by_work": Counter(r["role"] for r in final),
              "counts_by_item": Counter(r["role"] for r in final for _ in r["native_items"]), "rows": final}
    publish(directory / "roles.json", encoded(output), allow_identical=True)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, ("doi", "pmid", "role", "item_count", "item_pointers", "source_sha256",
                                     "pubmed_response_sha256", "reason"), delimiter="\t", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    for row in final:
        writer.writerow(dict(row, item_count=len(row["native_items"]),
                             item_pointers=" | ".join(i["item_pointer"] for i in row["native_items"])))
    publish(directory / "work-roles.tsv", stream.getvalue().encode(), allow_identical=True)
    members = ("plan.json", "pilot.json", "pilot-source.zip", "full.json", "manifest.json", "jalc-five-registrations.zip",
               "SOURCE-PROVENANCE.json", "local-registration.json", "registration-exit.txt", "roles.json", "work-roles.tsv",
               "individual-work-readbacks.tsv")
    lines = []
    for name in members:
        data = registration[name] if name in registration else (directory / name).read_bytes()
        lines.append(f"{digest(data)}  {name}\n")
    publish(directory / "HANDOFF.sha256", "".join(lines).encode(), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    run(args.root, args.directory)

