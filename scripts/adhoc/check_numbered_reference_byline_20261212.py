"""Compare all uses of the QM202 numbered byline with retained MED and local bibliographies.

EdgeMech #321, 2026-12-12. Inputs are the frozen BacDive array and local
checksummed Europe PMC response pages. Output is one bibliographic evidence
row per DOI plus any numbered items without a usable DOI. Pilot before full.
"""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from edge_recanary_20261113.source_extract import array_records
from prepare_bacdive_citation_20261208 import RAW_SHA, digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

BYLINE = "Jieni Wang, Qinzhi Su, Xue Zhang, Chenyi Li, Shiqi Luo, Xin Zhou, Hao Zheng"
ORDERED_NAMES = [name.casefold().split() for name in BYLINE.split(", ")]
QM_DOI = "10.1099/ijsem.0.003723"
REVERSE_DOI = "10.1099/ijsem.0.003731"
MATCHES = {"full_ordered_name_match", "ordered_surnames_initials_match"}
PILOT = (
    "qm202-release-abstract-779-20261212/pilot.tsv",
    "90e7ef878dbc2994c33812b0b3f4cf8bc95ab13037450898ee55a58089074ed4",
)
QM_RESPONSE = "b488a6f622fb151c47239fb3e1894337f5aa75bc8093bee27d1037d63774d060"
MANIFESTS = (
    (
        "bacdive-field-med-abstracts-20261210/CORE.sha256",
        "daa9b4cfea048c3d813b549e30668819101b1590c16cfb2a8bf4e34c32f7ab41",
    ),
    (
        "compiler-med-abstract-access-20261210/CORE.sha256",
        "480cd102e8204da5430c1b596c4db5c4ebd3bf3c6351332a909d7f57d5eb42fd",
    ),
    (
        "bacdive-residual-med-abstracts-20261210/CORE-PAGES.sha256",
        "869699710f7366d1afd8f21a9ad638dfe12039be311a6357b1e8ef89b7faea1c",
    ),
    (
        "literature-463-epmc-abstracts-20261210/SOURCES.sha256",
        "5c200d61f7cb4c162b56d9b7362af872ea8d70d9d1fae687cec0bb8ed13bd644",
    ),
)


def checked(path, pin):
    raw = path.read_bytes()
    require(digest(raw) == pin, f"Digest differs: {path}")
    return raw


@contextmanager
def verified_native_archive(source, pin):
    """Use the exact bytes digested here for all subsequent native passes."""
    with TemporaryDirectory(prefix="edgemech-byline-") as folder:
        snapshot = Path(folder) / "native.json"
        checksum = hashlib.sha256()
        with source.open("rb") as original, snapshot.open("xb") as target:
            while chunk := original.read(1024 * 1024):
                checksum.update(chunk)
                target.write(chunk)
        require(checksum.hexdigest() == pin, "Native release differs")
        snapshot.chmod(0o400)
        yield snapshot


def doi_key(value):
    if not isinstance(value, str):
        return None
    key = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", value.strip().lower())
    return key if re.fullmatch(r"10\.[0-9]{4,9}/[^\s|]+", key) else None


def objects(value, parent):
    if isinstance(value, dict):
        yield parent, value
    elif isinstance(value, list):
        for i, entry in enumerate(value):
            require(isinstance(entry, dict), f"Expected an item at {parent}/{i}")
            yield f"{parent}/{i}", entry
    else:
        require(value is None, f"Unexpected container at {parent}")


