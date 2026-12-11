"""Plan 73 Crossref work searches from retained NCBI metadata, EdgeMech #321, 2026-12-11.

Read the prior private PII cohort, two NCBI response archives, the pinned EFetch
projection and native position map. Save offline bibliographic requests only.
"""

import argparse
import gzip
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_retained_publisher_item_identifiers_20261211 import title_key
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = "6502004"
SOURCES = {
    "prior": ("residual-pii-held-registry-20261211/full.json", "09bbdd30770848587b2eea3c9d8304de56c02639e82cb2676d233df09b8aab0a"),
    "native": ("pmid-only-item-source-crosswalk-20261211/full.json.gz", "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7"),
    "summary": ("bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip", "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24"),
    "fetch": ("pubmed-996-primary-article-identifiers-20261211/pubmed-996-efetch.zip", "e573924457d3f5365148c7522f7a575a649c8a3a8ecd27a101a496b215e609b1"),
    "projection": ("pubmed-996-primary-article-identifiers-20261211/full.json", "f406a9dbd147527832d6b7663b777006bd200928f94ce026ccc152ff71924244"),
}


def xml_text(element, path):
    selected = element.find(path)
    return "" if selected is None else "".join(selected.itertext()).strip()


def native_identifiers(elements, kind):
    return [{"type": element.get(kind), "value": "".join(element.itertext()).strip(),
             "attributes": dict(element.attrib)} for element in elements]


def article_fields(record, uid):
    citation = record.find("MedlineCitation")
    require(citation is not None and xml_text(citation, "PMID") == uid, "Different citation PMID")
    article = citation.find("Article")
    require(article is not None, "Missing primary article")
    ids = native_identifiers(record.findall("PubmedData/ArticleIdList/ArticleId"), "IdType")
    require([i["value"] for i in ids if i["type"] == "pubmed"] == [uid], "Different article-owned PMID")
    dates = article.find("Journal/JournalIssue/PubDate")
    require(dates is not None, "Missing article issue date")
    return {
        "article_ids": ids,
        "elocations": native_identifiers(article.findall("ELocationID"), "EIdType"),
        "title": xml_text(article, "ArticleTitle"), "vernacular_title": xml_text(article, "VernacularTitle"),
        "journal": xml_text(article, "Journal/Title"), "issn": xml_text(article, "Journal/ISSN"),
        "volume": xml_text(article, "Journal/JournalIssue/Volume"), "issue": xml_text(article, "Journal/JournalIssue/Issue"),
        "date": {part.tag: part.text for part in dates},
        "pagination": {part.tag: part.text for part in article.findall("Pagination/*")},
        "authors": [{key: xml_text(author, key) for key in ("LastName", "ForeName", "Initials", "CollectiveName")
                     if author.find(key) is not None} for author in article.findall("AuthorList/Author")],
    }


def response_index(archive, kind, uids):
    manifest = json.loads(archive.read("manifest.json"))
    xml = kind == "fetch"
    result = {}
    for i, page in enumerate(manifest["responses" if xml else "pages"]):
        selected = uids.intersection(page["requested"])
        if not selected:
            continue
        member = f"responses/page-{i:02d}.xml" if xml else page["member"]
        raw = archive.read(member)
        require(digest(raw) == page["sha256"] and len(raw) == page["bytes"], "Response bytes differ")
        if xml:
            records = ET.fromstring(raw).findall("PubmedArticle")
            entries = [(xml_text(r, "MedlineCitation/PMID"), j, r) for j, r in enumerate(records)]
        else:
            data = json.loads(raw)["result"]
            entries = [(uid, uid, data[uid]) for uid in data["uids"]]
        for uid, position, record in entries:
            if uid in selected:
                require(uid not in result, "Repeated PMID in retained response set")
                result[uid] = (member, page["sha256"], position, record)
    require(result.keys() == uids, "No unique retained response per requested PMID")
    return result


