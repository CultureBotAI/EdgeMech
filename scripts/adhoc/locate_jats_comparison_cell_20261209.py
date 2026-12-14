"""Locate one named organism's comparison-table cell in a retained JATS paper.

EdgeMech #220, 2026-12-09. Read one SHA-bound article and its cited comparison
reference. Print a source locator for coordinator use, without adjudicating an edge.
"""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def plain(element):
    return " ".join("".join(element.itertext()).split())


def single(items, name):
    if len(items) != 1:
        raise ValueError(f"Expected one {name}, found {len(items)}")
    return items[0]


def locate(raw, sha, paper_doi, table_id, column, row_label, cited_doi):
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("Article SHA-256 differs")
    root = ET.fromstring(raw)
    doi = single(root.findall("./front/article-meta/article-id[@pub-id-type='doi']"), "article DOI")
    if plain(doi).casefold() != paper_doi.casefold():
        raise ValueError("Focal article DOI differs")
    tables = [t for t in root.findall("./body//table-wrap") if t.get("id") == table_id]
    table = single(tables, "body table")
    data = single(table.findall("./table"), "JATS table body")
    head = single(data.findall("./thead/tr"), "header row")
    headers = list(head)
    if not headers or any(c.tag != "th" for c in headers):
        raise ValueError("Unrecognized table header")
    if any(c.get("colspan", "1") != "1" or c.get("rowspan", "1") != "1" for c in headers):
        raise ValueError("Merged header cells require manual alignment")
    index = single([i for i, c in enumerate(headers) if plain(c) == column], "named column")
    matches = []
    for row in data.findall("./tbody/tr"):
        cells = list(row)
        if any(c.get("rowspan", "1") != "1" for c in cells):
            raise ValueError("Merged table cells across rows require manual alignment")
        widths = [int(c.get("colspan", "1")) for c in cells]
        if (sum(widths) != len(headers) or any(width < 1 for width in widths)
                or any(c.tag not in {"td", "th"} for c in cells)):
            raise ValueError("Unrecognized table row")
        if plain(cells[0]) == row_label:
            end = 0
            for cell, width in zip(cells, widths):
                end += width
                if end > index:
                    if width != 1:
                        raise ValueError("Merged table cells cover the named column")
                    matches.append(cell)
                    break
    cell = plain(single(matches, "property row"))
    if not cell or len(cell.split()) > 25:
        raise ValueError("Cell is empty or exceeds the brief excerpt limit")
    references = [r for r in root.findall("./back/ref-list/ref")
                  if any(plain(p).casefold() == cited_doi.casefold()
                         for p in r.findall(".//pub-id[@pub-id-type='doi']"))]
    ref_id = single(references, "cited DOI").get("id")
    caption_refs = {rid for x in table.findall("./caption//xref[@ref-type='bibr']")
                    for rid in x.get("rid", "").split()}
    if not ref_id or ref_id not in caption_refs:
        raise ValueError("Cited reference is absent from the table caption")
    return {
        "article_sha256": sha, "article_doi": plain(doi), "table_id": table_id,
        "column_one_based": index + 1, "column_label": column, "row_label": row_label,
        "cell_text": cell, "caption_reference_id": ref_id, "caption_reference_doi": cited_doi,
        "caption_reference_scope": "table_caption_only",
        "cited_reference_attributed_to_cell": False,
        "cited_article_body_verified": False, "scientific_review_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--article", type=Path, required=True)
    for key in ("sha", "paper-doi", "table-id", "column", "row-label", "cited-doi"):
        parser.add_argument("--" + key, required=True)
    args = parser.parse_args()
    result = locate(args.article.read_bytes(), args.sha, args.paper_doi, args.table_id,
                    args.column, args.row_label, args.cited_doi)
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))