def native_items(records, pilot, work_filter=None):
    numbered, bibliographies = defaultdict(list), {}
    counts = {"records": 0, "numbered_items": 0, "numbered_with_author_text": 0}
    case, position = (90241, 4) if work_filter is None else (91554, 3)
    for i, record in enumerate(records):
        if pilot and i != case:
            continue
        record_ptr = f"/{i}"
        counts["records"] += 1
        for ptr, ref in objects(record.get("Reference"), record_ptr + "/Reference"):
            counts["numbered_items"] += 1
            counts["numbered_with_author_text"] += isinstance(ref.get("authors"), str) and bool(
                ref["authors"].strip()
            )
            selected = (
                ref.get("authors") == BYLINE
                if work_filter is None
                else doi_key(ref.get("doi/url")) in work_filter
            )
            if not selected or (pilot and ptr != f"/{case}/Reference/{position}"):
                continue
            item = {
                "pointer": ptr,
                "record": record_ptr,
                "bacdive_id": record["General"]["BacDive-ID"],
                "number": ref.get("@id"),
                "doi_raw": ref.get("doi/url"),
                "pmid_raw": ref.get("pubmed"),
                "authors": ref.get("authors"),
                "title": ref.get("title"),
            }
            numbered[doi_key(item["doi_raw"])].append(item)
            if record_ptr not in bibliographies:
                entries = (record.get("External links") or {}).get("literature")
                bibliographies[record_ptr] = [
                    {
                        "pointer": p,
                        "doi_raw": a.get("DOI"),
                        "pmid_raw": a.get("Pubmed-ID"),
                        "authors": a.get("authors"),
                        "title": a.get("title"),
                    }
                    for p, a in objects(entries, record_ptr + "/External links/literature")
                ]
        if pilot:
            break
    return numbered, bibliographies, counts


def med_items(root, targets, pilot):
    results = defaultdict(list)
    reverse = defaultdict(list)
    pages, works, pairs = set(), set(), set()
    total = 0
    for name, pin in MANIFESTS:
        for line in checked(root / name, pin).decode().splitlines():
            sha, member = line.split("  ", 1)
            if not (member.startswith("responses/") or member.endswith(".response")) or (
                pilot and sha != QM_RESPONSE
            ):
                continue
            rel = Path(name).parent / member
            raw = checked(root / rel, sha)
            pages.add(sha)
            page = json.loads(raw)
            require(
                page.get("request", {}).get("resultType", "").lower() == "core",
                "Expected retained CORE response",
            )
            for i, item in enumerate(page["resultList"]["result"]):
                doi = doi_key(item.get("doi"))
                pmid = item.get("pmid")
                if not doi or item.get("source") != "MED" or not pmid or pmid != item.get("id"):
                    continue
                total += 1
                works.add(doi)
                pairs.add((doi, pmid))
                authors = (item.get("authorList") or {}).get("author", [])
                art = {
                    "manifest": name,
                    "page": str(rel),
                    "page_sha256": sha,
                    "pointer": f"/resultList/result/{i}",
                    "doi_raw": item["doi"],
                    "pmid": pmid,
                    "authors": item.get("authorString"),
                    "names": [
                        {
                            k: a[k]
                            for k in ("firstName", "lastName", "initials", "collectiveName")
                            if k in a
                        }
                        for a in authors
                    ],
                }
                if doi in targets:
                    results[doi].append(art)
                comparison = med_agreement(art)
                if comparison in MATCHES:
                    reverse[doi].append({**art, "qm_byline_comparison": comparison})
    return (
        results,
        reverse,
        {
            "distinct_pages": len(pages),
            "med_doi_pmid_rows": total,
            "distinct_works": len(works),
            "distinct_pairs": len(pairs),
        },
    )


def display(value):
    return " ".join((value or "").casefold().strip().removesuffix(".").split())


def native_agreement(value):
    if not display(value):
        return "missing_byline"
    if display(value) == display(BYLINE):
        return "full_ordered_name_match"
    initials = ", ".join(f"{surname} {given[0]}" for given, surname in ORDERED_NAMES)
    return (
        "ordered_surnames_initials_match"
        if display(value) == display(initials)
        else "different_display"
    )