def comparison(uid, prior, native, projection, summary_entry, fetch_entry, *, require_pii=True):
    smember, ssha, _, summary = summary_entry
    fmember, fsha, index, record = fetch_entry
    pointers = sorted(native)
    require(pointers == sorted(prior["native_items"]) == sorted(projection["native_items"])
            and summary["uid"] == uid and prior["pubmed_response_sha256"] == ssha
            and type(projection["article_index"]) is int and projection["article_index"] == index
            and projection["response_sha256"] == fsha, "Native items or NCBI member identity differs")
    require([v["value"] for v in summary["articleids"] if v["idtype"] == "pubmed"] == [uid],
            "ESummary has a different article-owned PMID")
    summary_pii = sorted({v["value"] for v in summary["articleids"] if v["idtype"] == "pii"})
    require(summary_pii == prior["pii"] and all(isinstance(p, str) and p.strip() for p in summary_pii)
            and (summary_pii or not require_pii), "ESummary PII differs from the held comparison")
    fields = article_fields(record, uid)
    lists = {key: [v["value"] for v in fields[key] if v["type"] == "pii"] for key in ("article_ids", "elocations")}
    observations = set(lists["article_ids"] + lists["elocations"])
    date = " ".join(v for v in fields["date"].values() if v)
    compare_fields = {key: {"xml": left, "summary": right, "literal_equal": left == right}
                      for key, left, right in (
                          ("title", fields["title"], summary["title"]), ("journal", fields["journal"], summary["fulljournalname"]),
                          ("volume", fields["volume"], summary["volume"]), ("issue", fields["issue"], summary["issue"]),
                          ("date", date, summary["pubdate"]),
                          ("pages", fields["pagination"].get("MedlinePgn", ""), summary["pages"]))}
    author = next(iter(fields["authors"]), {})
    terms = [fields["title"], author.get("LastName", author.get("CollectiveName", "")), fields["journal"],
             summary["pubdate"], fields["volume"], fields["pagination"].get("StartPage", summary["pages"])]
    require(title_key(terms[0]) and terms[2] and terms[3], "Missing bibliographic query identity")
    params = {"query.bibliographic": " ".join(v.strip() for v in terms if v and v.strip()), "rows": "5"}
    return {
        "pmid": uid, "native_items": [native[p] for p in pointers], "esummary_member": smember,
        "esummary_sha256": ssha, "esummary_pointer": "/result/" + uid,
        "esummary": {k: summary[k] for k in ("articleids", "elocationid", "title", "vernaculartitle", "fulljournalname",
                                              "issn", "essn", "pubdate", "volume", "issue", "pages")},
        "efetch_member": fmember, "efetch_sha256": fsha, "efetch_article_zero_based": index,
        "efetch": fields, "pii": {**lists, "summary_articleids": summary_pii,
                                  "summary_only": sorted(set(summary_pii) - observations),
                                  "efetch_only": sorted(observations - set(summary_pii))},
        "comparisons": compare_fields, "title_normalized_equal": title_key(fields["title"]) == title_key(summary["title"]),
        "request": {"method": "GET", "parameters": params, "url": "https://api.crossref.org/works?" + urlencode(params)},
    }


def measure(inputs, uids, *, require_pii=True):
    prior = json.loads(inputs["prior"])["by_pmid"]
    projection = json.loads(inputs["projection"])["by_pmid"]
    positions = {uid: {} for uid in uids}
    for row in json.loads(gzip.decompress(inputs["native"]))["rows"]:
        uid = row["pmid"]
        if uid in positions:
            p = row["item_pointer"]
            record = row["raw_record_pointer"]
            require(row["source_role"] == "bibliography" and re.fullmatch(r"/(?:0|[1-9][0-9]*)", record)
                    and re.fullmatch(re.escape(record) + r"/External links/literature(?:/(?:0|[1-9][0-9]*))?", p)
                    and p not in positions[uid], "Repeated or nonbibliographic native item")
            positions[uid][p] = {k: row[k] for k in ("item_pointer", "raw_record_pointer", "source_role", "pmid")}
    with ZipFile(io.BytesIO(inputs["summary"])) as sa, ZipFile(io.BytesIO(inputs["fetch"])) as fa:
        summaries, fetches = response_index(sa, "summary", uids), response_index(fa, "fetch", uids)
        return [comparison(uid, prior[uid], positions[uid], projection[uid], summaries[uid], fetches[uid],
                           require_pii=require_pii)
                for uid in sorted(uids, key=int)]


def report(rows):
    counts = Counter()
    for row in rows:
        for key, values in row["pii"].items():
            if values:
                counts[key + "_works"] += 1
                counts[key + "_native_items"] += len(row["native_items"])
    return {"inputs": SOURCES, "works": len(rows), "native_items": sum(len(r["native_items"]) for r in rows),
            "pii_nonempty_counts": dict(counts), "rows": rows, "scope": "Offline request plan, zero Crossref requests or DOI assignments."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot", "full"])
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    inputs = {key: checked_file(args.root / rel, pin) for key, (rel, pin) in SOURCES.items()}
    control = measure(inputs, {PILOT})
    pilot = encoded(report(control))
    path = args.out / "query-plan-pilot.json"
    if args.phase == "pilot":
        publish(path, pilot, allow_identical=True)
        return
    require(path.read_bytes() == pilot and control[0]["pii"]["article_ids"] == ["0022-2143(84)90054-4"]
            and control[0]["pii"]["elocations"] == [], "Different persisted primary-PII pilot")
    rows = measure(inputs, set(json.loads(inputs["prior"])["by_pmid"]))
    result = report(rows)
    require(result["works"] == 73 and result["native_items"] == 95 and control[0] in rows, "Changed cohort or pilot")
    result["pilot_sha256"] = digest(pilot)
    publish(args.out / "query-plan-full.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
