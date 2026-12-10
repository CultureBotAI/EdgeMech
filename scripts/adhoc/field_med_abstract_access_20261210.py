"""Measure article abstract access for the September BacDive field-linked MED cohort.

Use frozen citation roles, MED identities, trait inventories and dated holdings.
Retain private Europe PMC CORE responses, or replay them fully offline. Public
results contain aggregate access counts; no author judgments are generated.
2026-12-10.
"""

import argparse
import fcntl
import gzip
import json
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from authored_publication_worklist_20261210 import BODY, encoded
from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import validate_holdings
from compare_three_family_field_holdings_20261210 import (
    COUNTS,
    PILOT,
    PILOT_LITERAL_KEYS_SHA256,
    PINS,
    cases,
)
from verify_bacdive_med_completeness_20261210 import ENDPOINT, checked_file, digest, require

FIELDS = ("roster-field-attribution-20261210/full.json",
          "800c089357544b24c0b72c6dc7838cff0e640653c59f4976aeb4d502e862eb5c")
MED = ("med-reported-access-20261210/full-local.json.gz",
       "edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01")
HOLDINGS = ("library-bacdive-availability-2000-20261210/bound-full.json",
            "2fac38685ebc41f335b1d91f26bc2dec320c78615e7655f473556f71c457787b")
ITEMS = ("bacdive-same-item-publication-20261209/full-v3.json.gz",
         "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b")
FAMILY_FILES = {
    "shape": "shape-field-doi-identification-20261210/full-700.json.gz",
    "gram": "signed-gram-field-coverage-20261210/full-620.json.gz",
    "motility": "motility-field-citations-20261210/full.json.gz",
}
REUSED = {
    "pilot.response": "260f102ca3ffe87a9b36f20a3948c62024dc4a3d09cdaa277a57e2ad42f88d09",
    "part1.response": "db3d3ef89f641f0d4a00e7642bfe9fe9f2aeb2ebe617755297db5bdde5607a04",
    "part2.response": "f89465759e3f3ff18048c7d3181ebb0adbb4b33194bc509430f167f7dff83fed",
    "part3.response": "7acec3477aa0ed94ae7ef81e0974b4046f92a5947e0026fd50106fbe7ce42dce",
    "title-pilot.response": "3307eae15bd6b939eadc731142f2f079daac4ec45d673a796e4fb013f3fb755e",
    "title-misses.response": "5ac466e1d8d99482a2cb7eba23754568ef5efd50f1766c02db77e075fccf4422",
}
PAGE_SIZE = 100


def read_json(root, name_and_pin):
    name, pin = name_and_pin
    data = checked_file(root / name, pin)
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


def query_for(pmids):
    return "SRC:MED AND (" + " OR ".join("EXT_ID:" + pmid for pmid in pmids) + ")"


def records(raw):
    page = json.loads(raw)
    found = page["resultList"]["result"]
    require(isinstance(found, list) and page["request"]["resultType"].lower() == "core",
            "Expected a CORE result array")
    require(type(page["hitCount"]) is int and page["hitCount"] == len(found),
            "Query has omitted records")
    return page["request"], found


def indexed_row(item, response_sha):
    abstract = item.get("abstractText") or ""
    require(isinstance(abstract, str), "Expected scalar abstract")
    return {"doi": (item.get("doi") or "").strip().lower(), "pmid": item["pmid"],
            "abstract_characters": len(abstract.strip()),
            "abstract_sha256": digest(abstract.encode()) if abstract.strip() else None,
            "response_sha256": response_sha}


def read_page(directory, pmids, fetch):
    query = query_for(pmids)
    address = ENDPOINT + "?" + urlencode(dict(query=query, resultType="core", format="json",
                                               pageSize=len(pmids)))
    path = directory / (digest(address.encode()) + ".json")
    if path.exists():
        raw = path.read_bytes()
    else:
        require(fetch, "Missing saved CORE page")
        with urlopen(address, timeout=90) as response:
            require(response.geturl().split("?")[0] == ENDPOINT and response.status == 200,
                    "Unexpected Europe PMC endpoint or status")
            raw = response.read()
    request, items = records(raw)
    require(request["queryString"] == query and request["pageSize"] == len(pmids),
            "Provider query or page size differs")
    result = {}
    sha = digest(raw)
    for item in items:
        pmid = item["id"]
        require(item["source"] == "MED" and item["pmid"] == pmid and pmid in pmids
                and pmid not in result, "Unexpected or repeated MED identity")
        result[pmid] = indexed_row(item, sha)
    publish(path, raw, allow_identical=True)
    return result, {"response_file": path.name, "sha256": sha, "requested": pmids,
                    "returned": len(result)}


