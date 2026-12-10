"""Compare #756's remaining historical titles to selected Crossref metadata, 2026-12-10.

Read the frozen native-citation and occurrence reports plus the original API bytes.
Print the exact anonymous request or write the private bibliographic identity map.
"""

import argparse
import base64
import html
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

from audit_microbedecoder_literature_citations_20261210 import ORIGINALS, citation_text
from nonblind_six_axis_coverage_20261209 import private_readback
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_retained_citation_titles_20261210 import checked

TITLES_SHA = "6166e8fc5d0b9ff490253af425b5cd73e7dc09158a0ce0925553f82852804e9d"
COHORT_SHA = "d31f562aca4f2ab0b2fd6b86e0a205b4dabb388b8c8c1e9d89c5469cbd142086"
FIELDS = (
    "DOI,title,subtitle,author,container-title,volume,issue,page,article-number,"
    "published-print,published-online,type,relation,update-to"
)
SOURCE = "https://api.crossref.org/works"
PILOT_RESULT = "e7a4005221d0f5ec54c2d9b83dcbcd757f6bee7b87cbb8854f0cd5047578368b"
RESPONSES = {
    "pilot": "cd4934be32f450b0cf84bbec153f91e9c1c3337588084ac34b149545a6ac9094",
    "remainder": "a7276c6949d1cd34ff5bfdaa04015d241954462db22a8beae366090690b42e0d",
}


def normalized(value):
    text = re.sub(r"<[^>]+>", " ", html.unescape(value))
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[^\W_]+", text))


def request_url(keys):
    return (
        SOURCE
        + "?"
        + urlencode(
            {
                "filter": ",".join("doi:" + key for key in keys),
                "rows": len(keys),
                "select": FIELDS,
            }
        )
    )


def records(response, keys):
    message = response["message"]
    items = message["items"]
    rows = {r["DOI"].lower(): r for r in items}
    if (
        response.get("status") != "ok"
        or response.get("message-type") != "work-list"
        or message["total-results"] != len(items)
        or len(rows) != len(items)
        or not rows.keys() <= set(keys)
    ):
        raise ValueError("Incomplete, duplicate or unrequested Crossref records")
    return rows


def enrolled_citation(physical, assignment, candidate):
    raw = base64.b64decode(physical["fields"]["source_citation_base64"], validate=True)
    if (
        digest(raw) != assignment["native_citation_sha256"]
        or citation_text(raw) != candidate["native_reference"]
        or any(physical[name] != assignment[name] for name in ("occurrence_id", "row_sha256"))
    ):
        raise ValueError("Historical source citation binding mismatch")
    return raw


