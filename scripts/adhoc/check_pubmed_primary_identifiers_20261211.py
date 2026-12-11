"""Check PubMed primary identifier fields for 996 BacDive bibliography PMIDs (#321, 2026-12-11).

Inputs are the sealed PMID and native item tables from the retained-XML plan. A
single pilot and ten disjoint requests produce private replayable response files.
The JSON result contains citation identifiers, source positions and provenance.
"""
import argparse
import csv
import io
import json
import os
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from compare_residual_pmid_titles_20261211 import checked
from plan_residual_pubmed_xml_20261211 import CONTROL, CONTROL_SHA, FIRST, KNOWN, digest, records

PLAN = "residual-996-pubmed-xml-replay-20261211T2115Z"
PMIDS_SHA = "c2ee461b5f91e4b763bfa945eb25129391f98adc4010ff33f1fcb89db040b8c3"
ITEMS_SHA = "4ad9abee98fe2bd438fbfc2423e78f2805b016d51c390736f463f917f6370bef"
ENDPOINT = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


@contextmanager
def new_output(path):
    """Publish a complete private file without replacing another run's result."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        yield temporary
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing output differs: {path.name}")
        return
    with new_output(path) as temporary:
        temporary.write_bytes(data)


def member(archive, name, raw):
    info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_DEFLATED
    archive.writestr(info, raw)


def cohort(root):
    ids = checked(root / PLAN / "pmids.txt", PMIDS_SHA).decode().splitlines()
    native = defaultdict(list)
    data = checked(root / PLAN / "native-items.tsv", ITEMS_SHA)
    for row in csv.DictReader(io.StringIO(data.decode()), delimiter="\t"):
        native[row["pmid"]].append(row["item_pointer"])
    if len(ids) != 996 or ids[0] != FIRST or len(set(ids)) != 996 or set(ids) != set(native):
        raise ValueError("PMID cohort differs")
    return ids, native


def direct(parent, expected):
    """Reject ambiguous spellings only along a primary article identifier path."""
    children = []
    for node in parent:
        local = node.tag.rsplit("}", 1)[-1]
        if local.casefold() == expected.casefold():
            if node.tag != expected:
                raise ValueError(f"Unsupported primary identifier element: {expected}")
            children.append(node)
    return children


def check_typed_nodes(parent, tag, type_attr):
    for node in direct(parent, tag):
        for key in node.attrib:
            local = key.rsplit("}", 1)[-1].casefold()
            if (local == type_attr.casefold() and key != type_attr) or (local == "validyn" and key != "ValidYN"):
                raise ValueError(f"Unsupported attribute spelling on {tag}")
        raw_type = node.get(type_attr, "")
        if raw_type.strip().casefold() in {"doi", "pubmed"} and raw_type not in {"doi", "pubmed"}:
            raise ValueError(f"Unsupported identifier type spelling on {tag}")
        if not raw_type.strip() and (node.text or "").strip().lower().startswith("10."):
            raise ValueError(f"Untyped DOI-shaped identifier on {tag}")


def project(raw, ids):
    root = ET.fromstring(raw)
    if root.tag != "PubmedArticleSet" or any(node.tag.casefold() in {"error", "errorlist"} for node in root):
        raise ValueError("PubMed returned an unexpected response or provider error")
    if any(node.tag != "PubmedArticle" for node in root):
        raise ValueError("Non-article response needs separate citation reconciliation")
    for article in root:
        for citation in direct(article, "MedlineCitation"):
            direct(citation, "PMID")
            for owner in direct(citation, "Article"):
                check_typed_nodes(owner, "ELocationID", "EIdType")
        for data in direct(article, "PubmedData"):
            for owner in direct(data, "ArticleIdList"):
                check_typed_nodes(owner, "ArticleId", "IdType")
    observed = records(raw, include_literals=True)
    if observed.keys() - set(ids):
        raise ValueError("Response contains an unrequested primary PMID")
    result = {}
    for uid in ids:
        if uid not in observed:
            result[uid] = {"status": "requested_primary_record_absent"}
            continue
        row = observed[uid]
        nodes = row["article_id_list"] + row["article_elocation"]
        keys = sorted({entry["doi"].lower() for entry in nodes if entry["usable"]})
        if len(keys) > 1:
            status = "conflicting_identifiers"
        elif any(not entry["usable"] for entry in nodes):
            status = "unusable_identifier_present"
        elif keys:
            status = "one_primary_article_doi"
        else:
            status = "no_primary_doi_in_either_field"
        result[uid] = {**row, "status": status, "normalized_keys": keys}
    return result


def response(directory, number, ids, fetch):
    url = ENDPOINT + "?" + urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "xml"})
    path = directory / f"page-{number:02}.zip"
    if not path.exists():
        if not fetch:
            raise FileNotFoundError(path)
        with urlopen(url, timeout=90) as remote:
            if remote.status != 200 or remote.geturl() != url:
                raise ValueError("Unexpected EFetch HTTP response")
            raw = remote.read()
        receipt = {"url": url, "requested": ids, "bytes": len(raw), "sha256": digest(raw),
                   "observed_utc": datetime.now(timezone.utc).isoformat()}
        try:
            project(raw, ids)
        except (ET.ParseError, ValueError) as error:
            failure = {**receipt, "status": "response_failed_validation",
                       "failure": type(error).__name__, "message": str(error)}
            name = f"failed-page-{number:02}-{digest(encoded(failure))}.zip"
            with new_output(directory / name) as temporary, ZipFile(temporary, "w") as archive:
                member(archive, "source.xml", raw)
                member(archive, "failure.json", encoded(failure))
            raise
        with new_output(path) as temporary, ZipFile(temporary, "w") as archive:
            member(archive, "source.xml", raw)
            member(archive, "receipt.json", encoded(receipt))
    with ZipFile(path) as archive:
        if archive.namelist() != ["source.xml", "receipt.json"]:
            raise ValueError("Unexpected saved page members")
        raw = archive.read("source.xml")
        receipt = json.loads(archive.read("receipt.json"))
    if (receipt["requested"] != ids or receipt["url"] != url or receipt["sha256"] != digest(raw)
            or type(receipt["bytes"]) is not int or receipt["bytes"] <= 0 or receipt["bytes"] != len(raw)
            or datetime.fromisoformat(receipt["observed_utc"]).utcoffset() != timezone.utc.utcoffset(None)):
        raise ValueError("Saved EFetch page differs from its request or receipt")
    return receipt, raw, project(raw, ids)


def run(root, out, phase, fetch):
    ids, native = cohort(root)
    p = records(checked(root / CONTROL, CONTROL_SHA))["27958192"]
    expected = [{"doi": KNOWN, "usable": True}]
    if p["article_id_list"] != expected or p["article_elocation"] != expected:
        raise ValueError("Prior two-field positive control differs")
    groups = [ids[:1]] + [ids[i:i+100] for i in range(1, len(ids), 100)]
    plan = {"pmids_sha256": PMIDS_SHA, "items_sha256": ITEMS_SHA, "control_sha256": CONTROL_SHA,
            "control_pmid": "27958192", "control_doi": KNOWN,
            "request_groups": groups, "n_bibliography_items": sum(map(len, native.values()))}
    plan_path = out / "plan.json"
    if phase == "plan":
        save(plan_path, encoded(plan))
        return
    checked(plan_path, digest(encoded(plan)))
    receipts, sources, by_pmid = [], {}, {}
    for number, group in enumerate(groups):
        if number and fetch:
            time.sleep(1)
        receipt, raw, rows = response(out, number, group, fetch and (phase == "pilot" or number > 0))
        if number == 0:
            if rows[FIRST]["status"] == "requested_primary_record_absent":
                raise ValueError("The first native PMID was not returned")
            data = encoded({"pmid": FIRST, "native_items": native[FIRST], "row": rows[FIRST], "receipt": receipt})
            if phase == "pilot":
                save(out / "pilot.json", data)
                return
            checked(out / "pilot.json", digest(data))
        receipts.append(receipt)
        sources[f"responses/page-{number:02}.xml"] = raw
        for uid, item in rows.items():
            by_pmid[uid] = {**item, "response_sha256": receipt["sha256"], "native_items": native[uid]}
    manifest = encoded({"pmids_sha256": PMIDS_SHA, "items_sha256": ITEMS_SHA, "responses": receipts})
    archive_path = out / "pubmed-996-efetch.zip"
    if not archive_path.exists():
        with new_output(archive_path) as temporary, ZipFile(temporary, "w") as archive:
            for name, raw in sources.items():
                member(archive, name, raw)
            member(archive, "manifest.json", manifest)
    with ZipFile(archive_path) as archive:
        if archive.namelist() != [*sources, "manifest.json"] or archive.read("manifest.json") != manifest:
            raise ValueError("Source archive membership or receipt mismatch")
        for name, raw in sources.items():
            if archive.read(name) != raw:
                raise ValueError(f"Source archive mismatch for {name}")
    counts = Counter(row["status"] for row in by_pmid.values())
    item_counts = Counter()
    for row in by_pmid.values():
        item_counts[row["status"]] += len(row["native_items"])
    save(out / "full.json", encoded({"pmids_sha256": PMIDS_SHA, "items_sha256": ITEMS_SHA,
         "positive_control_pmid": "27958192", "archive_sha256": digest(archive_path.read_bytes()),
         "pages": receipts, "pmids_by_status": dict(counts), "items_by_status": dict(item_counts),
         "by_pmid": by_pmid}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("plan", "pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    run(args.root, args.out, args.phase, args.fetch)
