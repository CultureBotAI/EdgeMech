"""Check DOI registration roles against independent PubMed bibliographic records.

2026-12-11, EdgeMech #321. Read pinned local provider responses and case-keyed
bibliographic comparisons. Emit a private, per-DOI cross-source evidence table.
"""

import argparse
import base64
import csv
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_residual_openalex_bibliography_20261211 import MED, folded, page_range
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SOURCES = "70add0b6322bcc6cc78c94b3a637f83d0c294513e966f715bf4880c1ffd00509"
PROVIDER = "1236c894074abde883d9ea6033fc79d2d0450f997beae01b7dc62fe2dd135d59"
RELATIONS_TO_ORIGINAL = {"is-preprint-of", "is-translation-of", "is-version-of", "is-manuscript-of"}


def compare_values(left, right):
    left, right = {folded(v) for v in left if folded(v)}, {folded(v) for v in right if folded(v)}
    return "agree" if left & right else ("differ" if left and right else "missing")


def pubmed_year(date):
    first = date[:4]
    return int(first) if len(first) == 4 and first.isascii() and first.isdigit() else None


def registration_evidence(med, item):
    dates = {k: item[k]["date-parts"] for k in ("issued", "published-online", "published-print") if k in item}
    years = [parts[0][0] for parts in dates.values() if parts and parts[0] and type(parts[0][0]) is int]
    titles = item.get("title", [])
    original_titles = item.get("original-title", [])
    venue = item.get("container-title", [])
    serials = item.get("ISSN", [])
    normalized_serials = [v.replace("-", "").lower() for v in serials]
    native_serials = [med[k].replace("-", "").lower() for k in ("issn", "essn")]
    mf, ml = page_range(med["pages"])
    rf, rl = page_range(item.get("page") or "")
    obs = {"title": compare_values([med["title"]], titles),
           "original_title": compare_values([med["title"]], original_titles),
           "year": compare_values([pubmed_year(med["pubdate"])], years),
           "issn": compare_values(native_serials, normalized_serials),
           "venue": compare_values([med["fulljournalname"]], venue),
           "volume": compare_values([med["volume"]], [item.get("volume")]),
           "issue": compare_values([med["issue"]], [item.get("issue")]),
           "first_page": compare_values([mf], [rf]), "last_page": compare_values([ml], [rl])}
    return {"fields": obs, "registry_type": item["type"], "publisher": item.get("publisher"),
            "registered_titles": titles, "original_titles": original_titles,
            "registered_venues": venue, "registered_issns": serials,
            "date_parts": dates, "volume": item.get("volume"), "issue": item.get("issue"),
            "pages": item.get("page"), "article_number": item.get("article-number"),
            "relations": item.get("relation", {}), "pubmed_fields": med}


def disposition(evidence):
    """Classify positive roles conservatively. Record missing and discrepant fields separately."""
    obs = evidence["fields"]
    venue = obs["issn"] == "agree" or (obs["issn"] == "missing" and obs["venue"] == "agree")
    if any(evidence["relations"].get(k) for k in RELATIONS_TO_ORIGINAL):
        if obs["title"] == obs["year"] == "agree" and venue:
            return "alternate_version_or_deposit", "Title, year and venue correspond; registry describes a version."
        return "registry_record_role_unconfirmed", "Registry describes a version; its link to the PubMed work is unresolved."
    if evidence["registry_type"] != "journal-article":
        return "registry_record_role_unconfirmed", "The registration does not assert the journal-article type."
    coords = [obs[k] for k in ("year", "volume", "issue", "first_page", "last_page")]
    if (obs["title"] == "agree" and venue and obs["year"] == "agree" and obs["volume"] == "agree"
            and obs["first_page"] == "agree" and "differ" not in coords):
        return "primary_article_verified", "Exact DOI journal-article registration agrees on title, venue, year, volume and first page."
    if obs["title"] == "differ" or "differ" in coords or obs["issn"] == "differ" or (not venue and obs["venue"] == "differ"):
        return "unresolved_bibliographic_discrepancy", "One or more bibliographic coordinates require reconciliation."
    return "registry_record_role_unconfirmed", "Available coordinates are insufficient for primary-article verification."


def reopen(directory, receipt):
    file = directory/"responses"/(digest(receipt["url"].encode()) + ".json")
    saved = json.loads(file.read_bytes())
    require(all(saved[k] == receipt[k] for k in ("url", "sha256", "retrieved_utc")),
            "Saved request identity differs")
    raw = base64.b64decode(saved["body_b64"], validate=True)
    require(digest(raw) == receipt["sha256"], "Saved registration response differs")
    return raw


