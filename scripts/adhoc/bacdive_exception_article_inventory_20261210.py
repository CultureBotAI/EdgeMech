"""Inventory retained article text for 99 no-PMID BacDive keys and 26 MED exceptions.

Read frozen identity decisions, source responses and managed library holdings.
Write a private per-literal inventory, retaining corrected citation identities
and withholding unrelated historical PMIDs. No new network reads. 2026-12-10.
"""

import argparse
import html
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import REUSED, read_json
from verify_bacdive_med_completeness_20261210 import ENDPOINT, checked_file, digest, require

PINS = {
    "registry": ("bacdive-99-registry-20261209/full-post525.json", "b6a2f3b07300579d05affa0f207348e3997464de455248c10e7be24f62b9ce13"),
    "exceptions": ("bacdive-med-exceptions-20261210/full-audited.json", "22dda315e30d31ab2aa4b3a3316d158b46614f22939b5e4e5fecdd03b0c75903"),
    "corrected": ("bacdive-four-registry-misses-20261210/CITATION-IDENTITIES.json", "ac8ffc8a7d65eaa58ba2620eab3cbeb32820fb5a269461dfd99361ec864bfefd"),
    "deleted": ("bacdive-nlm-deleted-pmids-20261210/full-700.json", "d4cb0dd3582517362d29d3f3f07c10fc9b32133e240446c4c15b969d02d67300"),
    "roles": ("bacdive-99-reuse-check-20261210/integrated-full.json.gz", "eaa85dc0e3b38793ea7da768d90a0089c6b571d3051cbf688b7f612eb2faf085"),
    "m1": ("library-bacdive-availability-2100-20261210/m1-full.json", "f2e2616d3389dcde0acb07d28327f25f390b851954b46c5a11732c16dec5b9fb"),
    "m5": ("library-bacdive-availability-2100-20261210/m5-full.json", "86cd454a03f7b4a76bb52f56d0a26908fe4c589f017bf4b68ffde2cb2c57ba6c"),
    "catalog": ("bacdive-residual-med-abstracts-20261210/m1-stock-2114.json", "a6f5627425684cefdb71eeff1d21150d8fb652e749c29dffb1a4029494b9cf3c"),
    "field": ("bacdive-field-med-abstracts-20261210/full.json", "e71c4b66f71ba80c9d3983e7b2720f92c9b91e3f215045baf9bc6bbacc54502a"),
    "compiler": ("compiler-med-abstract-access-20261210/full.json", "8ac67a6f1c451714c9b27ad29336ff37fe1316c7fdcdf75b54828071ed6cc263"),
    "historical": ("microbedecoder-paper-evidence-20261210/sealed-ledger-456.json", "7a843efdcd51735165085a6c230a8799f6c35b78ece3d5b3bd23c51bdccfb9db"),
}
TEXT = {"abstract", "pdf", "fulltext"}
RESERVED = {"10.1099/00207713-52-4-1155", "10.1111/j.1574-6968.2007.00694.x"}
CORRECTED_CORE = {
    "31d717f7405df676ecc369612f3d8882b7936010ef3dcd6638446951e3dc42ec.json": "29bdae524861f3f62f76731bc7f6f0a762bf598d76371881ad292c6ae59d9e70",
    "d424c4ee1c0139a1e612e9e002da6f9f76c27bec8155b0fd0fbae9f32a145f1c.json": "3018a70aadc422536a94e45f64ccc827bae27ea982184f54ac961f2b652d4646",
}


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def visible(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value or "")).split())


def title_key(value):
    text = unicodedata.normalize("NFKD", visible(value).casefold())
    return "".join(c for c in text if c.isalnum())


def abstract_digest(value):
    """Preserve exact deposited bytes only when the field contains visible prose."""
    if not isinstance(value, str):
        return None
    plain = visible(value)
    if not any(c.isalpha() for c in plain) or title_key(plain) in {
        "abstract", "summary", "noabstractavailable", "noabstract", "notavailable", "none", "na"
    }:
        return None
    return digest(value.encode())


def enrollment(prior):
    corrected = {r["raw_doi"]: r for r in prior["corrected"]["rows"]}
    deleted = {(r["raw_doi"], r["raw_pmid"]): r["in_deleted_pmid_list"] for r in prior["deleted"]["findings"]}
    rows = {}
    for raw, item in prior["registry"]["records"].items():
        alias = corrected.get(raw)
        require(bool(alias) == (item["state"] == "missing_at_both_registries"), "Missing alias resolution")
        rows[raw] = dict(group="no_same_item_pmid", literal=raw,
                         work=alias["indexed_final_doi"] if alias else raw, literal_registry=item["state"],
                         trusted_pmid=alias["indexed_pmid"] if alias else None,
                         resolution="validated_bibliographic_correction" if alias else "literal_doi")
    for item in prior["exceptions"]["rows"]:
        raw, pmid = item["original"]["raw_doi"], item["original"]["raw_pmid"]
        require(raw not in rows and item["registry_by_raw_doi"]["result"]["doi"] == raw, "Exception overlap")
        ids = item["acquisition_identifiers"]
        require(ids["doi"] == raw, "Unexpected DOI substitution")
        rows[raw] = dict(group="historical_med_exception", literal=raw, work=raw,
                         historical_pmid=pmid, trusted_pmid=ids["interchangeable_pmid"],
                         listed_deleted=deleted[(raw, pmid)], historical_status=item["original"]["status"],
                         other_pmid_work=item["original"].get("indexed_doi"),
                         prior_doi_index=item["epmc_by_raw_doi"]["result"], resolution="literal_doi")
    require(len(rows) == 125 and len(corrected) == 4 and len(deleted) == 26 and sum(deleted.values()) == 24,
            "Unexpected cohort")
    for raw, row in rows.items():
        row["typed_mentions"] = prior["roles"]["literal_dois"][raw]["typed_mentions"]
        row.update(holdings=[], retained_abstracts=[], historical_text=[], indexed_metadata=[])
    return rows