def structured_agreement(people):
    if not people:
        return "missing_byline"
    if len(people) != len(ORDERED_NAMES):
        return "different_structured_names"
    incomplete = abbreviated = False
    for person, (given, surname) in zip(people, ORDERED_NAMES, strict=True):
        first = display(person.get("firstName"))
        last = display(person.get("lastName"))
        initials = display(person.get("initials"))
        if (
            person.get("collectiveName")
            or (last and last != surname)
            or (first and first not in (given, given[0]))
            or (initials and initials != given[0])
        ):
            return "different_structured_names"
        if not last or not (first or initials):
            incomplete = True
        if first != given:
            abbreviated = True
    if incomplete:
        return "incomplete_structured_names"
    return "ordered_surnames_initials_match" if abbreviated else "full_ordered_name_match"


def med_agreement(article):
    displayed = native_agreement(article["authors"])
    structured = structured_agreement(article["names"])
    if displayed == "missing_byline":
        return structured
    if structured in {"missing_byline", "incomplete_structured_names"}:
        return displayed
    if (structured in MATCHES) != (displayed in MATCHES):
        return "conflicting_structured_and_displayed_byline"
    if "full_ordered_name_match" in (structured, displayed):
        return "full_ordered_name_match"
    return displayed


def work_row(doi, items, bibliographies, articles):
    pmids = {a["pmid"] for a in articles}
    for article in articles:
        article["numbered_comparison"] = med_agreement(article)
    bib = []
    for record in sorted({r["record"] for r in items}):
        for entry in bibliographies[record]:
            raw = entry["doi_raw"]
            pmid = str(entry["pmid_raw"]) if entry["pmid_raw"] else ""
            same_pmid = pmid in pmids
            if doi and doi_key(raw) == doi:
                role = (
                    "doi_with_conflicting_pmid" if pmid and pmids and not same_pmid else "same_doi"
                )
            elif same_pmid and not raw:
                role = "same_verified_pmid_only"
            elif same_pmid:
                role = "pmid_with_conflicting_or_unparsed_doi"
            else:
                continue
            compatible = [
                a
                for a in articles
                if role in {"same_doi", "same_verified_pmid_only"}
                and (not pmid or a["pmid"] == pmid)
            ]
            same_display = [
                a
                for a in compatible
                if a["authors"]
                and entry["authors"]
                and display(a["authors"]) == display(entry["authors"])
            ]
            bib.append(
                {
                    **entry,
                    "record": record,
                    "identity_basis": role,
                    "numbered_comparison": native_agreement(entry["authors"]),
                    "matches_med_display": bool(same_display)
                    if entry["authors"] and any(a["authors"] for a in compatible)
                    else None,
                }
            )
    admitted = [x for x in bib if x["identity_basis"] in {"same_doi", "same_verified_pmid_only"}]
    return {
        "doi": doi or "",
        "numbered_items": len(items),
        "native_records": len({x["record"] for x in items}),
        "med_pmids": "|".join(sorted(pmids)),
        "med_comparison": "|".join(sorted({a["numbered_comparison"] for a in articles}))
        or "no_matching_med_article",
        "bibliography_items": len(admitted),
        "bibliography_comparison": "|".join(sorted({x["numbered_comparison"] for x in admitted}))
        or "no_same_record_item",
        "numbered_evidence": items,
        "med_evidence": articles,
        "bibliography_evidence": bib,
    }


def encode(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                if isinstance(v, list)
                else v
                for k, v in row.items()
            }
        )
    return out.getvalue().encode()


