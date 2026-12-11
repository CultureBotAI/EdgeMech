"""Reconcile retained PMID/PMCID metadata and prepare an offline PMC request plan.

2026-12-11, EdgeMech #321. Inputs are the pinned OpenAlex cohort, PubMed locator
report and response archive, MED responses, two prior PMCID maps and M1 catalog.
Output contains identifiers and source pins only. This program never fetches.
"""

import argparse
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = "1335960"
ENDPOINT = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
INPUTS = {
    "alex": ("unresolved-1083-openalex-identity-20261211/full.json", "1236c894074abde883d9ea6033fc79d2d0450f997beae01b7dc62fe2dd135d59"),
    "locators": ("residual-pmid-publication-locators-20261211/full.json", "79ff04bf0158ed6da709d673df1c6be31bcf1e15d47ab3783dc8060c963ebef3"),
    "pubmed": ("bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip", "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24"),
    "med": ("bacdive-pmid-only-med-identity-20261211/full.json", "d1eadec68862f861bb81acd46227a420d3e84f06e4ebad094f47f07af3a4f8b2"),
    "med_archive": ("bacdive-pmid-only-med-identity-20261211/epmc-lite-responses.zip", "472989d999cc8a0b8ffa4c50084589f34eff2c19b60998c3ac17583791952508"),
    "holdings": ("bacdive-pmcid-holdings-20261210/full.json.gz", "455275433b69fbd4bc075061be441dc39598363dfd0d4c09edac2a28216d376b"),
    "literature": ("literature-463-pmc-locators-20261210/full.json", "b510f484e79f6930c91eea9d8b9629690625911ea82462512d58f058ca36c06e"),
}


def decode_pages(blob, wanted):
    pages = {}
    with ZipFile(io.BytesIO(blob)) as z:
        for meta in json.loads(z.read("manifest.json"))["pages"]:
            sha = meta["sha256"]
            if sha in wanted:
                raw = z.read(meta["member"])
                require(digest(raw) == sha and len(raw) == meta["bytes"], "Archive member differs")
                pages[sha] = json.loads(raw)
    require(wanted == pages.keys(), "An expected response is absent")
    return pages


def lookup_map(holdings, literature, catalog):
    """Index other sources by exact identifier, retaining DOI/PMID/PMCID as supplied."""
    by_id = defaultdict(list)

    def add(source, anchor, pmids, pmcs, dois):
        item = dict(source=source, anchor=anchor, pmids=sorted(pmids), pmcids=sorted(pmcs), dois=sorted(dois))
        for key in set(pmids) | set(pmcs):
            by_id[key].append(item)

    for index, row in enumerate(holdings["records"]):
        for j, med in enumerate(row["archived_med_pairs"]):
            pmc = med.get("pmcid")
            add("holdings_med_pair", [index, j, med["query_sha256"]], [med["pmid"]], [pmc] if pmc else [], [row["doi"]])
        if row["pmcids"]:
            add("holdings_pmc_list", index, [], row["pmcids"], [row["doi"]])
    for i, row in enumerate(literature["rows"]):
        loc = row["pmc_pdf_locator"]
        add("literature_locator", [i, row["response_sha256"]], [row["pmid"]] if row.get("pmid") else [],
            [loc["pmcid"]] if loc and loc.get("pmcid") else [], [row["doi"]])
    for sha, record in catalog.items():
        parts = defaultdict(set)
        for value in record["identifiers"]:
            prefix, _, token = value.partition(":")
            parts[prefix.lower()].add(token)
        add("m1_stock_catalog", sha, parts["pmid"], set(parts["pmcid"]) | set(parts["pmc"]), parts["doi"])
    return by_id