def compare(candidate, record):
    if record is None:
        return {"outcome": "not_returned"}
    titles = record.get("title", [])
    if len(titles) != 1:
        return {"outcome": "missing_or_ambiguous_title", "provider_record": record}
    title = normalized(" ".join([titles[0], *record.get("subtitle", [])]))
    native = normalized(candidate["native_reference"])
    years = sorted(
        {
            str(record[k]["date-parts"][0][0])
            for k in ("published-print", "published-online")
            if record.get(k)
        }
    )
    authors = [a["family"] for a in record.get("author", []) if a.get("family")]
    first_author = normalized(authors[0]) if authors else ""
    first_page = (record.get("page") or record.get("article-number") or "").split("-")[0]
    anchors = {
        "title_in_native_reference": bool(title) and f" {title} " in f" {native} ",
        "year_in_native_reference": any(year in native.split() for year in years),
        "first_author_in_native_reference": bool(first_author)
        and f" {first_author} " in f" {native} ",
        "volume_in_native_reference": bool(record.get("volume"))
        and str(record["volume"]) in native.split(),
        "first_page_or_article_in_native_reference": bool(first_page)
        and normalized(first_page) in native.split(),
        "title_equals_historical_title": title == normalized(candidate["historical_matched_title"]),
    }
    coauthors = sorted({a for a in authors[1:] if f" {normalized(a)} " in f" {native} "})
    if re.match(r"^(corrigendum|erratum|correction|retraction|withdrawal)\b", title) or record.get(
        "update-to"
    ):
        outcome = "notice_or_update_requires_review"
    elif record.get("type") != "journal-article":
        outcome = "resource_type_requires_review"
    elif any(record.get("relation", {}).values()):
        outcome = "registered_relationship_requires_review"
    elif all(
        anchors[k]
        for k in (
            "title_in_native_reference",
            "year_in_native_reference",
            "first_author_in_native_reference",
        )
    ):
        outcome = "matching_title_author_year"
    elif (
        all(
            anchors[k]
            for k in (
                "title_in_native_reference",
                "year_in_native_reference",
                "volume_in_native_reference",
                "first_page_or_article_in_native_reference",
            )
        )
        and len(coauthors) >= 2
    ):
        outcome = "matching_title_coauthors_year_volume_page"
    else:
        outcome = "bibliographic_variation_requires_review"
    return {
        "outcome": outcome,
        "anchors": anchors,
        "matching_coauthors": coauthors,
        "provider_record": record,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title-map", type=Path, required=True)
    parser.add_argument("--cohort", type=Path, required=True)
    parser.add_argument("--originals", type=Path, required=True)
    parser.add_argument("--part", choices=["pilot", "remainder"], required=True)
    parser.add_argument("--response", type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    candidates = {
        r["historical_candidate_doi"]: r
        for r in json.loads(checked(args.title_map, TITLES_SHA))["rows"]
        if r["disposition"] == "outside_independent_title_sources"
    }
    all_keys = sorted(candidates)
    keys = all_keys[:1] if args.part == "pilot" else all_keys[1:]
    originals = json.loads(checked(args.cohort, COHORT_SHA))["rows"]
    if (
        len(all_keys) != 12
        or sum(c["historical_assigned_occurrences"] for c in candidates.values()) != 89
    ):
        raise ValueError("Unexpected remaining title population")
    url = request_url(keys)
    if args.response is None and args.out is None and args.verified_pilot is None:
        print(url)
        return
    if not all((args.response, args.out)):
        parser.error("pass the response and output path together")
    items = records(json.loads(checked(args.response, RESPONSES[args.part])), keys)
    source_rows = {r["row_number"]: r for r in json.loads(checked(args.originals, ORIGINALS))}
    rows = []
    if args.part == "remainder":
        if not args.verified_pilot:
            parser.error("the complete report requires a verified pilot")
        pilot = json.loads(checked(args.verified_pilot, PILOT_RESULT))
        rows.extend(pilot["rows"])
    for key in keys:
        c = candidates[key]
        selected = []
        citations = set()
        for r in originals:
            if key not in r["doi_keys"] or r["route"] != "historical_candidate":
                continue
            if list(r["doi_keys"]) != [key]:
                raise ValueError("Ambiguous historical DOI assignment")
            citations.add(enrolled_citation(source_rows[r["ordinal"]], r, c))
            selected.append({name: r[name] for name in ("ordinal", "occurrence_id", "row_sha256")})
        if (
            len({r["ordinal"] for r in selected}) != len(selected)
            or len(selected) != c["historical_assigned_occurrences"]
        ):
            raise ValueError("Original occurrence multiplicity changed")
        if len(citations) != 1:
            raise ValueError("Originals do not have identical raw citation bytes")
        raw = citations.pop()
        rows.append(
            {
                "doi": key,
                "historical_source": c,
                "native_citation_sha256": digest(raw),
                "native_citation_base64": base64.b64encode(raw).decode("ascii"),
                "registry_response_sha256": RESPONSES[args.part],
                "originals": selected,
                **compare(c, items.get(key)),
            }
        )
    report = {
        "source_sha256": {
            "prior_titles": TITLES_SHA,
            "prior_cohort": COHORT_SHA,
            "originals": ORIGINALS,
            "response": RESPONSES[args.part],
        },
        "request_url": url,
        "rows": rows,
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "distinct_originals": len({o["ordinal"] for r in rows for o in r["originals"]}),
    }
    if args.part == "remainder":
        report["pilot_result_sha256"] = PILOT_RESULT
    data = encoded(report)
    save_once(args.out, data)
    private_readback(args.out, data)


if __name__ == "__main__":
    main()
