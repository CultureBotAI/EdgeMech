"""Compare 91 release DOI keys with identifiers on retained Europe PMC MED records.

EdgeMech #1461, 2026-12-12. Input: the sealed missing-numbered-PMID projection,
six primary response collections, a case-local MED page and the registry inventory. Output:
one row per DOI with physical original counts and one row per distinct native
authority page/record witness. Run pilot then full in the same output directory.
"""

import argparse
import csv
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

from compare_release_reference_pmids_20261212 import compact, gz_text, table
from prepare_bacdive_citation_20261208 import digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

ORIGINALS = "missing-numbered-pmid-bibliography-780-20261212/originals.tsv.gz"
REGISTRY = "bacdive-99-registry-20261209/full-post525.json"
CORE = "bacdive-exception-article-access-20261210/core-members.sha256"
FIELD = "bacdive-field-med-abstracts-20261210/CORE.sha256"
RESIDUAL = "bacdive-residual-med-abstracts-20261210/CORE-PAGES.sha256"
LITERATURE = "literature-463-epmc-abstracts-20261210/SOURCES.sha256"
LITE = "bacdive-pubmed-identity-20261210/full.json.gz"
PMID_ONLY = "bacdive-pmid-only-med-identity-20261211/full.json"
LOCAL_PAGE = "long-gu-pickle-11-20261210/europe-pmc-article-record.json"
LOCAL_LOCATOR = "long-gu-pickle-11-20261210/PAPER-LOCATOR.md"
PINS = {
    ORIGINALS: "a1b1878c6ba92c308c110d9ab0214e091c99670ac17336308fc7af7d819ef922",
    REGISTRY: "b6a2f3b07300579d05affa0f207348e3997464de455248c10e7be24f62b9ce13",
    CORE: "ce01166bd50d15d9754de7f793019b407a7142f3bbfde3fc051f1c22dbe0bbd4",
    FIELD: "daa9b4cfea048c3d813b549e30668819101b1590c16cfb2a8bf4e34c32f7ab41",
    RESIDUAL: "869699710f7366d1afd8f21a9ad638dfe12039be311a6357b1e8ef89b7faea1c",
    LITERATURE: "5c200d61f7cb4c162b56d9b7362af872ea8d70d9d1fae687cec0bb8ed13bd644",
    LITE: "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da",
    PMID_ONLY: "d1eadec68862f861bb81acd46227a420d3e84f06e4ebad094f47f07af3a4f8b2",
    LOCAL_PAGE: "098f54e3ae07b72ec3d0af13d24f4ed4d9a22653f65a2881f3df8074efbbd552",
    LOCAL_LOCATOR: "366e93bcf47eae73025f5b47a58b6d058a95c5b253247ae4c35b784798b1eb63",
}
PILOT_ORDINAL = "5962979"
PILOT_DOI = "10.1007/s00284-020-01893-9"
PILOT_PAGE = "36875ded20c1441d032ecef7749abb0a484d75814daaea283e5cae53306c074a"


def checked(root, name, sha):
    data = (root / name).read_bytes()
    require(digest(data) == sha, f"Input digest differs: {name}")
    return data


def page_manifest(root, name):
    blob = checked(root, name, PINS[name])
    directory = Path(name).parent
    if name in (LITE, PMID_ONLY):
        pages = json.loads(gzip.decompress(blob) if name == LITE else blob)["pages"]
        for pg in pages:
            if name == LITE:
                yield directory / "pages" / (pg["query_sha256"] + ".json"), pg["response_sha256"]
            else:
                yield directory / "responses" / pg["file"], pg["sha256"]
        return
    for line in blob.decode().splitlines():
        sha, member = line.split(maxsplit=1)
        if name != LITERATURE or member.endswith(".response"):
            yield directory / ("europe-pmc" if name == CORE else "") / member, sha


def matches(page, targets):
    for i, record in enumerate(page["resultList"]["result"]):
        doi = record.get("doi")
        if not isinstance(doi, str) or doi.lower() not in targets or record.get("source") != "MED":
            continue
        pmid = record.get("pmid")
        if (
            not isinstance(pmid, str)
            or not re.fullmatch(r"[1-9][0-9]*", pmid)
            or record.get("id") != pmid
        ):
            continue
        yield (
            doi.lower(),
            {
                "pointer": f"/resultList/result/{i}",
                "doi_literal": doi,
                "pmid": pmid,
                "source": "MED",
                "title": record.get("title"),
                "pmcid": record.get("pmcid"),
            },
        )


