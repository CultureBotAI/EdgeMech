# Index deposited abstract fields for BacDive's retained 996-PMID EFetch cohort.
# Inputs are pinned M1 reports, the EFetch archive, and the v10 attribution table.
# Output is a TSV of locators and digests by native citation item. EdgeMech, 2026-12-12.
import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

SOURCE = "pubmed-996-primary-article-identifiers-20261211"
PINS = {
    f"{SOURCE}/pubmed-996-efetch.zip": "e573924457d3f5365148c7522f7a575a649c8a3a8ecd27a101a496b215e609b1",
    f"{SOURCE}/full.json": "f406a9dbd147527832d6b7663b777006bd200928f94ce026ccc152ff71924244",
    "portable-journal-issue-v10-20261212/item-attributions-v10.tsv.gz": "30d14d7384c51489d3f0f48294e2161708b389304950807f7d8e508ed163bc29",
    "case-record-unresolved-bibliography-779-20261212/case-witnesses.tsv": "f38c0c9378366a65cbf8f960dbd04382037aaaacdc2503f6849bc178c9bba6f9",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_pinned(root, name):
    data = (root / name).read_bytes()
    if digest(data) != PINS[name]:
        raise ValueError(f"Source checksum mismatch: {name}")
    return data


def tsv(data):
    return csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""), delimiter="\t")


def abstract_fields(article):
    fields = article.findall("./MedlineCitation/Article/Abstract/AbstractText")
    sections = ["".join(field.itertext()) for field in fields]
    text = "\n".join(sections)
    return {
        "abstract_elements": len(sections),
        "abstract_characters": sum(map(len, sections)),
        "abstract_nonblank": int(any(section.strip() for section in sections)),
        "abstract_text_sha256": digest(text.encode("utf-8")) if sections else "",
    }


def index_rows(root, pilot):
    reports = json.loads(read_pinned(root, f"{SOURCE}/full.json"))["by_pmid"]
    if pilot is not None and pilot not in reports:
        raise ValueError(f"PMID is outside the source cohort: {pilot}")
    wanted = {pilot} if pilot else set(reports)
    sidecar = tsv(
        gzip.decompress(
            read_pinned(root, "portable-journal-issue-v10-20261212/item-attributions-v10.tsv.gz")
        )
    )
    positions = {}
    for row in sidecar:
        pointer = row["item_pointer"]
        if pointer in positions:
            raise ValueError(f"Repeated native pointer: {pointer}")
        positions[pointer] = row
    cases = defaultdict(set)
    for row in tsv(
        read_pinned(root, "case-record-unresolved-bibliography-779-20261212/case-witnesses.tsv")
    ):
        cases[row["pmid"], row["item_pointer"]].add(int(row["ordinal"]))

    output = []
    observed = set()
    with ZipFile(io.BytesIO(read_pinned(root, f"{SOURCE}/pubmed-996-efetch.zip"))) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for index, receipt in enumerate(manifest["responses"]):
            if wanted.isdisjoint(receipt["requested"]):
                continue
            member = f"responses/page-{index:02}.xml"
            source = archive.read(member)
            if digest(source) != receipt["sha256"] or len(source) != receipt["bytes"]:
                raise ValueError(f"Response integrity failed: {member}")
            articles = ET.fromstring(source).findall("./PubmedArticle")
            ids = [a.findtext("./MedlineCitation/PMID") for a in articles]
            if sorted(ids) != sorted(receipt["requested"]) or len(ids) != len(set(ids)):
                raise ValueError(f"Response membership mismatch: {member}")
            for offset, (pmid, article) in enumerate(zip(ids, articles, strict=True)):
                if pmid not in wanted:
                    continue
                report = reports[pmid]
                if (
                    offset != report["article_index"]
                    or pmid in observed
                    or receipt["sha256"] != report["response_sha256"]
                ):
                    raise ValueError(f"Article locator mismatch: {pmid}")
                observed.add(pmid)
                abstract = abstract_fields(article)
                for pointer in report["native_items"]:
                    row = positions[pointer]
                    if row["pmid"] != pmid:
                        raise ValueError(f"Native PMID mismatch: {pointer}")
                    confirmed = {row[f"v{v}_confirmed_doi"] for v in range(4, 11)} - {""}
                    if len(confirmed) > 1:
                        raise ValueError(f"Conflicting attributed keys: {pointer}")
                    output.append(
                        {
                            "pmid": pmid,
                            "record_pointer": row["record_pointer"],
                            "item_pointer": pointer,
                            "native_role": row["native_role"],
                            "confirmed_doi_through_v10": next(iter(confirmed), ""),
                            "archive_member": member,
                            "member_sha256": receipt["sha256"],
                            "article_index_zero_based": offset,
                            **abstract,
                            "case_ordinals_in_saved_779_comparison": ",".join(
                                map(str, sorted(cases[pmid, pointer]))
                            ),
                        }
                    )
    if observed != wanted or len({r["item_pointer"] for r in output}) != len(output):
        raise ValueError("Incomplete PMID coverage or repeated item")
    if pilot is None and (len(observed), len(output)) != (996, 1208):
        raise ValueError("Population count differs from the frozen cohort")
    return output


def main():
    parser = argparse.ArgumentParser(description="Index retained primary PubMed abstract fields.")
    parser.add_argument("source_root", type=Path)
    parser.add_argument("--pmid", help="Limit the replay to one known PMID")
    args = parser.parse_args()
    rows = index_rows(args.source_root, args.pmid)
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
