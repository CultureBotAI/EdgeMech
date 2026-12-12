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
from pathlib import Path

from edge_recanary_20261113.source_extract import array_records
from prepare_bacdive_citation_20261208 import RAW_SHA, digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

BYLINE = "Jieni Wang, Qinzhi Su, Xue Zhang, Chenyi Li, Shiqi Luo, Xin Zhou, Hao Zheng"
QM_DOI = "10.1099/ijsem.0.003723"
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
    for i, record in enumerate(records):
        if pilot and i != 90241:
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
            if not selected or (pilot and ptr != "/90241/Reference/4"):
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
                if comparison in {"full_ordered_name_match", "ordered_surnames_initials_match"}:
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
    initials = ", ".join(
        f"{surname} {given[0]}" for given, surname in (a.split() for a in BYLINE.split(", "))
    )
    return (
        "ordered_surnames_initials_match"
        if display(value) == display(initials)
        else "different_display"
    )


def med_agreement(article):
    if article["names"] and all(a.get("firstName") and a.get("lastName") for a in article["names"]):
        full = ", ".join(a["firstName"] + " " + a["lastName"] for a in article["names"])
        if display(full) == display(BYLINE):
            return "full_ordered_name_match"
    return native_agreement(article["authors"])


def work_row(doi, items, bibliographies, articles):
    pmids = {a["pmid"] for a in articles}
    for article in articles:
        article["numbered_comparison"] = med_agreement(article)
    bib = []
    for record in sorted({r["record"] for r in items}):
        for entry in bibliographies[record]:
            raw = entry["doi_raw"]
            same_pmid = str(entry["pmid_raw"]) in pmids
            if doi and doi_key(raw) == doi:
                role = "same_doi"
            elif same_pmid and not raw:
                role = "same_verified_pmid_only"
            elif same_pmid:
                role = "pmid_with_conflicting_or_unparsed_doi"
            else:
                continue
            same_display = [
                a
                for a in articles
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
                    if entry["authors"] and any(a["authors"] for a in articles)
                    else None,
                }
            )
    admitted = [x for x in bib if x["identity_basis"] != "pmid_with_conflicting_or_unparsed_doi"]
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
        return {"pilot.tsv": encode(rows)}
    other_refs, other_bib, _ = native_items(array_records(path), False, set(reverse))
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
    return {
        "works.tsv": encode(rows),
        "reverse-matches.json": (
            json.dumps(reverse_rows, ensure_ascii=False, indent=2) + "\n"
        ).encode(),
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
    with args.raw.open("rb") as file:
        require(
            hashlib.file_digest(file, "sha256").hexdigest() == RAW_SHA, "Native release differs"
        )
    pilot = run(args.root, args.raw, True)["pilot.tsv"]
    path = args.out / "pilot.tsv"
    if args.phase == "pilot":
        save_once(path, pilot)
    else:
        require(path.read_bytes() == pilot, "Saved pilot differs")
        for name, content in run(args.root, args.raw, False).items():
            save_once(args.out / name, content)


if __name__ == "__main__":
    main()
