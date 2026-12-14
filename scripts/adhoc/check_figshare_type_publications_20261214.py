# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Verify article identity separately from the literal DOI on matched Figshare rows.

For the December 14 EdgeMech review, read retained MED records and species
authorities. Write article identity decisions and their original source locators.
"""

import argparse
import hashlib
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

from match_figshare_collection_accessions_20261214 import deposits

ARCHIVE_REGISTRY_SHA256 = "0abcbda6ce183b95bc7c96d14a3d2c8510b26a0280dfc1d248c99f0426b392b8"
AUTHORITY_INVENTORY_SHA256 = "0b7251fcf178192392502d40edfdef8a07d6f71e8134a1cd9ffc15c6193a3674"
CANDIDATE_SHA256 = {
    # The dated full reports and their independently verified single-original controls.
    "2da0182bd55f19bb71dabca115770a99557e1d3c1c7919dd5e7b44170929134c",
    "2f688ebc21b23423c976af69ed8ee9015d864104acf6bf328535bfa9a3d8e4aa",
    "0ec998d20fe4318e3dfe0cefff8fdad8ab971659609e5b50002e040f9034134f",
    "b7b1da86f3ea8e7a34478d26dcdeca4ce2bd5275e76427bd2f4a589f55af087f",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verified_candidates(data, ordinal):
    if sha(data) not in CANDIDATE_SHA256:
        raise ValueError("Unexpected candidate report. Supply a verified pilot or full report.")
    candidates = json.loads(data)["pair_candidates"]
    if ordinal is None:
        return candidates
    selected = [dict(c, ordinals=[ordinal]) for c in candidates if ordinal in c["ordinals"]]
    if len(selected) != 1:
        raise ValueError(f"Expected one candidate for original {ordinal}")
    return selected


def pages(path):
    if path.suffix != ".zip":
        yield "", path.read_bytes()
        return
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            if member.filename.endswith(".json"):
                yield member.filename, archive.read(member)


def med_records(root, sources, wanted):
    works = defaultdict(list)
    for relative, expected in sources.items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError(f"Archive outside the source directory: {relative}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Different archived source: {path}")
        for member, data in pages(path):
            content = json.loads(data)
            if not isinstance(content, dict):
                continue
            for idx, record in enumerate(content.get("resultList", {}).get("result", [])):
                work = (record.get("doi") or "").strip().lower()
                if work not in wanted or record.get("source") != "MED":
                    continue
                pmid = str(record.get("pmid") or "")
                if not pmid or str(record["id"]) != pmid:
                    raise ValueError(f"Unverified MED PMID for {work}")
                works[work].append(
                    {
                        "source": relative,
                        "source_sha256": expected,
                        "member": member,
                        "member_sha256": sha(data),
                        "index": idx,
                        "pmid": pmid,
                        "title": record.get("title"),
                        "year": str(record.get("pubYear") or ""),
                        "pages": record.get("pageInfo") or "",
                        "journal": (record.get("journalInfo") or {})
                        .get("journal", {})
                        .get("medlineAbbreviation"),
                    }
                )
    return works


def species_records(cache, names):
    matches = defaultdict(list)
    count = 0
    if not cache.is_dir():
        raise ValueError(f"Missing species-authority directory: {cache}")
    inventory = hashlib.sha256()
    for path in sorted(cache.glob("*.json")):
        data = path.read_bytes()
        digest = sha(data)
        inventory.update(f"{digest}  {path.name}\n".encode())
        row = json.loads(data)
        count += 1
        if not isinstance(row, dict) or row.get("category") != "species":
            continue
        name = str(row.get("full_name", "")).casefold()
        if name in names:
            matches[name].append(
                {
                    "file": path.name,
                    "sha256": digest,
                    "id": row.get("id"),
                    "name": row["full_name"],
                    "doi": str(row.get("publication_doi") or "").strip().lower(),
                    "pmid": str(row.get("publication_pmid") or ""),
                    "type_names": row.get("type_strain_names") or [],
                    "molecules": row.get("molecules") or [],
                }
            )
    if inventory.hexdigest() != AUTHORITY_INVENTORY_SHA256:
        raise ValueError("Species-authority inventory differs from the verified snapshot")
    return matches, count


def check(candidates, articles, authorities):
    results = []
    for candidate in candidates:
        work = candidate["work"]
        names = authorities.get(candidate["species"].casefold(), [])
        evidence = articles.get(work, [])
        pmids = {r["pmid"] for r in evidence}
        controls = []
        for a in names:
            type_banks = {
                prefix + num for name in a["type_names"] for prefix, num in deposits(name)
            }
            shared = sorted(type_banks.intersection(candidate["banks"]))
            controls.append(
                {
                    "lpsn": a,
                    "matching_bank_ids": shared,
                    "same_accession": any(
                        isinstance(m, dict) and m.get("identifier") == candidate["accession"]
                        for m in a["molecules"]
                    ),
                    "same_doi": a["doi"] == work,
                    "same_own_pmid": pmids == {a["pmid"]},
                }
            )
        agreement = [
            a
            for a in controls
            if len({code.rstrip("0123456789") for code in a["matching_bank_ids"]}) >= 2
            and a["same_doi"]
            and a["same_own_pmid"]
        ]
        matching_coords = [
            r
            for r in evidence
            if r["year"] == candidate["year"].strip()
            and re.split(r"[-–—]", r["pages"], maxsplit=1)[0].strip()
            == candidate["first_page"].strip()
        ]
        corroborated = len(agreement) == 1
        witness = (matching_coords or evidence or [None])[0]
        results.append(
            {
                "bacdive_id": candidate["bacdive_id"],
                "dataset_row": candidate["data_row"],
                "literal_doi": candidate["literal_doi"],
                "work": work,
                "ordinals": candidate["ordinals"],
                "independently_identified_article_work": work if corroborated else "",
                "pmid": next(iter(pmids)) if len(pmids) == 1 else "",
                "lpsn_id": agreement[0]["lpsn"]["id"] if corroborated else None,
                "basis": "same species, two collection identifiers, authority DOI and same original MED PMID"
                if corroborated
                else "literal deposition only pending separate work identification",
                "year_and_first_page_match": bool(matching_coords),
                "med_witness": witness,
                "distinct_med_pmids": sorted(pmids),
                "species_authorities": controls,
            }
        )
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("candidates", "evidence", "archives", "authority", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--ordinal", type=int, help="Select one original from a verified report")
    args = p.parse_args()
    raw = args.candidates.read_bytes()
    candidates = verified_candidates(raw, args.ordinal)
    registry = args.archives.read_bytes()
    if sha(registry) != ARCHIVE_REGISTRY_SHA256:
        raise ValueError("Unexpected archive registry")
    articles = med_records(args.evidence, json.loads(registry), {r["work"] for r in candidates})
    names, count = species_records(args.authority, {r["species"].casefold() for r in candidates})
    decisions = check(candidates, articles, names)
    good = [d for d in decisions if d["independently_identified_article_work"]]
    report = {
        "candidate_sha256": sha(raw),
        "archive_registry_sha256": sha(registry),
        "species_cache_files_examined": count,
        "authority_inventory_sha256": AUTHORITY_INVENTORY_SHA256,
        "selected_ordinal": args.ordinal,
        "deposited_rows": len(decisions),
        "corroborated_rows": len(good),
        "corroborated_works": len({r["work"] for r in good}),
        "corroborated_originals": len({o for r in good for o in r["ordinals"]}),
        "coordinate_matches": sum(bool(d["year_and_first_page_match"]) for d in decisions),
        "decisions": decisions,
    }
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
