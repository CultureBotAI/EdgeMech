"""Plan an offline primary PubMed XML accession check for the #321 inventory, 2026-12-11.

Inputs are the frozen native item/census evidence, a prior XML control, local source
files and the local installed catalogue. Outputs contain only citation identifiers,
roles, positions and provenance. This program issues no requests for records.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import SpooledTemporaryFile

from compare_residual_pmid_titles_20261211 import ITEMS, PINS, checked, read_targets

PREVIOUS = "residual-pmid-med-title-index-20261211/full-final.json"
PREVIOUS_SHA = "059227a1e81871209468d77bfd33512d7b2280b09c1d9e2f2efa7cb918ddb06b"
CONTROL = "taxonomic-owner-3451221-paper/pmid-27958192.xml"
CONTROL_SHA = "9affa64dfce2cc64e9bf2ca2c46da11cb72e7f7b8c57d1cd942955d1400d44a9"
KNOWN = "10.1099/ijsem.0.001411"
SELECTOR = "source:ncbi:bacdive-996-pubmed-efetch-20261211"
DOI = re.compile(r"10\.[0-9]{4,9}/[^\s\x00-\x1f<>@]+", re.ASCII | re.IGNORECASE)
FIRST = "18652"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def records(raw, *, include_literals=False):
    """Bind direct fields to the PMID of their immediate PubmedArticle."""
    root = ET.fromstring(raw)
    if root.tag != "PubmedArticleSet":
        raise ValueError("Expected PubmedArticleSet")
    result = {}
    for index, article in enumerate(root):
        if article.tag != "PubmedArticle":
            continue
        citations = article.findall("MedlineCitation")
        if len(citations) != 1:
            raise ValueError("Expected one MedlineCitation")
        citation = citations[0]
        articles = citation.findall("Article")
        if len(articles) != 1:
            raise ValueError("Expected one Article in MedlineCitation")
        own = citation.findall("PMID")
        if len(own) != 1 or not re.fullmatch(r"[1-9][0-9]*", own[0].text or ""):
            raise ValueError("Missing or ambiguous primary PMID")
        uid = own[0].text
        data = article.findall("PubmedData")
        if len(data) > 1:
            raise ValueError("Ambiguous PubmedData")
        lists = data[0].findall("ArticleIdList") if data else []
        if len(lists) > 1:
            raise ValueError("Ambiguous ArticleIdList")
        ids = lists[0].findall("ArticleId") if lists else []
        if any(node.text != uid for node in ids if node.get("IdType") == "pubmed") or uid in result:
            raise ValueError("Conflicting or repeated primary PMID")
        found = {}
        for label, nodes in (
            ("article_id_list", [node for node in ids if node.get("IdType") == "doi"]),
            ("article_elocation", articles[0].findall("ELocationID[@EIdType='doi']")),
        ):
            values = []
            for node in nodes:
                value = (node.text or "").strip()
                usable = DOI.fullmatch(value) and node.get("ValidYN", "Y") == "Y"
                entry = {"doi": value if usable else None, "usable": bool(usable)}
                if include_literals:
                    entry.update(source_text=node.text, valid_attribute=node.get("ValidYN"))
                values.append(entry)
            found[label] = values
        result[uid] = {"article_index": index, **found}
    return result


def native(root, only):
    selected = read_targets(root, only)
    previous = json.loads(checked(root / PREVIOUS, PREVIOUS_SHA))["by_pmid"]
    if selected.keys() != ({only} if only else previous.keys()):
        raise ValueError("Target set differs from retained report")
    raw = gzip.decompress(checked(root / ITEMS, PINS[ITEMS])).decode()
    rows = []
    for row in csv.DictReader(io.StringIO(raw), delimiter="\t"):
        uid = row["pmid"]
        if uid not in selected or row["item_pointer"] not in selected[uid]["native_items"]:
            continue
        if row["native_role"] != "bibliography" or not re.fullmatch(r"/[0-9]+", row["record_pointer"]):
            raise ValueError("Unexpected target role or record")
        if not re.fullmatch(re.escape(row["record_pointer"]) + r"/External links/literature(?:/[0-9]+)?", row["item_pointer"]):
            raise ValueError("Unexpected bibliography pointer")
        rows.append({key: row[key] for key in ("pmid", "record_pointer", "item_pointer", "native_role", "openalex_status")})
    for uid, entry in selected.items():
        pointers = sorted(r["item_pointer"] for r in rows if r["pmid"] == uid)
        if (pointers != entry["native_items"] or pointers != previous[uid]["native_items"]
                or entry["source_sha256"] != previous[uid]["source_sha256"]):
            raise ValueError("Native or PubMed response identity differs")
    if len({row["item_pointer"] for row in rows}) != len(rows):
        raise ValueError("Repeated native position")
    return sorted(rows, key=lambda row: (int(row["pmid"]), row["item_pointer"]))


def pilot(root):
    row, = native(root, FIRST)
    if row["item_pointer"] != "/2295/External links/literature/0":
        raise ValueError("Unexpected first native case")
    source = records(checked(root / CONTROL, CONTROL_SHA))
    control = source["27958192"]
    if set(source) != {"27958192"} or any(control[key] != [{"doi": KNOWN, "usable": True}]
            for key in ("article_id_list", "article_elocation")):
        raise ValueError("Retained positive control failed")
    return {"native": row, "control_pmid": "27958192", "control": control,
            "control_file": CONTROL, "control_sha256": CONTROL_SHA, "prior_report_sha256": PREVIOUS_SHA}


@contextmanager
def source_stream(path, expected):
    """For catalogue objects, classify and parse the very bytes authenticated."""
    with path.open("rb") as original:
        if expected is None:
            yield original
            return
        hasher = hashlib.sha256()
        with SpooledTemporaryFile(max_size=8 * 1024 * 1024) as snapshot:
            while chunk := original.read(1024 * 1024):
                hasher.update(chunk)
                snapshot.write(chunk)
            if hasher.hexdigest() != expected:
                raise ValueError(f"Catalogue object differs from its SHA-256: {expected}")
            snapshot.seek(0)
            yield snapshot


def inventory(root, library, cli, uids):
    raw_catalog = subprocess.check_output([str(cli), "list"])
    catalog = json.loads(raw_catalog)
    counts = Counter()
    evidence = []
    misses = set()
    listed = subprocess.check_output(["rg", "--files", "--hidden", "--no-ignore", "--max-depth", "5", "-0",
        "-g", "*.xml", "-g", "*.zip", "-g", "*.xml.gz", str(root)])
    candidates = []
    for token in listed.decode().split("\0"):
        if not token:
            continue
        path = Path(token)
        parts = path.relative_to(root).parts
        if any(re.search(r"test|suite|gate|^dist$|^\.git$", part, re.IGNORECASE) for part in parts[:-1]):
            continue
        if re.search(r"junit|pytest", path.name, re.IGNORECASE):
            continue
        candidates.append((str(path.relative_to(root)), path, None))
    for record_id, record in sorted(catalog.items()):
        if record["kind"] != "artifact" and not re.search(r"xml|zip", record["media_type"], re.IGNORECASE):
            continue
        obj = record["object_sha256"]
        path = library / "objects" / "sha256" / obj[:2] / obj
        if path.is_file():
            candidates.append(("catalog:" + record_id, path, obj))
        else:
            misses.add(record_id)
    for locator, path, expected in sorted(candidates):
        def inspect(stream, member=""):
            head = stream.read(8192)
            if b"<PubmedArticleSet" not in head:
                return
            raw = head + stream.read()
            extracted = records(raw)
            evidence.append({"locator": locator, "member": member, "xml_sha256": digest(raw),
                             "primary_pmids": sorted(extracted, key=int),
                             "target_records": {uid: extracted[uid] for uid in sorted(extracted.keys() & uids, key=int)}})
        counts["candidate_files_or_catalog_rows"] += 1
        with source_stream(path, expected) as reader:
            magic = reader.read(4)
            reader.seek(0)
            if magic[:2] == b"PK" and zipfile.is_zipfile(reader):
                counts["zip_files_or_catalog_rows"] += 1
                with zipfile.ZipFile(reader) as archive:
                    for member in archive.infolist():
                        if member.is_dir() or not member.filename.lower().endswith((".xml", ".xml.gz")):
                            continue
                        counts["zip_xml_members"] += 1
                        with archive.open(member) as stream:
                            if member.filename.lower().endswith(".gz"):
                                with gzip.GzipFile(fileobj=stream, mode="rb") as expanded:
                                    inspect(expanded, member.filename)
                            else:
                                inspect(stream, member.filename)
            elif magic[:2] == b"\x1f\x8b":
                with gzip.GzipFile(fileobj=reader, mode="rb") as expanded:
                    inspect(expanded, path.name + " (gzip)")
            else:
                reader.seek(0)
                inspect(reader)
    return {"catalog_rows": len(catalog), "catalog_cli_output_sha256": digest(raw_catalog),
            "selector_record_ids": sorted(key for key, row in catalog.items() if SELECTOR in row["identifiers"]),
            "catalog_only_artifact_or_xml_records": sorted(misses), "counts": dict(counts), "pubmed_xml": evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--library", type=Path, default=Path.home() / "Literature")
    parser.add_argument("--cli", type=Path, default=Path.home() / ".local/bin/literature")
    args = parser.parse_args()
    canary = pilot(args.root)
    saved = args.out / "pilot.json"
    pilot_bytes = (json.dumps(canary, indent=2) + "\n").encode()
    if args.mode == "pilot":
        saved.write_bytes(pilot_bytes)
        return
    if saved.read_bytes() != pilot_bytes:
        raise ValueError("Saved pilot differs")
    rows = native(args.root, None)
    uids = sorted({row["pmid"] for row in rows}, key=int)
    if rows[0] != canary["native"] or (len(uids), len(rows)) != (996, 1208):
        raise ValueError("Unexpected complete target cohort")
    result = inventory(args.root, args.library, args.cli, set(uids))
    result["status_by_pmid"] = dict(Counter(dict((r["pmid"], r["openalex_status"]) for r in rows).values()))
    result["native_items_by_status"] = dict(Counter(r["openalex_status"] for r in rows))
    result["retained_target_pmids"] = sorted({uid for s in result["pubmed_xml"] for uid in s["target_records"]}, key=int)
    (args.out / "pmids.txt").write_text("\n".join(uids) + "\n")
    with (args.out / "native-items.tsv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (args.out / "local-inventory.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