def check_reverse_pilot(rows):
    require(len(rows) == 1 and rows[0]["med_doi"] == REVERSE_DOI, "Reverse pilot work differs")
    row = rows[0]
    (article,) = row["retained_med_evidence"]
    (ref,) = row["native_numbered_items"]
    (bib,) = row["same_record_bibliography"]
    require(
        article["page_sha256"] == QM_RESPONSE
        and article["pointer"] == "/resultList/result/52"
        and article["pmid"] == "31560340"
        and doi_key(article["doi_raw"]) == REVERSE_DOI
        and article["qm_byline_comparison"] == "full_ordered_name_match"
        and ref["pointer"] == "/91554/Reference/3"
        and ref["number"] == 69503
        and doi_key(ref["doi_raw"]) == REVERSE_DOI
        and bib["pointer"] == "/91554/External links/literature/0"
        and doi_key(bib["doi_raw"]) == REVERSE_DOI
        and str(bib["pmid_raw"]) == article["pmid"]
        and bib["identity_basis"] == "same_doi"
        and bib["matches_med_display"] is True,
        "Reverse pilot evidence differs",
    )


def run(root, path, pilot):
    numbered, bib, native_scope = native_items(array_records(path), pilot)
    med, reverse, med_scope = med_items(root, numbered, pilot)
    rows = [
        work_row(doi, numbered[doi], bib, med.get(doi, []))
        for doi in sorted(numbered, key=lambda d: d or "")
    ]
    if pilot:
        (control,) = csv.DictReader(
            io.StringIO(checked(root / PILOT[0], PILOT[1]).decode()), delimiter="\t"
        )
        (row,) = rows
        (entry,) = row["numbered_evidence"]
        (article,) = row["med_evidence"]
        (citation,) = row["bibliography_evidence"]
        require(
            control["ordinal"] == "5984729"
            and row["doi"] == control["reference_doi"] == QM_DOI
            and entry["pointer"] == control["numbered_item_pointer"]
            and str(entry["number"]) == control["reference_id"]
            and article["pmid"] == "31535968"
            and citation["matches_med_display"]
            and article["numbered_comparison"] == "different_display",
            "QM202 pilot evidence differs",
        )
    other_refs, other_bib, _ = native_items(array_records(path), pilot, set(reverse))
    reverse_rows = []
    for doi, articles in sorted(reverse.items()):
        native = other_refs.get(doi, [])
        linked = work_row(doi, native, other_bib, [dict(a) for a in articles])
        related = []
        for entry in linked["bibliography_evidence"]:
            entry = dict(entry)
            entry["qm_byline_comparison"] = entry.pop("numbered_comparison")
            related.append(entry)
        reverse_rows.append(
            {
                "med_doi": doi,
                "retained_med_evidence": articles,
                "native_numbered_items": native,
                "same_record_bibliography": related,
            }
        )
    reverse_json = (json.dumps(reverse_rows, ensure_ascii=False, indent=2) + "\n").encode()
    if pilot:
        check_reverse_pilot(reverse_rows)
        return {"pilot.tsv": encode(rows), "pilot-reverse.json": reverse_json}
    return {
        "works.tsv": encode(rows),
        "reverse-matches.json": reverse_json,
        "scope.json": (
            json.dumps({"native": native_scope, "med": med_scope}, indent=2) + "\n"
        ).encode(),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for key in ("root", "raw", "out"):
        cli.add_argument("--" + key, type=Path, required=True)
    args = cli.parse_args()
    with verified_native_archive(args.raw, RAW_SHA) as snapshot:
        pilot = run(args.root, snapshot, True)
        if args.phase == "pilot":
            for name, content in pilot.items():
                save_once(args.out / name, content)
            return
        for name, content in pilot.items():
            require((args.out / name).read_bytes() == content, f"Saved pilot differs: {name}")
        full = run(args.root, snapshot, False)
        (control,) = json.loads(pilot["pilot-reverse.json"])
        (work,) = (
            r
            for r in json.loads(full["reverse-matches.json"])
            if r["med_doi"] == control["med_doi"]
        )
        for field in ("retained_med_evidence", "native_numbered_items", "same_record_bibliography"):
            require(
                all(item in work[field] for item in control[field]),
                f"Full result lost control: {field}",
            )
        for name, content in full.items():
            save_once(args.out / name, content)


if __name__ == "__main__":
    main()
