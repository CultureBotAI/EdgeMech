"""Reconcile registry article roles using same-item PubMed vernacular titles and coordinates.

2026-12-11, EdgeMech #321. Read pinned private Crossref/PubMed metadata and
optional, separately reviewed work-specific notes. Emit one traceable role per work.
"""

import argparse
import io
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_registry_article_roles_20261211 import compare_values, roles_tsv
from compare_residual_openalex_bibliography_20261211 import page_range
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def native_summary(archive, pages, uid):
    (p,) = [page for page in pages if uid in page["requested"]]
    raw = archive.read(p["member"])
    require(len(raw) == p["bytes"] and digest(raw) == p["sha256"], "PubMed response pin differs")
    item = json.loads(raw)["result"][uid]
    require(item["uid"] == uid and [i["value"] for i in item["articleids"] if i["idtype"] == "pubmed"] == [uid]
            and not any(i["idtype"] == "doi" for i in item["articleids"]), "Different native PMID or DOI scope")
    return item, p["sha256"]


def literal_coordinates(doi, med):
    """Read volume, issue and pages in the documented PJPS registration format."""
    parts = doi.split("/")
    if len(parts) != 7 or parts[:2] != ["10.36721", "pjps"]:
        return False
    if not re.fullmatch(r"(?:[0-9]{2}\.[0-9]{2}\.)?[0-9]{4}", parts[4]):
        return False
    if not re.fullmatch(r"[0-9]+(?:-[0-9]+)?", parts[5]):
        return False
    last = re.fullmatch(r"(\d+)-(\d+)", parts[-1])
    first_page, last_page = page_range(med["pages"])
    if not (last and first_page.isdecimal() and last_page.isdecimal() and med["volume"].isdecimal()):
        return False
    issue = re.fullmatch(r"(\d+)(?:\s+Suppl)?", med["issue"], re.I)
    if not issue:
        return False
    actual_issue = parts[3].lower()
    expected_issue = issue[1] + ("(sup)" if "suppl" in med["issue"].casefold() else "")
    return (parts[2] == med["volume"] and actual_issue == expected_issue
            and (int(last[1]), int(last[2])) == (int(first_page), int(last_page)))


def resolve(row, native, page_sha, exception=None):
    revised = dict(row, pubmed_response_sha256=page_sha)
    if "registry_evidence" not in row:
        require(not exception, "Override without registry evidence")
        return revised
    evidence, uid = row["registry_evidence"], row["pmid"]
    med = evidence["pubmed_fields"]
    require(all(native[k] == v for k, v in med.items()) and native["uid"] == uid, "Different PubMed fields")
    vernacular = compare_values([native["vernaculartitle"]], evidence["registered_titles"])
    fields = evidence["fields"]
    revised.update(vernacular_title=vernacular, vernacular_present=bool(native["vernaculartitle"]))
    suffix = literal_coordinates(row["openalex_doi"], med)
    article_no = bool(evidence["article_number"]) and str(evidence["article_number"]) == page_range(med["pages"])[0]
    revised.update(literal_doi_coordinates_agree=suffix, registered_article_number_equals_start_page=article_no)
    if row["disposition"] in {"primary_article_verified", "alternate_version_or_deposit"}:
        require(not exception, "Override of already confirmed role")
        return revised
    same_journal = fields["issn"] == "agree" and fields["year"] == "agree" and evidence["registry_type"] == "journal-article"
    plain = not evidence["relations"]
    same_title = fields["title"] == "agree" or vernacular == "agree"
    if same_journal and plain and same_title and (suffix or article_no):
        require(all(fields[k] != "differ" for k in ("volume", "issue", "first_page", "last_page"))
                and (suffix or fields["volume"] == fields["issue"] == "agree"), "Contradictory source coordinates")
        revised["disposition"] = "primary_article_verified"
        where = ("The literal registered DOI also contains the PubMed volume, issue and page range." if suffix else
                 "Registered volume and issue match; the registered article number equals the PubMed first page.")
        revised["reason"] = "Registered journal article agrees on title, serial and year. " + where
    elif exception:
        require(same_journal and plain and exception["doi"] == row["openalex_doi"] and exception["pmid"] == uid
                and exception["crossref_response_sha256"] == row["evidence_sha256"] and exception["pubmed_response_sha256"] == page_sha
                and exception["prior_status"] == row["disposition"]
                and exception["disposition"] == "primary_article_verified"
                and isinstance(exception["reason"], str) and exception["reason"].strip(),
                "Individual decision differs from its sources")
        revised["disposition"] = exception["disposition"]
        revised["reason"] = exception["reason"]
        revised["individual_readback"] = True
    elif vernacular == "agree" and fields["issn"] == "differ":
        revised["reason"] = "Vernacular title agrees; supplied serial identifiers differ."
    else:
        conflicts = [label for label, state in fields.items() if label != "original_title" and state == "differ"]
        if conflicts:
            revised["reason"] = "Independent metadata differ on " + ", ".join(conflicts) + "."
    return revised


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot","full"])
    for k in ("strict-dir","archive","out"):
        p.add_argument("--"+k, type=Path, required=True)
    for k in ("strict-pilot-sha","archive-sha","strict-full-sha","exception-sha"):
        p.add_argument("--"+k)
    p.add_argument("--exceptions",type=Path)
    args = p.parse_args()
    if (args.exceptions is None) != (args.exception_sha is None):
        p.error("--exceptions and --exception-sha must be supplied together")
    raw_archive = checked_file(args.archive,args.archive_sha)
    first = json.loads(checked_file(args.strict_dir/"pilot.json",args.strict_pilot_sha))["by_pmid"]
    with ZipFile(io.BytesIO(raw_archive)) as archive:
        pages = json.loads(archive.read("manifest.json"))["pages"]
        (uid, strict), = first.items()
        summary, sha = native_summary(archive,pages,uid)
        control = encoded({"strict_pilot_sha256":args.strict_pilot_sha,"pubmed_archive_sha256":args.archive_sha,
                           "row":resolve(strict,summary,sha)})
        if args.phase == "pilot":
            publish(args.out/"pilot.json", control, allow_identical=True)
            return
        require((args.out/"pilot.json").read_bytes()==control,"Earlier pilot differs")
        full = json.loads(checked_file(args.strict_dir/"full.json",args.strict_full_sha))
        require(full["pilot_sha256"] == args.strict_pilot_sha and full["by_pmid"][uid] == strict,
                "Strict projection or control differs")
        exceptions = json.loads(checked_file(args.exceptions,args.exception_sha)) if args.exceptions else {}
        results = {}
        for key,row in full["by_pmid"].items():
            summary, sha = native_summary(archive,pages,key)
            results[key]=resolve(row,summary,sha,exceptions.get(key))
        require(results[uid] == json.loads(control)["row"] and {k for k,v in results.items() if v.get("individual_readback")} == set(exceptions),
                "Pilot or finite exception set differs")
        result = {"strict_sha256":args.strict_full_sha, "archive_sha256":args.archive_sha,
                  "pilot_sha256":digest(control), "exception_sha256":args.exception_sha, "by_pmid":results,
                  "counts":dict(Counter(r["disposition"] for r in results.values()))}
        publish(args.out/"full.json",encoded(result),allow_identical=True)
        publish(args.out/"doi-roles.tsv",roles_tsv(results),allow_identical=True)


if __name__ == "__main__":
    main()
