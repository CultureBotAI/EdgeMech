"""Compare publisher abstract access for #820's 46 unfilled DOI keys (2026-12-10).

Read the pinned prior registry/index measurements and bounded individual publisher
frontmatter from stdin. Retain the abstract digest and length only. Assemble the
dated per-key inventory offline after checking the two individual receipts.
"""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from bacdive_exception_article_inventory_20261210 import PINS, abstract_digest, encoded, title_key
from bacdive_private_report_20261210 import publish
from check_bacdive_remaining_47_doi_abstracts_20261210 import FIRST, SECOND
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PRIOR = "34f3c760b36e412d32d4a8bf70abc00ddf65ea1831b2b9365061bc8201dec9e4"
BOOK = "10.1007/978-0-387-68572-4"
CONTROLS = {
    FIRST: ("https://www.microbiologyresearch.org/content/journal/ijsem/" + FIRST,
            "* Published Online:"),
    SECOND: ("https://link.springer.com/article/10.1007/BF00305357",
             "This is a preview of subscription content"),
}
CONTROL_RECEIPTS = {
    FIRST: "e266c466f476461b9eafa8c5c7f0e7012e2043e9e82eb392eb69dd4a467ab308",
    SECOND: "25710c6c2ffad0810a2dd86a9bd6e35bea623445135fd3ae51c16ba2ec415a36",
}
ROUTES = {
    "10.1099": ("Microbiology Society", "platform_restricts_programmatic_access",
                ["https://www.microbiologyresearch.org/terms-conditions"]),
    "10.1007": ("Springer Nature", "systematic_site_access_restricted_metadata_api_requires_key",
                ["https://link.springer.com/termsandconditions", "https://dev.springernature.com/subscription/"]),
    "10.1016": ("Elsevier", "metadata_abstract_api_requires_key",
                ["https://dev.elsevier.com/documentation/FullTextRetrievalAPI.wadl",
                 "https://www.elsevier.support/sciencedirect/answer/how-can-i-integrate-sciencedirect-content-into-my-website"]),
    "10.1111": ("Oxford Academic (FEMS Microbiology Letters)", "platform_restricts_automated_access",
                ["https://academic.oup.com/pages/legal-notice",
                 "https://academic.oup.com/femsle/issue/93/2?browseBy=volume"]),
}


def cohort(prior, registry):
    records = json.loads(checked_file(prior, PRIOR))["rows"]
    registered = json.loads(checked_file(registry, PINS["registry"][1]))["records"]
    require(registered[BOOK]["metadata"]["type"] == "book"
            and registered[BOOK]["metadata"]["doi"] == BOOK, "Book identity changed")
    cases = {doi: row for doi, row in records.items() if row["state"] != "exact_work_abstract_returned"}
    require(len(cases) == 46 and set(CONTROLS) <= cases.keys() and BOOK in cases,
            "Unexpected publisher population")
    return cases


def section_receipt(doi, case, observed):
    url, boundary = CONTROLS[doi]
    require(observed["url"] == url and url.lower().endswith("/" + doi)
            and title_key(observed["title"]) in {title_key(t) for t in case["registry_titles"]},
            "Official URL or publisher frontmatter title differs")
    require(datetime.fromisoformat(observed["observed_utc"]).utcoffset() is not None,
            "Missing timestamp offset")
    lines = [line.strip() for line in observed["section_lines"]]
    require(len(lines) >= 3 and lines[0] == "## Abstract" and lines[-1].startswith(boundary),
            "A complete visible abstract requires both publisher boundaries")
    require(not any(line.startswith("#") or line.startswith(boundary) for line in lines[1:-1]),
            "Unexpected section transition")
    plain = " ".join(" ".join(lines[1:-1]).split())
    placeholder = re.fullmatch(r"(?:noabstract(?:is)?(?:available|provided)?|(?:an)?abstract(?:is)?notavailable)"
                               r"(?:forthis(?:article|work|paper))?", title_key(plain))
    require(abstract_digest(plain) and not placeholder and not plain.endswith(("...", "…")),
            "Missing or truncated visible abstract")
    return {"doi": doi, "url": url, "title": observed["title"], "observed_utc": observed["observed_utc"],
            "heading": lines[0], "following_marker": lines[-1], "abstract_sha256": digest(plain.encode()),
            "abstract_characters": len(plain), "normalization": "rendered section lines joined; whitespace collapsed; UTF-8"}


def inventory(cases, controls):
    require(set(controls) == set(CONTROLS), "Both individual publisher receipts are required")
    rows = {}
    for doi, case in cases.items():
        publisher, limit, sources = ROUTES[doi.split("/", 1)[0]]
        evidence = None
        if doi in controls:
            evidence = controls[doi]
            require(evidence["doi"] == doi and evidence["url"] == CONTROLS[doi][0]
                    and title_key(evidence["title"]) in {title_key(t) for t in case["registry_titles"]}
                    and re.fullmatch("[0-9a-f]{64}", evidence["abstract_sha256"])
                    and evidence["abstract_characters"] > 0, "Unusable publisher receipt")
            status = "complete_publisher_abstract_observed"
        elif doi == BOOK:
            status = "book_doi_no_article_abstract_assessed"
        else:
            status = "publisher_abstract_availability_unresolved"
        rows[doi] = {"literal_doi": doi, "registry_titles": case["registry_titles"],
                     "historical_pmid": case["historical_pmid"], "typed_mentions": case["typed_mentions"],
                     "record_local_field_mentions": case["record_local_field_mentions"],
                     "secondary_index_state": case["state"],
                     "secondary_index_receipt_sha256": case["source"]["receipt_sha256"],
                     "publisher": publisher, "publisher_status": status, "publisher_evidence": evidence,
                     "systematic_access_limit": limit, "route_sources": sources}
    return {"as_of_utc_date": "2026-12-10", "previous_report_sha256": PRIOR, "rows": rows,
            "publisher_status_counts": dict(Counter(r["publisher_status"] for r in rows.values())),
            "new_scientific_assessments": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", choices=CONTROLS)
    mode.add_argument("--verified-controls", type=Path, nargs=2, metavar=("FIRST", "SECOND"))
    args = parser.parse_args()
    cases = cohort(args.prior, args.registry)
    if args.capture:
        result = section_receipt(args.capture, cases[args.capture], json.load(sys.stdin))
    else:
        receipts = [checked_file(path, CONTROL_RECEIPTS[doi])
                    for doi, path in zip((FIRST, SECOND), args.verified_controls, strict=True)]
        controls = {item["doi"]: item for item in map(json.loads, receipts)}
        result = inventory(cases, controls)
        result["individual_receipt_sha256"] = {json.loads(raw)["doi"]: digest(raw) for raw in receipts}
    publish(args.out, encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