def compare_page(raw, receipt, attached, plan, source, med):
    require(digest(raw) == receipt["sha256"], "Different registration response bytes")
    page = json.loads(raw)
    group, items = receipt["requested"], page["message"]["items"]
    require(page["status"] == "ok" and page["message-type"] == "work-list"
            and type(page["message"]["total-results"]) is int and page["message"]["total-results"] == len(items)
            and set(group) == set(attached) and len(group) == len(attached), "Incomplete registration page")
    records = {}
    for i, item in enumerate(items):
        doi = item["DOI"].lower()
        require(doi in group and doi not in records and attached[doi]["state"] == "crossref_registered"
                and type(attached[doi]["result_index"]) is int and attached[doi]["result_index"] == i
                and encoded(attached[doi]["record"]) == encoded(item), "Registration ID or record position differs")
        records[doi] = item
    result = {}
    for doi in group:
        uid = plan["pmids"][doi]
        (work,) = source[uid]["works"]
        require(uid == med[uid]["uid"] and work["doi"] == doi
                and source[uid]["provider_status"] == "same_work_doi", "Work identity differs")
        row = {"pmid": uid, "openalex_doi": doi, "openalex_comparison": work["bibliographic_status"],
               "evidence_source": "Crossref", "evidence_sha256": receipt["sha256"],
               "result_index": None}
        if doi in records:
            evidence = registration_evidence(med[uid]["fields"], records[doi])
            code, reason = disposition(evidence)
            row.update(registry_evidence=evidence, result_index=attached[doi]["result_index"])
        else:
            require(attached[doi]["state"] == "not_returned", "Unexplained missing record")
            code, reason = "outside_checked_registry", "No registration was returned by the bounded Crossref request."
        row.update(disposition=code, reason=reason)
        result[uid] = row
    return result


def roles_tsv(rows):
    header = ("pmid", "openalex_doi", "disposition", "v4_role", "evidence_source",
              "evidence_sha256", "result_index", "reason")
    text = io.StringIO()
    writer = csv.writer(text, dialect="excel-tab", lineterminator="\n")
    writer.writerow(header)
    for row in sorted(rows.values(), key=lambda r: int(r["pmid"])):
        code = row["disposition"]
        role = {"primary_article_verified": "primary_article", "alternate_version_or_deposit": "alternate_version"}
        writer.writerow([row.get(k) if k != "v4_role" else role.get(code, "unconfirmed") for k in header])
    return text.getvalue().encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot", "full"])
    for k in ("pubmed", "comparison", "source", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--pilot-sha256", required=True)
    p.add_argument("--full-sha256")
    p.add_argument("--archive-sha256")
    args = p.parse_args()
    med = json.loads(checked_file(args.pubmed, MED))["by_pmid"]
    source = json.loads(checked_file(args.comparison, SOURCES))["by_pmid"]
    directory = args.source
    pilot = json.loads(checked_file(directory/"pilot.json", args.pilot_sha256))
    plan = json.loads(checked_file(directory/"plan.json", pilot["plan_sha256"]))
    require(plan["source"] == PROVIDER and plan["requested"][0] == pilot["receipt"]["requested"]
            and len(plan["requested"][0]) == 1, "Different prior source or pilot")
    def compare(raw, receipt, selected):
        return compare_page(raw, receipt, selected, plan, source, med)
    first = compare(reopen(directory, pilot["receipt"]), pilot["receipt"], pilot["rows"])
    prefix = {"pubmed_sha256": MED, "openalex_comparison_sha256": SOURCES, "crossref_pilot_sha256": args.pilot_sha256}
    control = encoded({**prefix, "by_pmid": first})
    if args.phase == "pilot":
        publish(args.out/"pilot.json", control, allow_identical=True)
        return
    require((args.out/"pilot.json").read_bytes() == control and args.full_sha256 and args.archive_sha256,
            "Unverified pilot or missing complete-source pins")
    full = json.loads(checked_file(directory/"full.json", args.full_sha256))
    require(full["pilot_sha256"] == args.pilot_sha256 and full["plan_sha256"] == pilot["plan_sha256"]
            and full["pages"][0] == pilot["receipt"] and [r["requested"] for r in full["pages"]] == plan["requested"]
            and not full["outside_selection"] and not plan["outside_selection"], "Incomplete provider cohort")
    rows = {}
    archive_bytes = checked_file(directory/"crossref-registration-responses.zip", args.archive_sha256)
    with ZipFile(io.BytesIO(archive_bytes)) as archive:
        names = {"responses/" + r["sha256"] + ".json" for r in full["pages"]} | {"manifest.json"}
        require(sorted(archive.namelist()) == sorted(names)
                and archive.read("manifest.json") == encoded({"pages": full["pages"]}), "Registry archive differs")
        for index, receipt in enumerate(full["pages"]):
            selected = {k: full["by_doi"][k] for k in receipt["requested"]}
            require(all(type(v["page"]) is int and v["page"] == index for v in selected.values()), "Page index differs")
            raw = archive.read("responses/" + receipt["sha256"] + ".json")
            parsed = compare(raw, receipt, selected)
            require(not set(rows).intersection(parsed), "Repeated PMID")
            rows.update(parsed)
    require(len(rows) == 87 and len(full["by_doi"]) == len(plan["pmids"]) == 87
            and {r["openalex_doi"] for r in rows.values()} == full["by_doi"].keys() == plan["pmids"].keys()
            and all(rows[uid] == r for uid, r in first.items()), "Final cohort or pilot differs")
    result = {**prefix, "crossref_full_sha256": args.full_sha256, "crossref_archive_sha256": args.archive_sha256,
              "pilot_sha256": digest(control),
              "disposition_counts": dict(Counter(r["disposition"] for r in rows.values())), "by_pmid": rows}
    publish(args.out/"full.json", encoded(result), allow_identical=True)
    publish(args.out/"doi-roles.tsv", roles_tsv(rows), allow_identical=True)


if __name__ == "__main__":
    main()