def cohort(base, catalog_path, catalog_sha, pilot):
    raw = {k: checked_file(base / path, sha) for k, (path, sha) in INPUTS.items()}
    catalog = json.loads(checked_file(catalog_path, catalog_sha))
    alex = json.loads(raw["alex"])["by_pmid"]
    locators = json.loads(raw["locators"])
    require(locators["source_archive"] == INPUTS["pubmed"][1], "PubMed source archive differs")
    med = json.loads(raw["med"])["by_pmid"]
    others = lookup_map(json.loads(gzip.decompress(raw["holdings"])), json.loads(raw["literature"]), catalog)
    inputs = {k: v[1] for k, v in INPUTS.items()} | {"catalog": catalog_sha}
    require(Counter(r["status"] for r in alex.values()) == {"same_work_doi": 87, "no_doi": 994, "not_returned": 2}
            and alex.keys() == locators["by_pmid"].keys(), "Source PMID cohort differs")
    uids = [uid for uid, row in locators["by_pmid"].items()
            if (not pilot or uid == PILOT) and any(v["idtype"] == "pmc" for v in row["other_articleids"])]
    es = decode_pages(raw["pubmed"], {locators["by_pmid"][u]["source_sha256"] for u in uids})
    ep = decode_pages(raw["med_archive"], {s for u in uids for s in med[u]["med_doi_by_response_sha256"]})
    rows = {}
    for uid in sorted(uids, key=int):
        loc = locators["by_pmid"][uid]
        h = loc["source_sha256"]
        native = es[h]["result"][uid]
        ids = native["articleids"]
        (pmc,) = [v["value"] for v in ids if v["idtype"] == "pmc"]
        (compound,) = [v["value"] for v in ids if v["idtype"] == "pmcid"]
        pmc_tokens = [x.strip() for x in compound.split(";") if x.strip().startswith("pmc-id:")]
        require(re.fullmatch(r"PMC[1-9]\d*", pmc) and pmc not in rows and loc["uid"] == native["uid"] == uid
                and [v["value"] for v in ids if v["idtype"] == "pubmed"] == [uid]
                and pmc_tokens == [f"pmc-id: {pmc}"]
                and [v for v in ids if v["idtype"] in ("pmc", "pmcid")] ==
                    [v for v in loc["other_articleids"] if v["idtype"] in ("pmc", "pmcid")], "PMID/PMCID differs")
        epmc = []
        for sha, expected_doi in med[uid]["med_doi_by_response_sha256"].items():
            (i, rec), = [(i, v) for i, v in enumerate(ep[sha]["resultList"]["result"]) if v["source"] == "MED" and v["id"] == uid]
            require(rec.get("doi") == expected_doi and str(rec["pmid"]) == uid, "MED report differs")
            epmc.append(dict(sha256=sha, result_index=i, pmcid=rec.get("pmcid"), doi=expected_doi,
                             full_text_ids=rec.get("fullTextIdList", {}).get("fullTextId", [])))
        hits = others.get(uid, []) + others.get(pmc, [])
        hits = {encoded(item): item for item in hits}
        rows[pmc] = dict(pmid=uid, pmcid=pmc, pubmed_response_sha256=h,
                         pubmed_dois=[v["value"] for v in ids if v["idtype"] == "doi"],
                         europe_pmc_med=epmc, other_local_identifier_hits=[hits[k] for k in sorted(hits)],
                         openalex_status=alex[uid]["status"],
                         openalex_candidate_dois=sorted({v["doi"] for v in alex[uid]["matches"] if v["doi"]}))
    require(rows["PMC1421725"]["pmid"] == PILOT, "Local pilot identity changed")
    if not pilot:
        require(Counter(v["openalex_status"] for v in rows.values()) == {"no_doi": 59, "same_work_doi": 21},
                "Unexpected full cohort split")
    return {"inputs": inputs, "catalog_count": len(catalog), "by_pmcid": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot", "full"])
    for name in ("base", "catalog", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--catalog-sha256", required=True)
    a = p.parse_args()
    def run(pilot):
        return cohort(a.base, a.catalog, a.catalog_sha256, pilot)
    pilot = run(True)
    path = a.out / "local-pilot.json"
    if a.phase == "pilot":
        publish(path, encoded(pilot), allow_identical=True)
        return
    require(path.read_bytes() == encoded(pilot), "Missing or changed saved local pilot")
    result = run(False)
    require(result["by_pmcid"]["PMC1421725"] == pilot["by_pmcid"]["PMC1421725"], "Local pilot failed to reproduce")
    publish(a.out / "local-full.json", encoded(result), allow_identical=True)
    rows = [{k: row[k] for k in ("pmcid", "pmid", "openalex_status", "openalex_candidate_dois")}
            for row in result["by_pmcid"].values()]
    control = "PMC3828924"
    require(any(r["pmcid"] == control and r["pmid"] == "24250366" and
                r["openalex_candidate_dois"] == ["10.22037/ijpr.2011.967"] for r in rows), "External control changed")
    plan = {"endpoint": ENDPOINT, "local_full_sha256": digest(encoded(result)), "local_pilot_pmcid": "PMC1421725",
            "converter_pilot_pmcid": control, "remainder_pmcids": [row["pmcid"] for row in rows if row["pmcid"] != control],
            "rows": rows}
    publish(a.out / "pmc-converter-plan.json", encoded(plan), allow_identical=True)


if __name__ == "__main__":
    main()
