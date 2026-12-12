"""Bind the 349 Crossref works and each unresolved v8 bibliography item to its retained metadata."""

import csv
import gzip
import io
import json
import re
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from compare_crossref_bibliographic_search_20261212 import DOI, page_range
from crossref_bibliographic_search_page_20261212 import FIELDS
from plan_pubmed_pii_bibliographic_queries_20261211 import SOURCES, article_fields, response_index
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INPUTS = {
    "v8": (
        "portable-pubmed-journal-doi-v8-20261211/item-attributions-v8.tsv.gz",
        "aaf6ce611ebba0ae5be6d4b5b86781f5ddaf438cd8f5a40c9e902a0d890b5268",
    ),
    "crossref": (
        "crossref-pii-work-comparison-20261211/crossref-results/verified/crossref-bibliographic-responses.zip",
        "c3a84a3a7e1764070242b9b4bcce948676d08764ec1456e66428feb447d53536",
    ),
    "earlier": (
        "retained-registry-unresolved-titles-20261211/verified/full.json",
        "b372f3abb97a2480309a89c86d92442ffc9ea4f5c4f98249fb7c29332814a4e3",
    ),
    "summary": SOURCES["summary"],
    "fetch": SOURCES["fetch"],
}


def loaded(root, name):
    filename, sha = INPUTS[name]
    return checked_file(root / filename, sha)


def registry(blob, *, expected_dois=349, expected_targets=73, page_lengths=None):
    works, queried = {}, set()
    with ZipFile(io.BytesIO(blob)) as z:
        pages = json.loads(z.read("manifest.json"))["pages"]
        for page in pages:
            uid = page["requested_pmid"]
            require(
                uid not in queried and page["member"] == f"responses/{uid}.json",
                "Repeated or wrong search owner",
            )
            queried.add(uid)
            raw = z.read(page["member"])
            require(
                digest(raw) == page["sha256"] and len(raw) == page["size_bytes"],
                "Wrong response bytes",
            )
            items = json.loads(raw)["message"]["items"]
            length = 5 if page_lengths is None else page_lengths.get(uid)
            require(type(length) is int and 0 <= length <= 5 and len(items) == length,
                    "Missing returned work position or page owner")
            for i, item in enumerate(items):
                doi = item["DOI"].lower()
                require(
                    DOI.fullmatch(doi) and set(item) <= set(FIELDS), "Expected owned work fields"
                )
                record = works.setdefault(doi, {"item": item, "positions": []})
                require(
                    encoded(record["item"]) == encoded(item),
                    "Conflicting records for one registered DOI",
                )
                record["positions"].append(
                    {
                        "query_pmid": uid,
                        "member": page["member"],
                        "sha256": page["sha256"],
                        "json_pointer": f"/message/items/{i}",
                    }
                )
    require(len(works) == expected_dois and len(queried) == expected_targets
            and (page_lengths is None or set(page_lengths) == queried), "Different returned registry cohort")
    return works, queried


def bibliography(root):
    slots, pointers = {}, set()
    with gzip.open(io.BytesIO(loaded(root, "v8")), "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["v8_confirmed_doi"]:
                continue
            ptr, rec, uid = r["item_pointer"], r["record_pointer"], r["pmid"]
            require(
                r["native_role"] == "bibliography"
                and re.fullmatch(r"/(?:0|[1-9]\d*)", rec)
                and re.fullmatch(
                    re.escape(rec) + r"/External links/literature(?:/(?:0|[1-9]\d*))?", ptr
                )
                and ptr not in pointers
                and re.fullmatch(r"[1-9]\d*", uid),
                "Invalid native citation owner",
            )
            pointers.add(ptr)
            slots.setdefault(uid, []).append(
                {
                    k: r[k]
                    for k in (
                        "record_pointer",
                        "item_pointer",
                        "native_role",
                        "pubmed_response_sha256",
                        "openalex_candidate_doi",
                    )
                }
            )
    earlier = json.loads(loaded(root, "earlier"))["by_pmid"]
    require(
        set(slots) == set(earlier) and len(slots) == 1016 and len(pointers) == 1230,
        "Different unresolved native cohort",
    )
    for uid, items in slots.items():
        require(
            sorted(x["item_pointer"] for x in items) == sorted(earlier[uid]["native_items"]),
            "Earlier bibliography membership differs",
        )
    return slots, earlier


def summary_fields(s):
    authors = []
    for a in s["authors"]:
        m = re.fullmatch(r"(.+) ([A-Z]{1,12})", a["name"])
        if m and a["authtype"] == "Author":
            authors.append({"LastName": m[1], "Initials": m[2]})
        else:
            authors.append({"CollectiveName": a["name"]})
    pages = page_range(s["pages"])
    return {
        "title": s["title"],
        "vernacular_title": s["vernaculartitle"],
        "authors": authors,
        "journal": s["fulljournalname"],
        "issn": s["issn"],
        "volume": s["volume"],
        "issue": s["issue"],
        "date": {"Year": publication_year(s["pubdate"])},
        "pagination": dict(zip(("StartPage", "EndPage"), pages)),
    }


def publication_year(text):
    y = re.search(r"(?<!\d)(?:18|19|20)\d{2}(?!\d)", text)
    return y[0] if y else ""


def article_piis(fields):
    """Keep owner-typed article identifiers and eligible electronic locations."""
    identifiers = [v["value"] for v in fields["article_ids"] if v["type"] == "pii"]
    for location in fields["elocations"]:
        if location["type"] == "pii" and location["attributes"].get("ValidYN") in (None, "Y"):
            identifiers.append(location["value"])
    return list(dict.fromkeys(identifiers))


def native_works(root, slots, uids):
    with ZipFile(io.BytesIO(loaded(root, "summary"))) as archive:
        summaries = response_index(archive, "summary", uids)
    with ZipFile(io.BytesIO(loaded(root, "fetch"))) as archive:
        covered = {
            u
            for p in json.loads(archive.read("manifest.json"))["responses"]
            for u in p["requested"]
        }
        fetches = response_index(archive, "fetch", uids & covered)
    works = {}
    for uid in sorted(uids, key=int):
        member, sha, _, s = summaries[uid]
        require(
            s["uid"] == uid
            and [v["value"] for v in s["articleids"] if v["idtype"] == "pubmed"] == [uid]
            and all(x["pubmed_response_sha256"] == sha for x in slots[uid]),
            "PubMed source owner differs",
        )
        evidence = {
            "esummary_member": member,
            "esummary_sha256": sha,
            "esummary_pointer": "/result/" + uid,
        }
        src_pii = [x["value"] for x in s["articleids"] if x["idtype"] == "pii"]
        if uid in fetches:
            fmember, fsha, index, xml = fetches[uid]
            f = article_fields(xml, uid)
            evidence.update(efetch_member=fmember, efetch_sha256=fsha, efetch_record_index=index)
            pii = article_piis(f)
            if not f["date"].get("Year"):
                f["date"]["Year"] = publication_year(f["date"].get("MedlineDate", ""))
            p = f["pagination"]
            a, b = page_range(p.get("MedlinePgn") or "")
            if not p.get("StartPage"):
                p["StartPage"] = a
            if not p.get("EndPage"):
                p["EndPage"] = b
        else:
            f, pii = summary_fields(s), src_pii
        works[uid] = {
            "efetch": f,
            "esummary": {"issn": s["issn"], "essn": s["essn"]},
            "pii": {"article_ids": list(dict.fromkeys(pii))},
            "summary_pii": src_pii,
            "evidence": evidence,
            "scope": "EFetch article and ESummary" if uid in fetches else "ESummary",
        }
    return works
