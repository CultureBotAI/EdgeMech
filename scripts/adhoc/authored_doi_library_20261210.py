"""Measure the 167- and 191-original citation cohorts against saved library inventories.

#711 supplies checked citation items; #688 supplies concordant identifier aliases.
Inputs and outputs are private. Only existing M1 catalog files are opened.
2026-12-10.
"""

import argparse
import gzip
import json
import os
import stat
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from bacdive_occurrence_doi_identities_20261210 import DOI_CENSUS, TYPED_ROLES
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest

CASES = "authored-bacdive-citation-replay-20261210/final"
INDEX = "255496781032882de66f962c3df0b7bfe605629bb538fdd433d8101d7698dc2f"
STOCK = "3363f9c5c903654f25b5995cda7ccece184c0f15ca5b25e51e7e53edbe92b7d4"
CASES_191 = "authored-task65-citations-191-20261210/final-724"
INDEX_191 = "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de"
CSV_INDEX = "2f70b936cce43de680e5c3cffd631afeaccaa84bc05ff474f7bf023a2ea8f5bf"
STOCK_191 = "b3d760b79a3f3bc2fe3070dcd842d599d5f824d3da0939237141f0af05e29ffb"
BASELINES = {
    "m1": "8790edeb422f053fabbf9a0124cf96b2e7b9c18150bbd04c38cca6d06286254a",
    "m5": "db9f5c6e93eec32f8249bb414ce7d3347c30071d8ed779da771e8180aaabfb9d",
}
PROVIDERS = {
    "api.crossref.org": "crossref", "api.openalex.org": "openalex",
    "www.ebi.ac.uk": "europepmc", "europepmc.org": "europepmc",
    "eutils.ncbi.nlm.nih.gov": "ncbi", "pubmed.ncbi.nlm.nih.gov": "ncbi",
    "pmc.ncbi.nlm.nih.gov": "ncbi", "www.ncbi.nlm.nih.gov": "ncbi",
}


def jats_item(root):
    """Recognize the main JATS article, including PMC's single-record OAI envelope."""
    oai = "{http://www.openarchives.org/OAI/2.0/}"
    if root.tag == oai + "OAI-PMH":
        items = root.findall(f"{oai}GetRecord/{oai}record/{oai}metadata/{{*}}article")
        if len(items) != 1:
            return None
        root = items[0]
    if root.tag != "article" and not (
        root.tag.startswith("{https://jats.nlm.nih.gov/ns/") and root.tag.endswith("}article")
    ):
        return None
    meta = root.find("{*}front/{*}article-meta")
    if meta is None:
        return None
    dois = {e.text.strip().lower() for e in meta.findall("{*}article-id[@pub-id-type='doi']")
            if e.text and e.text.strip()}
    if len(dois) != 1:
        return None
    available = {"metadata"}
    if any("".join(p.itertext()).strip() for p in meta.findall("{*}abstract//{*}p")):
        available.add("abstract")
    if any("".join(p.itertext()).strip() for p in root.findall("{*}body//{*}p")):
        available.add("fulltext")
    return dois.pop(), available


def site_items(provider, data, media_type):
    """Yield only a bibliographic item's own DOI and available representations."""
    if media_type in {"text/xml", "application/xml"} and provider in {"ncbi", "europepmc"}:
        root = ET.fromstring(data)
        item = jats_item(root)
        if item:
            yield item
        for item in root.findall("./PubmedArticle") if root.tag == "PubmedArticleSet" else []:
            article = item.find("MedlineCitation/Article")
            if article is None:
                continue
            dois = {v.text.strip().lower() for v in [
                *item.findall("PubmedData/ArticleIdList/ArticleId[@IdType='doi']"),
                *article.findall("ELocationID[@EIdType='doi']"),
            ] if v.text and v.get("ValidYN") != "N"}
            if len(dois) == 1:
                abstract = any("".join(x.itertext()).strip() for x in article.findall("Abstract/AbstractText"))
                yield dois.pop(), {"metadata", "abstract"} if abstract else {"metadata"}
        return
    if media_type != "application/json":
        return
    obj = json.loads(data)
    if not isinstance(obj, dict):
        return
    if provider == "crossref" and obj.get("status") == "ok":
        message = obj.get("message", {})
        for record in message.get("items", [message]) if isinstance(message, dict) else []:
            yield record.get("DOI"), {"metadata", "abstract"} if record.get("abstract") else {"metadata"}
    elif provider == "europepmc":
        for record in obj.get("resultList", {}).get("result", []):
            if record.get("source") == "MED":
                yield record.get("doi"), {"metadata", "abstract"} if record.get("abstractText") else {"metadata"}
    elif provider == "openalex":
        for record in obj.get("results", [obj]):
            doi = record.get("doi") or ""
            if doi.startswith("https://doi.org/") and str(record.get("id")).startswith("https://openalex.org/W"):
                yield doi.removeprefix("https://doi.org/"), {"metadata"}


