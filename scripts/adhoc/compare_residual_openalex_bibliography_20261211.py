"""Compare saved same-PMID OpenAlex candidates with frozen PubMed bibliographic metadata.

2026-12-11, EdgeMech #321. Inputs are the verified ESummary field projection,
OpenAlex pilot, report and response archive. Emit private bibliographic comparisons.
"""

import argparse
import html
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

MED = "79ff04bf0158ed6da709d673df1c6be31bcf1e15d47ab3783dc8060c963ebef3"
PILOT = "e491ea756edcfa8c389f64f1f2c56bf7813bb4e4a4ebb9200199232b25e0fa5c"
FULL = "1236c894074abde883d9ea6033fc79d2d0450f997beae01b7dc62fe2dd135d59"
ARCHIVE = "ad5f35129f7df7f6714f065f5874e20de64dffc87ddf2d85227e1c7f1c9e3709"
FIRST = "18652"
CONTROL = "12630905"


def folded(value):
    if value is None:
        return ""
    value = unicodedata.normalize("NFKC", html.unescape(str(value))).casefold()
    value = re.sub(r"</?(?:i|b|u|sup|sub|em|strong)>", "", value)
    return " ".join(re.findall(r"[^\W_]+", value))


def page_range(text):
    """Expand abbreviated numeric end pages only when the prefix and ordering agree."""
    parts = re.split(r"\s*[-–—]\s*", text.strip())
    if len(parts) != 2:
        return (parts[0], "") if len(parts) == 1 else ("", "")
    first, last = parts
    if first.isdecimal() and last.isdecimal() and len(last) < len(first):
        expanded = first[:len(first)-len(last)] + last
        if int(expanded) >= int(first):
            last = expanded
    return first, last


def compare_fields(pubmed, work):
    year = re.match(r"\d{4}", pubmed["pubdate"])
    first, last = page_range(pubmed["pages"])
    biblio = work["biblio"]
    sources = {"title": (pubmed["title"], work["title"]),
               "year": (year[0] if year else "", work["publication_year"]),
               "volume": (pubmed["volume"], biblio.get("volume")),
               "issue": (pubmed["issue"], biblio.get("issue")),
               "first_page": (first, biblio.get("first_page")),
               "last_page": (last, biblio.get("last_page"))}
    statuses = {}
    for field, (left, right) in sources.items():
        left, right = folded(left), folded(right)
        statuses[field] = "missing" if not left or not right else ("agree" if left == right else "differ")
    if "differ" in statuses.values():
        judgement = "candidate_discrepant"
    elif (statuses["title"] == statuses["year"] == "agree"
          and any(statuses[k] == "agree" for k in ("volume", "first_page", "last_page"))):
        judgement = "bibliographically_corroborated"
    else:
        judgement = "candidate_insufficient"
    return statuses, judgement


def project_page(raw, receipt, expected, summaries):
    require(digest(raw) == receipt["sha256"], "Source response hash differs")
    page = json.loads(raw)
    requested = receipt["requested"]
    require(set(requested) == expected.keys() and len(requested) == len(expected)
            and type(page["meta"]["count"]) is int and page["meta"]["count"] == len(page["results"])
            and "error" not in page, "Incomplete source request or response")
    matches = {uid: [] for uid in requested}
    for position, work in enumerate(page["results"]):
        ids = work["ids"]
        pmid = re.fullmatch(r"https?://pubmed\.ncbi\.nlm\.nih\.gov/([1-9]\d*)/?", ids["pmid"])
        require(pmid and pmid[1] in matches and ids["openalex"] == work["id"], "Different returned work identity")
        uid = pmid[1]
        url = work["doi"]
        doi = None
        if url is not None:
            candidate = re.fullmatch(r"https://doi\.org/(10\.[0-9]{4,9}/\S+)", url, flags=re.I|re.ASCII)
            require(candidate and url == ids.get("doi"), "Discordant source DOI")
            doi = candidate[1].lower()
        else:
            require(ids.get("doi") is None, "Unaccounted typed DOI")
        matches[uid].append((work, {"doi": doi, "result_index": position, "work_doi": url,
                                   "typed_doi": ids.get("doi"), "work": work["id"]}))
    result = {}
    for uid, group in matches.items():
        rows = [r for _, r in group]
        status = ("not_returned" if not rows else "multiple_works" if len(rows) > 1 else
                  "same_work_doi" if rows[0]["doi"] else "no_doi")
        require(expected[uid]["status"] == status and encoded(rows) == encoded(expected[uid]["matches"]),
                "Per-PMID result differs from original response")
        if uid == CONTROL:
            require(status == "same_work_doi" and rows[0]["doi"] == "10.1042/ba20020077"
                    and uid not in summaries, "Off-cohort control differs")
            continue
        pubmed = summaries[uid]
        require(pubmed["uid"] == uid, "Different PubMed UID")
        result[uid] = {"provider_status": status, "source_sha256": receipt["sha256"],
                       "pubmed_source_sha256": pubmed["source_sha256"], "works": []}
        for work, row in group:
            fields, judgement = compare_fields(pubmed["fields"], work)
            if not row["doi"]:
                judgement = "no_provider_doi"
            elif len(group) > 1:
                judgement = "multiple_work_candidates"
            result[uid]["works"].append({"doi": row["doi"], "work": row["work"],
                                         "result_index": row["result_index"], "field_status": fields,
                                         "bibliographic_status": judgement})
    return result