def reused_records(root, enrolled):
    result = {}
    for filename, sha in REUSED.items():
        _, items = records(checked_file(root / "literature-463-epmc-abstracts-20261210" / filename, sha))
        for item in items:
            pmid = item.get("pmid")
            if item.get("source") != "MED" or item.get("id") != pmid or pmid not in enrolled:
                continue
            row = indexed_row(item, sha)
            if enrolled[pmid] != row["doi"]:
                continue
            if pmid in result:
                require(result[pmid]["abstract_sha256"] == row["abstract_sha256"],
                        "Reused CORE pages disagree on abstract")
            else:
                result[pmid] = row
    return result


def key_class(citations, host):
    texts = citations["held_kinds"][host]
    if set(texts) & BODY:
        return "held_body"
    if "abstract" in texts:
        return "held_abstract_only"
    return "no_held_abstract_or_body"


def item_examples(source, pmid):
    examples = source["same_item_pmids"][pmid]
    owner = source["examples"]["raw_owner_link"]
    reference = examples.get("reference_doi")
    return {"pair_examples": examples, "field_owner_example": owner,
            "same_field_reference_witness": reference is not None
            and reference["doi_pointer"] == owner["doi_pointer"]
            and reference["bacdive_id"] == owner["bacdive_id"]}


def summarize_keys(keys):
    counters = Counter()
    for record in keys.values():
        counters["keys"] += 1
        counters["exact_core_abstract"] += record["has_exact_core_abstract"]
        counters["reused_core_abstract"] += record["has_reused_abstract"]
        counters["example_places_matched_pmid_on_field_reference"] += any(
            pair["same_field_reference_witness"] for pair in record["pairs"])
        for host in ("m1", "m5"):
            counters[host + "_" + key_class(record, host)] += 1
        if record["has_exact_core_abstract"] and all(
            key_class(record, host) == "no_held_abstract_or_body" for host in ("m1", "m5")
        ):
            counters["core_abstract_without_held_text"] += 1
    return dict(counters)


def summarize_originals(rows, keys, holdings):
    counts = Counter()
    for _, _, _, direct, _ in rows:
        exact = [keys[k] for k in direct & keys.keys()]
        held_text = {host: any(item["kind"] in BODY | {"abstract"} for key in direct
                               for item in holdings.get(key, {}).get(host, ())) for host in ("m1", "m5")}
        current_abstract = any(v["has_exact_core_abstract"] for v in exact)
        counts["originals"] += 1
        counts["literal_field_doi"] += bool(direct)
        counts["enrolled_field_med_doi"] += bool(exact)
        counts["exact_core_abstract"] += current_abstract
        counts["reused_core_abstract"] += any(v["has_reused_abstract"] for v in exact)
        counts["either_host_held_text"] += any(held_text.values())
        counts["core_abstract_without_held_text"] += current_abstract and not any(held_text.values())
        for host, held in held_text.items():
            counts[f"{host}_held_text"] += held
    return dict(counts)