def case_records(directory, member, supplemental):
    """Yield actual raw records and the route that identified their owning strain."""
    case = json.loads(checked(directory / member["file"], member["report_sha256"]))
    identity_keys = ("ordinal", "row_sha256", "occurrence_id")
    if any(case[k] != member[k] for k in identity_keys):
        raise ValueError("Original differs from its enrolled case")
    direct = [r for strain in case["strains"] for r in strain["records"]]
    yield from (("release", r) for r in direct)
    if supplemental is not None:
        if direct or any(supplemental[k] != member[k] for k in identity_keys):
            raise ValueError("Historical CSV route differs from its unresolved original")
        yield from (("historical_csv", r) for r in supplemental["citation_records"])


def collect_cases(root, only, identities, cohort=167):
    by_doi = defaultdict(list)
    aliases = defaultdict(set)
    directory = root / (CASES_191 if cohort == 191 else CASES)
    supplemental = {}
    if cohort == 191:
        index = json.loads(checked(directory / "index-191.json", INDEX_191))
        csv = json.loads(checked(directory / "microbedecoder-record-citations.json", CSV_INDEX))
        supplemental = {r["ordinal"]: r for r in csv["rows"]}
    else:
        index = json.loads(checked(directory / "index-full.json", INDEX))
    selected = [r for r in index["rows"] if only is None or r["ordinal"] == only]
    if not selected:
        raise ValueError("Ordinal outside the reviewed cohort")
    for member in selected:
        for route, record in case_records(directory, member, supplemental.get(member["ordinal"])):
            for ref in record["doi_occurrences"]:
                identity = ref.get("identity", {})
                doi = identity.get("acquisition_doi")
                if not doi:
                    continue
                if ref["role"] not in TYPED_ROLES:
                    raise ValueError("Acquisition outside a typed citation item")
                mention = {"ordinal": member["ordinal"], "role": ref["role"],
                           "raw_key": ref["normalized_doi"], "pointer": ref["pointer"],
                           "identity_basis": identity["basis"]}
                if cohort == 191:
                    mention["record_route"] = route
                by_doi[doi].append(mention)
                aliases["doi:" + doi].add(doi)
                if identity["basis"] == "external_citation_identity_only":
                    aliases["pmid:" + identity["indexed_pmid"]].add(doi)
    for doi in by_doi:
        for pair in identities.get(doi, {}).get("pairs", []):
            if pair["status"] == "DOI_MATCH" and pair["indexed_doi"] == doi:
                aliases["pmid:" + pair["raw_pmid"]].add(doi)
                if pair["indexed_pmcid"]:
                    aliases["pmcid:" + pair["indexed_pmcid"].lower()].add(doi)
    if any(len(v) != 1 for v in aliases.values()):
        raise ValueError("One catalog alias points to multiple acquisition keys")
    return by_doi, aliases, len(selected)


def current_matches(stock, library, by_doi, aliases):
    matches = defaultdict(list)
    for key, record in stock.items():
        direct = defaultdict(list)
        for identifier in record["identifiers"]:
            for doi in aliases.get(identifier.lower(), ()):
                direct[doi].append(identifier.lower())
        kind = record["kind"]
        provider = PROVIDERS.get(urlsplit(record["source_url"]).hostname)
        inspect = kind in {"artifact", "fulltext"} and provider and record["media_type"] in {
            "application/json", "application/xml", "text/xml"}
        if not direct and not inspect:
            continue
        if len(direct) > 1:
            raise ValueError("Catalog record combines conflicting acquisition identifiers")
        if json.loads(checked(library / "records" / (key + ".json"), key)) != record:
            raise ValueError("Stock catalog and canonical record differ")
        sha = record["object_sha256"]
        path = library / "objects" / "sha256" / sha[:2] / sha
        data = checked(path, sha) if path.is_file() else None
        if data is not None and (not data or len(data) != record["size_bytes"]):
            raise ValueError("Local object size differs from canonical record")
        representations = defaultdict(set)
        for doi in direct:
            if data is not None:
                representations[doi].add(kind)
        if inspect and data is not None:
            for value, available in site_items(provider, data, record["media_type"]):
                doi = value.strip().lower() if isinstance(value, str) else None
                if kind == "fulltext" and direct and doi and doi not in direct:
                    raise ValueError("Full-text catalog identity differs from the article's own DOI")
                if doi in by_doi:
                    representations[doi].update(available)
        for doi in direct.keys() | representations.keys():
            matches[doi].append({"record_sha256": key, "object_sha256": sha,
                                 "size_bytes": record["size_bytes"], "catalog_kind": kind,
                                 "matching_ids": sorted(direct[doi]),
                                 "representations": sorted(representations[doi]),
                                 "bytes_verified": data is not None})
    return matches


