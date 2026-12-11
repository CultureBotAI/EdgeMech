"""Find existing MED identities for the frozen PMID-only inventory, 2026-12-11 (#321).

Inputs: a checked inventory, a saved stock catalogue listing and local provider
response files. Copy only original matching archive members lacking standalone paths.
Report identifiers, source positions and counts; never retrieve material.
"""

import argparse
import gzip
import io
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import require

WORKSET = "6bdb20085dac1d41e56597451589bdbd24e27739f8eb94f0545da36157286be6"
EXCEPTIONS = "1ae7b69465c191bb9dffff6b5897349ebc796f114c9873a3ae7a2d40fae4ae41"
CONTROL = "12630905"
DOI = re.compile(r"10\.[0-9]{4,9}/[^\s]+", re.I)
PAGE_GLOBS = ("*/pages/*.json", "*/responses/*.json", "*/europe-pmc/*.json",
              "*/*epmc*.json", "*/*europepmc*.json", "*/*/*.response", "*/*.response",
              "*/*/*epmc*.json", "*/*/*europepmc*.json")


def read(path, pin):
    data = path.read_bytes()
    require(digest(data) == pin, f"Digest differs for {path.name}")
    return data


def matches(data, selected):
    if b'"resultList"' not in data or not data.lstrip().startswith(b"{"):
        return None
    page = json.loads(data)
    if not (isinstance(page.get("version"), str) and isinstance(page.get("request"), dict)
            and isinstance(page.get("resultList"), dict)
            and isinstance(page["resultList"].get("result"), list)):
        return None
    rows = []
    for index, item in enumerate(page["resultList"]["result"]):
        if item.get("source") != "MED" or item.get("id") not in selected:
            continue
        pmid = item["id"]
        require(item.get("pmid", pmid) == pmid, "MED id and explicit PMID disagree")
        doi = item.get("doi")
        require(doi is None or isinstance(doi, str) and (not doi or DOI.fullmatch(doi)),
                "Unexpected DOI on a matching MED item")
        rows.append({"index": index, "pmid": pmid, "doi": doi.lower() if doi else None})
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "library", "catalog", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--catalog-sha256", required=True)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--pilot", action="store_true")
    group.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    roster = json.loads(gzip.decompress(read(root / "bacdive-pmid-only-items-20261211/full.json.gz", WORKSET)))
    pmids = {pmid for row in roster["rows"] for pmid in row["pmids"]}
    require(len(pmids) == 1478 and len(roster["rows"]) == 1827 and CONTROL in pmids,
            "PMID workset differs")
    selected = {CONTROL} if args.pilot else pmids
    verification = json.loads(read(root / "doi-full-readback-v2.json", EXCEPTIONS))
    attributed = {v["source_pmid"]: (v["attributed_doi"].lower(), v["attribution_url"])
                  for v in verification["malformed_doi_fields"]}
    for row in roster["rows"]:
        for lead in row["external_attributions"]:
            require(attributed[lead["pmid"]][0] == lead["external_doi"].lower(),
                    "Prior attribution differs")
    require(len(attributed) == 2 and attributed.keys() <= pmids, "Prior control scope differs")
    prior_leads = {k: v for k, v in attributed.items() if k in selected}
    catalog = json.loads(read(args.catalog, args.catalog_sha256))
    original_paths, matched, identifiers = {}, {}, []
    page_count = 0
    response_hashes = set()

    def inspect(data, location, path):
        nonlocal page_count
        rows = matches(data, selected)
        if rows is None:
            return
        page_count += 1
        sha = digest(data)
        response_hashes.add(sha)
        if rows and sha not in matched:
            if path is None:
                path = out / "matched-pages" / f"{sha}.json"
                save_once(path, data)
            matched[sha] = {"path": str(path), "origin": location, "rows": rows}

    paths = {p for pattern in PAGE_GLOBS for p in root.glob(pattern)
             if p.is_file() and not p.is_symlink() and p.stat().st_size <= 16 * 1024 * 1024
             and out not in p.parents
             and "pmid-only" not in p.relative_to(root).parts[0]
             and not any(t.startswith(("gate-", "gates-", "test", "pytest", "review-"))
                         for t in p.relative_to(root).parts[:-1])}
    for p in sorted(paths):
        data = p.read_bytes()
        inspect(data, str(p), p)
    for key, entry in sorted(catalog.items()):
        ids = entry["identifiers"]
        wanted = sorted(i[5:] for i in ids if i.startswith("pmid:") and i[5:] in selected)
        is_epmc = urlsplit(entry["source_url"]).hostname in {
            "www.ebi.ac.uk", "europepmc.org", "www.europepmc.org"}
        media = entry["media_type"]
        is_api = (is_epmc and entry["kind"] == "artifact"
                  and media in ("application/json", "application/zip", "application/gzip")
                  and any("europepmc" in i or "europe-pmc" in i for i in ids))
        if not wanted and not is_api:
            continue
        canonical = read(args.library / "records" / (key + ".json"), key)
        require(encoded(json.loads(canonical)) == encoded(entry), "Catalogue snapshot differs")
        obj = entry["object_sha256"]
        payload = args.library / "objects/sha256" / obj[:2] / obj
        body = read(payload, obj) if payload.is_file() else None
        if body is not None:
            require(len(body) == entry["size_bytes"], "Resident payload size differs")
        if wanted:
            identifiers.append({"pmids": wanted, "doi_ids": [i[4:] for i in ids if i.startswith("doi:")],
                                "record_sha256": key, "object_sha256": obj, "kind": entry["kind"],
                                "verified_resident_bytes": len(body) if body is not None else None})
        if not is_api or body is None:
            continue
        if media == "application/zip":
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                for name in archive.namelist():
                    if name.endswith((".json", ".response")):
                        inspect(archive.read(name), f"{payload}!{name}", None)
        elif media == "application/gzip":
            inspect(gzip.decompress(body), str(payload), None)
        else:
            inspect(body, str(payload), payload)

    per_pmid = defaultdict(set)
    for sha, page in matched.items():
        require(digest(Path(page["path"]).read_bytes()) == sha, "Saved response changed")
        for row in page["rows"]:
            per_pmid[row["pmid"]].add(row["doi"])
        original_paths[sha] = page["path"]
    result = {"workset_sha256": WORKSET, "catalog_sha256": args.catalog_sha256,
              "exceptions_sha256": EXCEPTIONS, "input_pmids": len(selected),
              "local_archive_candidate_files": len(paths), "epmc_response_locations": page_count,
              "distinct_epmc_responses": len(response_hashes), "stock_catalog_records": len(catalog),
              "distinct_epmc_responses_sha256": digest(encoded(sorted(response_hashes))),
              "med_items": {k: sorted(v, key=lambda x: x or "") for k, v in sorted(per_pmid.items())},
              "matched_pages": matched, "stock_matches": identifiers, "externally_attributed": prior_leads}
    if args.verified_pilot:
        pilot = json.loads(args.verified_pilot.read_bytes())
        require(pilot["workset_sha256"] == WORKSET and pilot["catalog_sha256"] == args.catalog_sha256
                and encoded(pilot["input_pmids"]) == encoded(1)
                and pilot["distinct_epmc_responses_sha256"] == result["distinct_epmc_responses_sha256"]
                and pilot["externally_attributed"]
                == {CONTROL: list(attributed[CONTROL])}
                and pilot["med_items"].get(CONTROL) == result["med_items"].get(CONTROL)
                and {p for p, v in matched.items() if any(r["pmid"] == CONTROL for r in v["rows"])}
                == set(pilot["matched_pages"]),
                "Previously persisted single PMID differs")
        save_once(out / "matched-response-paths.json", encoded(original_paths))
    save_once(out / ("pilot.json" if args.pilot else "full.json"), encoded(result))


if __name__ == "__main__":
    main()