def member(receipt):
    return "responses/" + receipt["sha256"] + ".json"


def candidate_table(rows):
    header = ("pmid", "openalex_work", "openalex_doi", "bibliographic_status",
              "independent_primary_doi_evidence", "doi_spelling_note", "source_response_sha256", "result_index")
    lines = ["\t".join(header)]
    for uid, row in sorted(rows.items(), key=lambda item: int(item[0])):
        for work in row["works"]:
            doi = work["doi"]
            if doi is None:
                continue
            suffix = doi.partition("/")[2]
            note = "none_assigned"
            if doi.startswith("10.5281/zenodo."):
                note = "literal_zenodo_name"
            elif doi.startswith("10.13140/rg."):
                note = "literal_rg_marker"
            elif suffix.isdecimal():
                note = "numeric_suffix"
            elif suffix.startswith(("sut.", "warw.", "de290r-")):
                note = "local_identifier_spelling"
            lines.append("\t".join([uid, work["work"], doi, work["bibliographic_status"],
                                   "unverified_in_compared_sources", note, row["source_sha256"],
                                   str(work["result_index"])]))
    return ("\n".join(lines) + "\n").encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot", "full"])
    for name in ("pubmed", "provider", "out"):
        p.add_argument("--"+name, required=True, type=Path)
    args = p.parse_args()
    summaries = json.loads(checked_file(args.pubmed, MED))["by_pmid"]
    pilot = json.loads(checked_file(args.provider/"pilot.json", PILOT))
    receipt = pilot["receipt"]
    archive_data = checked_file(args.provider/"openalex-work-identifiers.zip", ARCHIVE)
    with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:
        first = project_page(archive.read(member(receipt)), receipt,
                             {**pilot["target"], CONTROL: pilot["control"]}, summaries)
        require(set(first) == {FIRST} and first[FIRST]["works"][0]["field_status"] == dict.fromkeys(
            ["title", "year", "volume", "issue", "first_page", "last_page"], "agree"), "Pilot bibliographic fields differ")
        control = encoded({"pubmed_sha256": MED, "provider_pilot_sha256": PILOT,
                           "archive_sha256": ARCHIVE, "by_pmid": first})
        if args.phase == "pilot":
            publish(args.out/"pilot.json", control, allow_identical=True)
            return
        require((args.out/"pilot.json").read_bytes() == control, "Saved pilot differs")
        full = json.loads(checked_file(args.provider/"full.json", FULL))
        pages = full["pages"]
        require(full["pilot_sha256"] == PILOT and pages[0] == receipt
                and encoded(json.loads(archive.read("manifest.json"))) == encoded({"pages": pages})
                and sorted(archive.namelist()) == sorted(["manifest.json", *map(member, pages)]),
                "Archive inventory, pages or pilot differs")
        rows = {}
        for number, page in enumerate(pages):
            group = {}
            for uid in page["requested"]:
                if uid == CONTROL:
                    require(number == 0, "Repeated off-cohort control")
                    group[uid] = pilot["control"]
                else:
                    item = full["by_pmid"][uid]
                    require(type(item["page"]) is int and item["page"] == number and uid not in rows,
                            "Repeated PMID or wrong page")
                    group[uid] = item
            rows.update(project_page(archive.read(member(page)), page, group, summaries))
        require(rows.keys() == summaries.keys() == full["by_pmid"].keys() and rows[FIRST] == first[FIRST],
                "Incomplete cohort or different pilot")
        counts = Counter(w["bibliographic_status"] for row in rows.values() for w in row["works"] if w["doi"])
        provider = Counter(row["provider_status"] for row in rows.values())
        require(encoded(dict(provider)) == encoded(full["counts"]), "Provider status counts differ")
        report = {"pubmed_sha256": MED, "provider_full_sha256": FULL, "archive_sha256": ARCHIVE,
                  "pilot_sha256": digest(control), "provider_counts": dict(provider),
                  "candidate_class_counts": dict(counts), "by_pmid": rows}
        publish(args.out/"full.json", encoded(report), allow_identical=True)
        publish(args.out/"doi-candidates.tsv", candidate_table(rows), allow_identical=True)


if __name__ == "__main__":
    main()