def project(root, pilot):
    originals = defaultdict(list)
    with gz_text(checked(root, ORIGINALS, PINS[ORIGINALS])) as buf:
        for r in csv.DictReader(buf, delimiter="\t"):
            if r["bibliography_class"] == "nowhere" and (
                not pilot or r["ordinal"] == PILOT_ORDINAL
            ):
                require(
                    r["numbered_pair_status"] == "missing_pmid"
                    and r["same_record_items"] == r["other_record_items"] == "0",
                    "Original cohort has a native pairing",
                )
                originals[r["doi"]].append(r)
    require(
        (len(originals), sum(map(len, originals.values()))) == ((1, 1) if pilot else (91, 4965)),
        "Cohort differs",
    )
    registry = json.loads(checked(root, REGISTRY, PINS[REGISTRY]))["records"]
    pages = defaultdict(list)
    for name in [CORE] if pilot else [CORE, FIELD, RESIDUAL, LITERATURE, LITE, PMID_ONLY]:
        for path, sha in page_manifest(root, name):
            if not pilot or sha == PILOT_PAGE:
                pages[sha].append((name, str(path)))
    if not pilot:
        locator = checked(root, LOCAL_LOCATOR, PINS[LOCAL_LOCATOR])
        require(
            b"DOI 10.1099/ijsem.0.003474 and PMID 31162009" in locator,
            "Existing work locator differs",
        )
        pages[PINS[LOCAL_PAGE]].append((LOCAL_LOCATOR, LOCAL_PAGE))
    witnesses = []
    by_doi = defaultdict(set)
    for sha, locations in sorted(pages.items()):
        raw = None
        for _, path in sorted(set(locations)):
            raw = checked(root, path, sha)
        for doi, proof in matches(json.loads(raw), originals):
            by_doi[doi].add(proof["pmid"])
            witnesses.append(
                {
                    "doi": doi,
                    **proof,
                    "page_sha256": sha,
                    "source_and_page_paths": compact(sorted(set(locations))),
                }
            )
    works = []
    for doi, rows in sorted(originals.items()):
        row = rows[0]
        reg = registry[doi]
        meta = reg.get("metadata") or {}
        if reg["state"] == "resolved":
            require(meta["doi"].lower() == doi, "Literal registry DOI differs")
        works.append(
            {
                "doi": doi,
                "originals": len(rows),
                "retained_med_pmids": compact(sorted(by_doi[doi])),
                "registry_state": reg["state"],
                "registry_type": meta.get("type", ""),
                "registry_titles": compact(meta.get("titles", [])),
                **{
                    k: row[k]
                    for k in (
                        "ordinal",
                        "occurrence_id",
                        "row_sha256",
                        "numbered_item_pointer",
                        "numbered_reference_id",
                        "bacdive_id",
                    )
                },
            }
        )
    return (
        works,
        sorted(witnesses, key=lambda w: (w["doi"], w["pmid"], w["page_sha256"], w["pointer"])),
        len(pages),
    )


def run(root, out, phase):
    pilot = phase == "pilot"
    works, witnesses, page_count = project(root, True)
    require(
        len(works) == len(witnesses) == page_count == 1
        and works[0]["doi"] == PILOT_DOI
        and works[0]["numbered_item_pointer"] == "/89386/Reference/2"
        and works[0]["numbered_reference_id"] == "68070"
        and witnesses[0]["pmid"] == "31982966"
        and witnesses[0]["pointer"] == "/resultList/result/0",
        "Genuine control differs",
    )
    for name, rows in (("pilot-work.tsv", works), ("pilot-med.tsv", witnesses)):
        payload = table(rows)
        if pilot:
            save_once(out / name, payload)
        else:
            require((out / name).read_bytes() == payload, "Persisted control differs")
    if pilot:
        return
    full, proof, page_count = project(root, False)
    exact = [
        p
        for p in proof
        if all(p[k] == witnesses[0][k] for k in ("doi", "pointer", "pmid", "page_sha256"))
    ]
    require(len(exact) == 1, "Complete projection lost or duplicated the real canary")
    save_once(out / "works.tsv", table(full))
    save_once(out / "med.tsv", table(proof))
    save_once(out / "unique-pages.txt", f"{page_count}\n".encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    run(args.root, args.out, args.phase)