def baseline(root, host, by_doi):
    path = root / "long-gu-pickle-11-20261210" / f"{host}-availability-full.json"
    previous = json.loads(checked(path, BASELINES[host]))
    matches = defaultdict(list)
    for record in previous["objects"]:
        for doi in set(record["matching_dois"]).intersection(by_doi):
            matches[doi].append({k: record[k] for k in ("record_sha256", "kind", "state")})
    return matches


def level(forms, matched):
    for kind in ("pdf", "fulltext", "abstract", "metadata", "supplement", "artifact"):
        if kind in forms:
            return kind
    return "catalog_only" if matched else "no_match"


def dated_counts(keys, hosts):
    levels, kinds = Counter(), Counter()
    for key in keys.values():
        if not key["in_dated_literal_roster"]:
            levels["outside_roster"] += 1
            continue
        records = [v for host in hosts for v in key["dated_records"][host]]
        forms = {v["kind"] for v in records if v["state"] == "verified_local_bytes"}
        levels[level(forms, records)] += 1
        kinds.update(forms)
    return {"highest": dict(levels), "overlapping": dict(kinds)}


def original_levels(keys, selected):
    by_original = defaultdict(set)
    for row in keys.values():
        for ordinal in {mention["ordinal"] for mention in row["citations"]}:
            by_original[ordinal].add(row["m1_highest"])
    counts = Counter(level(forms, "catalog_only" in forms) for forms in by_original.values())
    counts["no_acquisition_doi"] = selected - len(by_original)
    return dict(counts)


def audit(root, library, only, cohort=167):
    selection = root / "bacdive-99-reuse-check-20261210/integrated-full.json.gz"
    identities = json.loads(gzip.decompress(checked(selection, DOI_CENSUS)))["literal_dois"]
    by_doi, aliases, selected = collect_cases(root, only, identities, cohort)
    stock_dir = "authored-shared-library-availability-20261210"
    stock_pin = STOCK
    if cohort == 191:
        stock_dir = "authored-191-paper-availability-20261210"
        stock_pin = STOCK_191
    stock_path = root / stock_dir / "m1-stock-list.json"
    current = current_matches(json.loads(checked(stock_path, stock_pin)), library, by_doi, aliases)
    old = {host: baseline(root, host, by_doi) for host in BASELINES}
    keys = {}
    levels = Counter()
    kinds = Counter()
    for doi, mentions in sorted(by_doi.items()):
        forms = {form for record in current[doi] for form in record["representations"]}
        highest = level(forms, current[doi])
        levels[highest] += 1
        kinds.update(forms)
        keys[doi] = {
            "citations": mentions, "m1_records": current[doi], "m1_highest": highest,
            "in_dated_literal_roster": doi in identities,
            "dated_records": {host: matches[doi] for host, matches in old.items()},
        }
    if only is None and (selected != cohort or len(keys) != {167: 192, 191: 294}[cohort]):
        raise ValueError("Incomplete acquisition key roster")
    role_sets = Counter("+".join(sorted({m["role"] for m in rows})) for rows in by_doi.values())
    report = {"selected_originals": selected, "acquisition_dois": len(keys),
            "contributing_originals": len({m["ordinal"] for v in by_doi.values() for m in v}),
            "current_m1_highest": dict(levels), "current_m1_overlapping": dict(kinds),
            "current_m1_highest_per_original": original_levels(keys, selected),
            "dated": {key: dated_counts(keys, hosts) for key, hosts in
                      (("m1", ["m1"]), ("m5", ["m5"]), ("either", ["m1", "m5"]))},
            "unique_dois_by_role_set": dict(role_sets),
            "case_index_sha256": INDEX_191 if cohort == 191 else INDEX,
            "doi_census_sha256": DOI_CENSUS, "m1_stock_sha256": stock_pin,
            "dated_inventory_sha256": BASELINES, "science_credit": 0, "keys": keys}
    if cohort == 191:
        report["historical_csv_citation_report_sha256"] = CSV_INDEX
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    parser.add_argument("--cohort", type=int, choices=(167, 191), default=167)
    args = parser.parse_args()
    dest = args.out.parent.lstat()
    if not stat.S_ISDIR(dest.st_mode) or stat.S_IMODE(dest.st_mode) != 0o700 or dest.st_uid != os.getuid():
        raise ValueError("Output requires an owned mode-0700 directory")
    report = audit(args.root, args.library, args.ordinal, args.cohort)
    data = (json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode()
    publish(args.out, data)
    print(digest(data), report["selected_originals"], report["acquisition_dois"])