def add(row, group, item):
    if item not in row[group]:
        row[group].append(item)


def record_abstract(row, provider, text, page_sha, identifier):
    sha = abstract_digest(text)
    if sha:
        add(row, "retained_abstracts", dict(provider=provider, chars=len(text), sha256=sha,
                                            page_sha256=page_sha, identifier=identifier))


def inspect_provider(data, page_sha, targets):
    page = json.loads(data)
    if "resultList" in page and str(page.get("request", {}).get("resultType")).lower() == "core":
        for record in page["resultList"]["result"]:
            doi = (record.get("doi") or "").lower()
            for row in targets.get(doi, []):
                source, ident = record.get("source"), record.get("id")
                if source == "MED" and (not str(ident).isdecimal() or ident != record.get("pmid")):
                    continue
                if row["trusted_pmid"] and source == "MED" and ident != row["trusted_pmid"]:
                    continue
                add(row, "indexed_metadata", dict(provider="europe_pmc_core", source=source, id=ident, page_sha256=page_sha))
                record_abstract(row, "europe_pmc_core", record.get("abstractText"), page_sha, [source, ident])
    elif isinstance(page.get("message"), dict):
        message = page["message"]
        for item in message.get("items", [message]):
            doi = str(item.get("DOI", "")).lower()
            for row in targets.get(doi, []):
                record_abstract(row, "crossref", item.get("abstract"), page_sha, doi)


def inventory(root, library):
    prior = {name: read_json(root, pin) for name, pin in PINS.items()}
    rows = enrollment(prior)
    targets = {}
    for row in rows.values():
        targets.setdefault(row["work"], []).append(row)
    for host in ("m1", "m5"):
        for artifact in prior[host]["objects"]:
            for key in artifact["matching_dois"]:
                for row in targets.get(key, []):
                    add(row, "holdings", {"host": host, "snapshot": "21:00", **artifact})
    seen = set()

    def inspect(path, sha):
        if sha not in seen:
            inspect_provider(checked_file(path, sha), sha, targets)
            seen.add(sha)

    for group, pages in (("field", "queried_pages"), ("compiler", "new_core_pages")):
        source = (root / PINS[group][0]).parent / "responses"
        for p in prior[group][pages]:
            inspect(source / p["response_file"], p["sha256"])
    for name, sha in REUSED.items():
        inspect(root / "literature-463-epmc-abstracts-20261210" / name, sha)
    for name, sha in CORRECTED_CORE.items():
        inspect(root / "bacdive-residual-med-abstracts-20261210/responses" / name, sha)
    for key, record in prior["catalog"].items():
        sha = record["object_sha256"]
        obj = library / "objects/sha256" / sha[:2] / sha
        source = record.get("source_url") or ""
        if record["media_type"] == "application/json" and (source == ENDPOINT or source.startswith("https://api.crossref.org/works")):
            inspect(obj, sha)
        if record["kind"] not in TEXT:
            continue
        ids = set(record["identifiers"])
        dois = {i[4:].lower() for i in ids if i.startswith("doi:")}
        for row in rows.values():
            by_pmid = row["trusted_pmid"] and "pmid:" + row["trusted_pmid"] in ids
            if row["work"] in dois or (by_pmid and not dois):
                file = checked_file(obj, sha)
                require(len(file) == record["size_bytes"], "Wrong managed object size")
                add(row, "holdings", dict(host="m1", snapshot="21:14", kind=record["kind"], state="verified_local_bytes",
                                          record_sha256=key, object_sha256=sha, identifiers=sorted(ids)))
    for old in prior["historical"]["rows"]:
        for key, article in old["articles"].items():
            if article["role"] == "historical_correction_notice":
                continue
            for row in targets.get(key, []):
                if article["prior_text_kinds"] or article["indexed_abstract"] or article.get("reading"):
                    add(row, "historical_text", article)
    for row in rows.values():
        row["already_has_text"] = bool(row["retained_abstracts"] or row["historical_text"] or any(
            a["state"] == "verified_local_bytes" and a["kind"] in TEXT for a in row["holdings"]))
        row["reserved_sibling_core"] = row["work"] in RESERVED
    counts = Counter(r["group"] for r in rows.values() if r["already_has_text"])
    return dict(rows=rows, prior_source_sha256={n: p[1] for n, p in PINS.items()}, pages_checked=sorted(seen),
                with_prior_text=dict(counts), scientific_assessments_added=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "library", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    result = inventory(args.root, args.library)
    publish(args.out, encoded(result), allow_identical=True)
