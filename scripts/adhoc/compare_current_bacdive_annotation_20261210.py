"""Compare a frozen compiler cohort with explicit annotations in named official BacDive pages.

Reads local HTML and frozen BacDive JSON, emits a private source-role comparison.
A current annotation can qualify a citation lead without changing the frozen DOI field.
2026-12-10, follow-up to #775.
"""

import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import ref_key, references
from lxml import html
from prepare_bacdive_citation_20261208 import encoded
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

COHORT = "a9b9992539b24a9d65004dc7ea683941ebf3e8cccf6e04f1a0a17dc1533858b5"
COMPILER = "10.1128/msphere.00237-17"
COLUMNS = {"gram": "Gram stain", "shape": "Cell shape", "motility": "Motility"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def norm(text):
    return " ".join(text.split())


def value_at(record, pointer, index):
    parts = pointer.split("/")
    require(parts[:2] == ["", str(index)], "Source pointer on a different BacDive record")
    current = record
    for p in parts[2:]:
        k = p.replace("~1", "/").replace("~0", "~")
        current = current[int(k)] if isinstance(current, list) else current[k]
    return current


def ids(cell):
    return sorted(
        {k for v in (cell if isinstance(cell, list) else [cell]) if (k := ref_key(v)) is not None}
    )


def anchors(node):
    return [(a, a.attrib["href"]) for a in node.xpath(".//a[@href]")]


def page_item(page, number):
    matches = page.xpath("//*[@id=$key]/ancestor::tr[1]", key="ref" + number)
    require(len(matches) == 1, "Expected a unique current reference item")
    return matches[0]


def citation_links(node):
    dois, pmids = set(), set()
    for _, href in anchors(node):
        if match := re.fullmatch(r"https?://(?:dx\.)?doi\.org/(10\.[0-9]{4,9}/\S+)", href, re.I):
            dois.add(match[1].lower())
        if match := re.fullmatch(
            r"https?://(?:www\.ncbi\.nlm\.nih\.gov/pubmed/|pubmed\.ncbi\.nlm\.nih\.gov/)([1-9][0-9]*)/?",
            href,
            re.I,
        ):
            pmids.add(match[1])
    return dict(dois=sorted(dois), pmids=sorted(pmids))


def page_chain(page, bid, number):
    compiler = page_item(page, number)
    source = citation_links(compiler)
    require(
        source["dois"] == [COMPILER], "Current numbered reference does not identify the compilation"
    )
    matches = []
    for a, href in anchors(compiler):
        match = re.fullmatch(rf"/strain/{bid}#ref([1-9][0-9]*)", href)
        if (
            match
            and norm(a.text_content()) == "#" + match[1]
            and norm(a.xpath("string(preceding-sibling::text()[1])")).casefold()
            == "originally annotated from"
        ):
            target = page_item(page, match[1])
            matches.append(dict(reference_id=match[1], **citation_links(target)))
    return {"compiler": source, "originally_annotated_from": matches}


def field_rows(page, bid, number, family):
    name = COLUMNS[family]
    values = []
    for table in page.xpath("//table[thead/tr]"):
        headings = table.xpath("preceding::h3[1]")
        if not headings or norm(headings[0].text_content()) != "Cell morphology":
            continue
        columns = [norm(n.text_content()) for n in table.xpath("thead/tr/th")]
        if columns.count(name) != 1 or columns.count("@ref") != 1:
            continue
        for row in table.xpath("tbody/tr|tr[td]"):
            cells = row.xpath("td")
            if len(cells) != len(columns):
                continue
            refs = [href for _, href in anchors(cells[columns.index("@ref")])]
            if f"/strain/{bid}#ref{number}" not in refs:
                continue
            cell = cells[columns.index(name)]
            text = norm(cell.text_content())
            icons = cell.xpath(".//i[@alt]/@alt")
            value = text or (icons[0] if len(icons) == 1 else None)
            if value:
                values.append(value)
    return values


def raw_id_entries(record, number):
    return [
        ("/".join(map(str, path)), v)
        for path, v in references(record).items()
        if ref_key(v.get("@id")) == number
    ]


def compare(original, record, page):
    idx = original["raw_record_index"]
    bid = record["General"]["BacDive-ID"]
    findings = []
    for ptr in original["field_pointers"]:
        parent = ptr.rsplit("/", 1)[0]
        raw_field = value_at(record, ptr, idx)
        owner = value_at(record, parent, idx)
        for number in ids(owner["@ref"]):
            own = raw_id_entries(record, number)
            if (
                len(own) != 1
                or str(own[0][1].get("doi/url", ""))
                .strip()
                .lower()
                .removeprefix("https://doi.org/")
                != COMPILER
            ):
                continue
            crossrefs = ids(own[0][1].get("ID_cross_reference"))
            chain = page_chain(page, bid, number)
            values = field_rows(page, bid, number, original["family"])
            links = []
            for annotation in chain["originally_annotated_from"]:
                old = raw_id_entries(record, annotation["reference_id"])
                links.append(dict(**annotation, archived_target_entries=old))
            same_value = bool(values) and {v.casefold() for v in values} == {
                str(raw_field).casefold()
            }
            confirmed = (
                same_value
                and len(links) == 1
                and links[0]["dois"] == [original["article_doi"]]
                and crossrefs == [links[0]["reference_id"]]
            )
            findings.append(
                dict(
                    archived_field_pointer=ptr,
                    archived_value=raw_field,
                    archived_owner_reference=number,
                    archived_compiler_entry=own[0],
                    archived_bibliography=[
                        [p, value_at(record, p, idx)] for p in original["bibliography_pointers"]
                    ],
                    current_field_values=values,
                    current_compiler=chain["compiler"],
                    current_source_items=links,
                    archived_cross_reference_ids=crossrefs,
                    current_value_agrees=same_value,
                    cross_version_named_source_chain=confirmed,
                    current_named_source_matches_dataset=any(
                        original["article_doi"] in s["dois"] for s in links
                    ),
                )
            )
    require(findings, "Archived compiler owner was not bound")
    return {
        **{
            k: original[k]
            for k in (
                "ordinal",
                "occurrence_id",
                "row_sha256",
                "family",
                "raw_record_index",
                "article_doi",
                "dataset_row",
            )
        },
        "bacdive_id": bid,
        "official_page": f"https://bacdive.dsmz.de/strain/{bid}",
        "field_comparisons": findings,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("cohort", "raw", "pages", "out"):
        parser.add_argument("--" + k, required=True, type=Path)
    parser.add_argument("--article", required=True)
    parser.add_argument(
        "--pin", action="append", required=True, help="BacDive ID=SHA256 for its local HTML file"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ordinal", type=int)
    group.add_argument("--verified-pilot", type=Path)
    a = parser.parse_args()
    source = a.cohort.read_bytes()
    require(sha(source) == COHORT, "Unexpected frozen compilation cohort")
    originals = [
        r
        for r in json.loads(source)["originals"]
        if r["article_doi"] == a.article.lower()
        and r["tier"] == "strict"
        and (a.ordinal is None or r["ordinal"] == a.ordinal)
    ]
    require(
        originals and (a.ordinal is None or len(originals) == 1),
        "Unknown or duplicate pilot original",
    )
    pins = {}
    for item in a.pin:
        match = re.fullmatch(r"([1-9][0-9]*)=([0-9a-f]{64})", item)
        require(match and int(match[1]) not in pins, "Expected one SHA per page")
        pins[int(match[1])] = match[2]
    required = {r["raw_record_index"] for r in originals}
    records = {i: r for i, r in iter_records(a.raw) if i in required}
    require(
        records.keys() == required
        and {r["General"]["BacDive-ID"] for r in records.values()} == pins.keys(),
        "Input page roster differs",
    )
    pages = {}
    for bid, expected in pins.items():
        data = (a.pages / f"{bid}.html").read_bytes()
        require(sha(data) == expected, "Current source bytes differ")
        pages[bid] = html.fromstring(
            data, parser=html.HTMLParser(encoding="utf-8", no_network=True)
        )
    rows = []
    for r in sorted(originals, key=lambda v: v["ordinal"]):
        raw = records[r["raw_record_index"]]
        bid = raw["General"]["BacDive-ID"]
        rows.append(compare(r, raw, pages[bid]) | {"current_page_sha256": pins[bid]})

    def output(subset):
        return encoded(
            dict(
                cohort_sha256=COHORT,
                raw_bacdive_sha256=RAW_SHA,
                source_scope="official HTML as retrieved, compared with frozen raw JSON",
                rows=subset,
                new_scientific_assessments=0,
            )
        )

    if a.verified_pilot:
        expected = output(rows[:1])
        with os.fdopen(
            os.open(a.verified_pilot, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as f:
            mode = os.fstat(f.fileno()).st_mode
            require(
                stat.S_ISREG(mode) and stat.S_IMODE(mode) == 0o600 and f.read() == expected,
                "Wrong saved private pilot",
            )
    data = output(rows)
    publish(a.out, data)
    print(f"{len(rows)} originals, {len(pins)} pages, {sha(data)}")


if __name__ == "__main__":
    main()
