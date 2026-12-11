"""Compare retained mEDRA CSL fields to pinned PubMed ESummary records (#321, 2026-12-11).

The independent projection preserves coordinates, byline order and explicit
publication relationships. Reads retained metadata only.
"""

import argparse
import io
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_registry_article_roles_20261211 import (
    RELATIONS_TO_ORIGINAL,
    compare_values,
    registration_evidence,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

NCBI = "072061589518f875d6b8fd99f2e037f9332ec362d021b4210b152e8217eb2421"


def sequence(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def clean_name(name):
    normalized = unicodedata.normalize("NFKD", name.casefold())
    return "".join(c for c in normalized if c.isalnum())


def csl_name(author):
    if author.get("literal"):
        return clean_name(author["literal"])
    family = " ".join(author.get(k) or "" for k in ("non-dropping-particle", "family")).strip()
    given = author.get("given") or ""
    initials = "".join(word[0] for word in re.findall(r"[^\W\d_]+", given))
    # Some depositors supply MEDLINE-style uppercase initials rather than full names.
    if given.isascii() and given.isupper() and given.isalpha() and len(given) <= 3:
        initials = given
    return clean_name(family + initials + (author.get("suffix") or ""))


def byline_evidence(native, supplied):
    csl = [csl_name(a) for a in supplied]
    ncbi = [clean_name(a["name"]) for a in native]
    if not ncbi or not csl:
        state = "missing"
    elif csl == ncbi:
        state = "ordered_names_agree"
    elif sorted(csl) == sorted(ncbi):
        state = "same_names_different_order"
    else:
        state = "names_differ"
    return {"state": state, "registered_author_count": len(csl), "pubmed_author_count": len(ncbi),
            "matching_positions": [i for i, (a, b) in enumerate(zip(ncbi, csl), 1) if a == b]}


def comparison(native, csl):
    registry = dict(csl, type=csl.get("type"))
    for key in ("title", "original-title", "container-title", "ISSN"):
        registry[key] = sequence(csl.get(key))
    if not isinstance(registry.get("issued"), dict) or not isinstance(registry["issued"].get("date-parts"), list):
        registry.pop("issued", None)
    if type(registry.get("page")) is int:
        registry["page"] = str(registry["page"])
    med = {k: native[k] for k in ("uid", "title", "fulljournalname", "source", "pubdate", "volume",
                                   "issue", "pages", "issn", "essn")}
    evid = registration_evidence(med, registry)
    fields = evid["fields"]
    fields["abbreviated_venue"] = compare_values([native["source"]], sequence(csl.get("container-title-short")))
    fields["vernacular_title"] = compare_values([native["vernaculartitle"]], registry["title"])
    evid["ordered_byline"] = byline_evidence(native["authors"], csl.get("author") or [])
    evid["registered_author_fields"] = csl.get("author")
    evid["pubmed_author_fields"] = native["authors"]
    evid["registered_type"] = csl.get("type")
    evid["registered_issued"] = csl.get("issued")
    evid["registered_published"] = csl.get("published")
    evid["version_fields"] = {k: csl[k] for k in ("edition", "version", "relation") if k in csl}
    return evid


def decide(evidence):
    fields = evidence["fields"]
    byline = evidence["ordered_byline"]["state"]
    venue = fields["issn"] == "agree" or (fields["issn"] == "missing" and
            "agree" in (fields["venue"], fields["abbreviated_venue"]))
    title = "agree" in (fields["title"], fields["vernacular_title"])
    source = evidence["version_fields"]
    relations = source.get("relation")
    if (isinstance(relations, dict) and any(relations.get(k) for k in RELATIONS_TO_ORIGINAL)
            and title and venue and fields["year"] == "agree" and byline == "ordered_names_agree"):
        return "alternate_version_or_deposit", ["explicit_registered_relation_to_original"]
    reasons = []
    if evidence["registered_type"] != "article-journal":
        reasons.append("registered_type_is_not_journal_article")
    if any(source.values()):
        reasons.append("explicit_version_or_relation_requires_readback")
    if not title:
        reasons.append("title_" + fields["title"])
    if not venue:
        reasons.append("venue_or_serial_unconfirmed")
    if byline != "ordered_names_agree":
        reasons.append(byline)
    if fields["year"] != "agree":
        reasons.append("year_" + fields["year"])
    reasons.extend(key + "_differ" for key in ("volume", "issue", "first_page", "last_page")
                   if fields[key] == "differ")
    if reasons:
        return "unresolved", reasons
    return "primary_article_verified", ["registered_article_title_ordered_byline_venue_and_year_agree"]


def compare_row(row, raw, ncbi):
    uid, doi = ncbi["pmid"], ncbi["openalex_doi"]
    require((uid, doi, digest(raw)) == (row["openalex_linked_pmid"], row["requested_doi"], row["sha256"])
            and type(row["number"]) is int and row["source_member"] == f"responses/{row['number']}.json",
            "Different response body, locator or PubMed item")
    result = {"doi": doi, "pmid": uid, "source_member": row["source_member"], "source_sha256": row["sha256"],
              "pubmed_response_sha256": ncbi["pubmed_response_sha256"], "pubmed_pointer": ncbi["pubmed_response_pointer"]}
    if row["state"] not in {"article_metadata", "other_registered_type"}:
        fields = row["source_fields"]
        if fields:
            observed = json.loads(raw)
            require(all(key in observed and encoded(observed[key]) == encoded(value) for key, value in fields.items()),
                    "Incomplete source projection differs from response")
        return {**result, "disposition": "unresolved", "reasons": [row["state"]],
                "http_status": row["http_code"], "reported_fields": fields}
    csl = json.loads(raw)
    require(isinstance(csl.get("DOI"), str) and csl["DOI"].casefold() == doi
            and all(key in csl and encoded(csl[key]) == encoded(value) for key, value in row["source_fields"].items()),
            "Different CSL registration or source fields")
    evidence = comparison(ncbi["pubmed"], csl)
    disposition, reasons = decide(evidence)
    return {**result, "disposition": disposition, "reasons": reasons, "comparison": evidence}


def run(args):
    ncbi = json.loads(checked_file(args.source / "ncbi-sidecar/full.json", NCBI))["rows"]
    prior = json.loads(checked_file(args.source / "pilot.json", args.pilot_sha))
    row = prior["row"]
    require(row["number"] == 0 and row["source_member"] == "responses/0.json", "Different source control")
    raw = checked_file(args.source / row["source_member"], row["sha256"])
    pilot_result = compare_row(row, raw, ncbi[0])
    control = encoded({"pubmed_sha256": NCBI, "source_pilot_sha256": args.pilot_sha, "row": pilot_result})
    args.out.mkdir(mode=0o700, exist_ok=True, parents=True)
    if args.phase == "pilot":
        publish(args.out / "pilot.json", control, allow_identical=True)
        return
    require((args.out / "pilot.json").read_bytes() == control and args.full_sha and args.archive_sha,
            "Need matching persisted pilot and full source pins")
    full = json.loads(checked_file(args.source / "full.json", args.full_sha))
    require(full["pilot_sha256"] == args.pilot_sha and full["rows"][0] == row and len(full["rows"]) == len(ncbi) == 27,
            "Different source control or cohort")
    with ZipFile(io.BytesIO(checked_file(args.source / "medra-article-metadata.zip", args.archive_sha))) as archive:
        require(sorted(archive.namelist()) == sorted(["manifest.json", *(f"responses/{i}.json" for i in range(27))])
                and digest(archive.read("manifest.json")) == full["manifest_sha256"], "Different source archive")
        rows = []
        for i, (report_row, native) in enumerate(zip(full["rows"], ncbi, strict=True)):
            require(report_row["number"] == i, "Registration index differs")
            rows.append(compare_row(report_row, archive.read(report_row["source_member"]), native))
    require(encoded(rows[0]) == encoded(pilot_result), "First work differs")
    result = {"pubmed_sha256": NCBI, "source_full_sha256": args.full_sha, "source_archive_sha256": args.archive_sha,
              "pilot_sha256": digest(control), "counts": dict(Counter(r["disposition"] for r in rows)), "rows": rows}
    publish(args.out / "full.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pilot-sha", required=True)
    parser.add_argument("--full-sha")
    parser.add_argument("--archive-sha")
    run(parser.parse_args())