def run(root, out, full, fetch):
    families = {family: list(cases(family, read_json(root, (name, PINS[family])), None if full else PILOT))
                for family, name in FAMILY_FILES.items()}
    [pilot_keys] = [row[3] for row in families["shape"] if row[0] == PILOT]
    require(len(pilot_keys) == 1 and digest(encoded(sorted(pilot_keys))) == PILOT_LITERAL_KEYS_SHA256,
            "Pilot field citation changed")
    pilot_doi, = pilot_keys
    fields = read_json(root, FIELDS)["doi_mention_counts"]
    items = read_json(root, ITEMS)["doi_keys"]
    pairs = [p for p in read_json(root, MED)["pairs"] if fields[p["doi"]].get("unique_field_link")]
    require(len({p["doi"] for p in pairs}) == 3300, "Unexpected field/MED cohort")
    pilot_pmid, = [p["pmid"] for p in pairs if p["doi"] == pilot_doi]
    if not full:
        pairs = [p for p in pairs if p["doi"] == pilot_doi]
    enrolled = {p["pmid"]: p["doi"] for p in pairs}
    require(len(enrolled) == len(pairs) and all(p.isascii() and p.isdecimal() for p in enrolled),
            "Repeated or invalid MED PMID")
    resources = read_json(root, HOLDINGS)
    validate_holdings(resources)
    by_pmid = reused_records(root, enrolled)
    reused = set(by_pmid)
    directory = out / "responses"
    directory.mkdir(mode=0o700, exist_ok=True)
    pages = []
    # The first real request is identical in canary, full and offline replay.
    pilot, proof = read_page(directory, [pilot_pmid], fetch)
    require(pilot[pilot_pmid]["doi"] == pilot_doi and pilot[pilot_pmid]["abstract_characters"] > 0,
            "Pilot did not return a bound abstract")
    by_pmid.update(pilot)
    pages.append(proof)
    remaining = sorted(enrolled.keys() - by_pmid.keys(), key=int)
    for i in range(0, len(remaining), PAGE_SIZE):
        if fetch:
            time.sleep(1)
        found, proof = read_page(directory, remaining[i:i + PAGE_SIZE], fetch)
        by_pmid.update(found)
        pages.append(proof)
    keys = {}
    for pair in pairs:
        doi, pmid = pair["doi"], pair["pmid"]
        observed = by_pmid.get(pmid)
        match = observed is not None and observed["doi"] == doi
        if doi not in keys:
            hosts = resources["resources"].get(doi, {})
            keys[doi] = {"field_roles": fields[doi], "pairs": [], "has_exact_core_abstract": False,
                         "has_reused_abstract": False,
                         "held_kinds": {h: sorted({r["kind"] for r in hosts.get(h, [])}) for h in ("m1", "m5")}}
        keys[doi]["pairs"].append({"pmid": pmid, "indexed": observed, "doi_matches": match,
                                  "reused_response": pmid in reused,
                                  **item_examples(items[doi], pmid),
                                  "archived_pdf_flag": pair["hasPDF"], "archived_oa_flag": pair["isOpenAccess"]})
        if match and observed["abstract_characters"]:
            keys[doi]["has_exact_core_abstract"] = True
            keys[doi]["has_reused_abstract"] |= pmid in reused
    all_rows = [row for rows in families.values() for row in rows]
    require(len({r[0] for r in all_rows}) == len({r[1] for r in all_rows}) == len(all_rows)
            == (sum(COUNTS.values()) if full else 1), "Incomplete or duplicate original identities")
    evidence = [{"ordinal": n, "occurrence_id": oid, "row_sha256": sha,
                 "literal_field_dois": sorted(direct), "family": family}
                for family, rows in families.items() for n, oid, sha, direct, _ in rows]
    return {"source_inputs": {"roles": FIELDS[1], "exact_med_pairs": MED[1], "holdings": HOLDINGS[1],
                              "same_item_witnesses": ITEMS[1],
                              **{f: PINS[f] for f in FAMILY_FILES}}, "reused_pages": REUSED,
            "queried_pages": pages, "field_keys": keys, "key_counts": summarize_keys(keys),
            "all_originals": summarize_originals(all_rows, keys, resources["resources"]),
            "family_counts": {name: summarize_originals(rows, keys, resources["resources"])
                              for name, rows in families.items()}, "originals": evidence,
            "scientific_assessments_added": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--fetch", action="store_true", help="Fetch missing CORE pages anonymously")
    args = parser.parse_args()
    with (args.out / "reader.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pilot_path = args.out / "pilot-item.json"
        if args.full:
            require(pilot_path.read_bytes() == encoded(run(args.root, args.out, False, False)),
                    "Stored one-original end-to-end canary differs")
        data = run(args.root, args.out, args.full, args.fetch)
        path = args.out / "full-item.json" if args.full else pilot_path
        publish(path, encoded(data), allow_identical=True)
        print(path.name, digest(path.read_bytes()), data["key_counts"], data["all_originals"])


if __name__ == "__main__":
    main()
