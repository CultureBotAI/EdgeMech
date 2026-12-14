"""Compare resident PDF links and printed bibliography titles against native unresolved PMIDs.

Inputs are a catalogue and object store, native position TSV and pinned DuckDB, and retained
PubMed title metadata. Output is a JSON report of page-level leads. EdgeMech, 2026-12-14.
"""

import argparse
import csv
import io
import json
import re
import subprocess
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_resident_jats_to_native_pmids import frozen_positions, verify_positions
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

HEADING = re.compile(
    r"^[ \t]*(?:\d+[. \t]+)?(?:references(?: cited)?|literature cited|bibliography)[ \t]*[:.]?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


def normalize(text):
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    return " ".join(words)


def title_index(positions, bibliography):
    titles = defaultdict(set)
    for uid, pointers in positions.items():
        source = bibliography[uid]
        require(set(pointers) <= set(source["items"]), "Title source differs from native pointers")
        for key in ("title", "vernaculartitle"):
            title = normalize(source["pubmed"].get(key) or "")
            if len(title.split()) >= 5:
                titles[title].add(uid)
    return titles


def uri_identifier(value):
    try:
        url = urlsplit(value)
        host = (url.hostname or "").lower()
    except ValueError:
        return None, None
    if url.scheme.lower() not in {"http", "https"}:
        return None, None
    path = url.path.strip("/")
    if host == "pubmed.ncbi.nlm.nih.gov" and re.fullmatch(r"[1-9]\d*", path):
        return "pmid", path
    if host in {"www.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov"}:
        match = re.fullmatch(r"pubmed/([1-9]\d*)", path, re.IGNORECASE)
        if match:
            return "pmid", match.group(1)
    if host in {"doi.org", "dx.doi.org"} and re.fullmatch(r"10\.\d{4,9}/\S+", path, re.IGNORECASE):
        return "doi", path
    return None, None


def inspect_pages(annotation_output, text_output, pmids, titles, control_pmid):
    counts = Counter()
    hits = []
    control = []
    for line in annotation_output.splitlines():
        parts = line.split(None, 2)
        if len(parts) != 3 or not parts[0].isdecimal() or parts[1] != "Annotation":
            continue
        page, uri = int(parts[0]), parts[2]
        counts["uri_annotations"] += 1
        kind, value = uri_identifier(uri)
        if kind == "doi":
            counts["direct_doi_links"] += 1
        elif kind == "pmid":
            counts["direct_pubmed_links"] += 1
            if value in pmids:
                hits.append(dict(pmid=value, page=page, match="explicit PubMed URI"))
            if value == control_pmid:
                control.append([page, uri])
    reached = False
    for page, content in enumerate(text_output.split("\f"), 1):
        if not reached:
            heading = HEADING.search(content)
            if not heading:
                continue
            reached = True
            counts["recognized_reference_heading"] = 1
            content = content[heading.end() :]
        page_text = " " + normalize(content) + " "
        for title, owners in titles.items():
            if " " + title + " " in page_text:
                hits.extend(
                    dict(pmid=p, page=page, match="exact title after reference heading")
                    for p in sorted(owners)
                )
    return dict(summary=counts, hits=hits, control=control)


def checked_objects(catalogue, library, selected):
    objects = defaultdict(list)
    sizes = {}
    for key, rec in catalogue.items():
        if (
            rec["kind"] not in {"pdf", "fulltext"}
            or rec["media_type"].split(";")[0].strip().lower() != "application/pdf"
        ):
            continue
        obj = rec["object_sha256"]
        if selected is not None and obj != selected:
            continue
        require(
            all(re.fullmatch(r"[0-9a-f]{64}", s) for s in (key, obj)), "Invalid catalogue digest"
        )
        verified = json.loads(checked_file(library / "records" / (key + ".json"), key))
        require(encoded(verified) == encoded(rec), "Catalogue differs from canonical record")
        size = rec["size_bytes"]
        require(
            type(size) is int and size > 0 and sizes.setdefault(obj, size) == size,
            "Inconsistent object size",
        )
        objects[obj].append(key)
    require(objects, "No matching catalogued PDF")
    for obj, keys in sorted(objects.items()):
        raw = checked_file(library / "objects/sha256" / obj[:2] / obj, obj)
        require(len(raw) == sizes[obj], "PDF size differs from canonical record")
        yield obj, sorted(keys), raw


def run_poppler(command, raw):
    return subprocess.run(command, input=raw, capture_output=True, check=True).stdout.decode(
        "utf-8"
    )


def object_digest(value):
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("Expected a 64-character lowercase SHA-256")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalogue", "library", "positions", "native-database", "coordinates", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--database-sha256", required=True)
    parser.add_argument("--catalogue-sha256", required=True, type=object_digest)
    parser.add_argument("--object", type=object_digest, help="Limit PDF objects to this SHA-256")
    parser.add_argument("--control-pmid", help="Report all explicit PubMed links for this control")
    args = parser.parse_args()
    data = {"catalogue": checked_file(args.catalogue, args.catalogue_sha256)}
    data.update({name: getattr(args, name).read_bytes() for name in ("positions", "coordinates")})
    rows = list(csv.DictReader(io.StringIO(data["positions"].decode()), delimiter="\t"))
    verify_positions(rows, frozen_positions(args.native_database, args.database_sha256))
    require(rows, "Empty native target population")
    positions = defaultdict(list)
    for r in rows:
        positions[r["pmid"]].append(r["item_pointer"])
    titles = title_index(positions, json.loads(data["coordinates"])["by_pmid"])
    objects = []
    totals = Counter()
    for obj, keys, raw in checked_objects(json.loads(data["catalogue"]), args.library, args.object):
        summary = inspect_pages(
            run_poppler(["pdfinfo", "-url", "-"], raw),
            run_poppler(["pdftotext", "-raw", "-", "-"], raw),
            positions,
            titles,
            args.control_pmid,
        )
        totals.update(summary["summary"])
        objects.append(dict(object=obj, records=keys, **summary))
    hits = [(o["object"], h) for o in objects for h in o["hits"]]
    output = dict(
        inputs={name: digest(value) for name, value in data.items()},
        native_database_sha256=args.database_sha256,
        selected_object=args.object,
        control_pmid=args.control_pmid,
        target_pmids=len(positions),
        target_positions=len(rows),
        objects=len(objects),
        catalogue_records=sum(len(o["records"]) for o in objects),
        summary=totals,
        hits=hits,
        target_pointers={p: sorted(positions[p]) for p in sorted({h["pmid"] for _, h in hits})},
        objects_read=objects,
    )
    publish(args.output, encoded(output), allow_identical=True)


if __name__ == "__main__":
    main()
