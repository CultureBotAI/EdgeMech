"""Compare article-owned registration fields to a frozen PubMed search plan.

EdgeMech #321, 2026-12-12. Use pilot first, then full with the digest of the
reopened pilot report. --fetch permits anonymous serial requests only for
uncached planned pages. Without it, every comparison is an offline replay.
"""

import argparse
import csv
import io
import json
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_residual_openalex_bibliography_20261211 import folded, page_range
from crossref_bibliographic_search_page_20261212 import (
    IDENTITY_FIELDS,
    read_page,
    request_url,
    source_archive,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PLANS = {
    # SHA-256, distinct works, native bibliography positions, pilot PMID.
    "pii": ("f36e36e3c9d9324b59b1a2e203ddfc90a32c9a9c68b45f123632a20684986021", 73, 95, "6502004"),
    "recurrent": ("03f890e74fd0af1a59ccf1c7aea2bdd8e6c0caf68a4ed8decdbae3ac4bd6b93d", 127, 311, "9345789"),
    "case-linked": ("e049ffc4b2ff6bfa64a8ca0b1a27ae24d457b7f5fc115219c5dcc639d034e0de", 40, 40, "11558277"),
}
RECOVERY_PMID = "2463459"
# SHA-256 of the filename-sorted sha256sum list of the eleven saved transfer envelopes.
RECOVERY_PREFIX_SHA256 = "d7cedc94c53816d4f53bbd31eb042e5281dced9a5140dc8a7dcbeac672ca3826"
DOI = re.compile(r"10\.[0-9]{4,9}/[^\s]+", re.I)
ELSEVIER = re.compile(r"S?([0-9]{7}[0-9X](?:[0-9]{2}|\([0-9]{2}\))[0-9]{5}-?[0-9X])")


def compare(left, right, norm=folded):
    a = {norm(x) for x in left if x and norm(x)}
    b = {norm(x) for x in right if x and norm(x)}
    return "agree" if a & b else ("differ" if a and b else "missing")


def pii_key(value):
    """Accept punctuation variants for the typed 16-character serial PII structure only."""
    text = value.strip().upper()
    match = ELSEVIER.fullmatch(text)
    if not match:
        match = ELSEVIER.fullmatch(text[:5] + text[6:]) if re.match(r"^S[0-9]{4}-", text) else None
    if not match and re.match(r"^[0-9]{4}-", text):
        match = ELSEVIER.fullmatch(text[:4] + text[5:])
    return re.sub("[()-]", "", match[1]) if match else value.strip()


def surname(value):
    return "".join(c for c in unicodedata.normalize("NFKD", folded(value)) if c.isalnum())


def initials(given):
    words = re.findall(r"[^\W\d_]+", given, re.UNICODE)
    # Registry authors often deposit two or three undelimited uppercase initials.
    if len(words) == 1 and words[0].isupper() and len(words[0]) <= 3:
        return surname(words[0])
    return surname("".join(w[0] for w in words))


def ordered_byline(pub, cross):
    expected = [(surname(a.get("LastName")), surname(a.get("Initials"))) for a in pub]
    actual = [(surname(a.get("family", "")), initials(a.get("given") or "")) for a in cross]
    if not expected or not actual or any(not family for family, _ in expected + actual):
        return "missing"
    if [a[0] for a in expected] != [a[0] for a in actual]:
        return "differ"
    if any(not i for _, i in expected + actual):
        return "missing"
    return "agree" if expected == actual else "differ"


def evaluate(row, item, index):
    native = row["efetch"]
    doi = item["DOI"]
    require(isinstance(doi, str) and DOI.fullmatch(doi), "Missing work-owned DOI")
    dates = [item[k]["date-parts"][0][0] for k in ("issued", "published-print", "published-online")
             if item.get(k, {}).get("date-parts") and item[k]["date-parts"][0]]
    require(all(y is None or type(y) is int for y in dates), "Malformed registration year")
    first, last = page_range(item.get("page") or "")
    native_pages = native["pagination"]
    title = compare([native["title"], native["vernacular_title"]], item.get("title", []))
    # A MED issue can be wholly designated “Pt 6”, with a registry issue of “6”.
    # Only allow this formatting exception when both exact page endpoints agree.
    issue_parts = [re.fullmatch(r"(?:pt\.?\s+)?([1-9]\d*)", str(v or "").strip(), re.I)
                   for v in (native["issue"], item.get("issue"))]
    fields = {
        "title": title, "ordered_byline": ordered_byline(native["authors"], item.get("author", [])),
        "literal_alternative_id": compare(row["pii"]["article_ids"], item.get("alternative-id", []), lambda s: s),
        "original_title": compare([native["title"], native["vernacular_title"]], item.get("original-title", [])),
        "alternative_id": compare(row["pii"]["article_ids"], item.get("alternative-id", []), pii_key),
        "issn": compare([native["issn"], row["esummary"]["essn"]], item.get("ISSN", [])),
        "venue": compare([native["journal"]], item.get("container-title", [])),
        "year": compare([native["date"]["Year"]], dates),
        "volume": compare([native["volume"]], [item.get("volume")]),
        "issue": compare([native["issue"]], [item.get("issue")]),
        "first_page": compare([native_pages.get("StartPage")], [first]),
        "last_page": compare([native_pages.get("EndPage")], [last]),
        "article_number": compare([native_pages.get("StartPage")], [item.get("article-number")]),
    }
    venue = fields["issn"] == "agree" or (fields["issn"] == "missing" and fields["venue"] == "agree")
    pages = fields["first_page"] == "agree" or (fields["first_page"] == "missing" and fields["article_number"] == "agree")
    part_format = all(issue_parts) and issue_parts[0][1] == issue_parts[1][1] and (
        fields["first_page"] == fields["last_page"] == fields["issn"] == "agree")
    fields["issue_part_format_agrees"] = bool(part_format and fields["issue"] == "differ")
    coords = [fields[k] for k in ("volume", "first_page", "last_page")]
    if not part_format:
        coords.append(fields["issue"])
    alternate = any(item.get("relation", {}).get(k) for k in
                    ("is-preprint-of", "is-translation-of", "is-version-of", "is-manuscript-of"))
    strong = (item.get("type") == "journal-article" and not alternate and venue and pages
              and fields["title"] == fields["ordered_byline"] == fields["year"] == fields["volume"] == "agree"
              and "differ" not in coords)
    if not row["pii"]["article_ids"]:
        # The recurrent plan has no identifier to corroborate a partial citation.
        strong = (strong and fields["venue"] != "differ" and fields["first_page"] == "agree"
                  and fields["last_page"] == "agree"
                  and (not native["issue"] or fields["issue"] == "agree" or part_format))
    if strong:
        state = ("confirmed_by_work_owned_pii" if fields["alternative_id"] == "agree"
                 else "strong_bibliographic_corroboration")
    elif (fields["alternative_id"] == "agree" or title == "agree" or fields["original_title"] == "agree"
          or (venue and pages and fields["year"] == fields["volume"] == fields["ordered_byline"] == "agree")):
        state = "unresolved_registration_candidate"
    else:
        state = "rejected_search_hit"
    return {"result_index": index, "doi": doi, "state": state, "fields": fields,
            "source_fields": item}


def measure(row, directory, fetch, *, allow_short_page=False, envelope_hashes=None, explicit_identity=False):
    receipt, raw, items = read_page(directory, row["request"], fetch, allow_short_page=allow_short_page,
                                    envelope_hashes=envelope_hashes, explicit_identity=explicit_identity)
    message = json.loads(raw)["message"]
    query = message["query"]
    query_terms = row["request"]["parameters"]["query.bibliographic"]
    require(type(query["start-index"]) is int and query["start-index"] == 0 and
            query["search-terms"] in (None, query_terms) and
            parse_qs(urlsplit(receipt["effective_url"]).query)["query.bibliographic"] == [query_terms],
            "Returned query coordinates or effective query differ")
    candidates = [evaluate(row, item, i) for i, item in enumerate(items)]
    if explicit_identity:
        # This selector omits registry relationships. Bibliographic matches still need role adjudication.
        for candidate in candidates:
            if candidate["state"] in ("confirmed_by_work_owned_pii", "strong_bibliographic_corroboration"):
                candidate["state"] = "bibliographic_candidate_pending_work_role"
    ids = [c["doi"].lower() for c in candidates]
    require(len(ids) == len(set(ids)), "Repeated DOI within returned page")
    potential = [c for c in candidates if c["state"] != "rejected_search_hit"]
    if len(potential) > 1:
        state = "multiple_registration_candidates"
    elif potential:
        state = potential[0]["state"]
    else:
        state = "no_supported_hit_in_returned_page"
    scope = {}
    if allow_short_page and len(items) < message["items-per-page"]:
        total = message["total-results"]
        expected = min(total, message["items-per-page"])
        missing = expected - len(items)
        status = "short_first_page" if missing else ("reported_zero_results" if total == 0 else "all_reported_results_returned")
        scope = {"page_scope": {"status": status, "requested_rows": int(row["request"]["parameters"]["rows"]),
                 "reported_items_per_page": message["items-per-page"], "reported_total_results": total,
                 "expected_first_page_items": expected, "actual_returned_items": len(items),
                 "first_page_items_unaccounted_for": missing}}
        if missing and not potential:
            state = "no_supported_hit_in_incomplete_first_page"
        elif total == 0:
            state = "provider_reported_zero_results"
    return ({"pmid": row["pmid"], "state": state, **scope,
             "confirmed_doi": potential[0]["doi"] if state == "confirmed_by_work_owned_pii" else None,
             "native_items": row["native_items"], "native_pii": row["pii"], "esummary_sha256": row["esummary_sha256"],
             "esummary_pointer": row["esummary_pointer"], "efetch_sha256": row["efetch_sha256"],
             "efetch_article_zero_based": row["efetch_article_zero_based"], "page": receipt,
             "body_query": query, "candidates": candidates}, raw)


def report_rows(rows):
    stream = io.StringIO()
    writer = csv.writer(stream, dialect="excel-tab", lineterminator="\n")
    scope_columns = ("status", "expected_first_page_items", "actual_returned_items") if any("page_scope" in r for r in rows) else ()
    writer.writerow(["pmid", "native_items", "status", "confirmed_doi", "candidate_dois", "source_sha256",
                     *("page_" + key for key in scope_columns)])
    for r in rows:
        candidates = [c["doi"] for c in r["candidates"] if c["state"] != "rejected_search_hit"]
        writer.writerow([r["pmid"], len(r["native_items"]), r["state"], r["confirmed_doi"],
                         "|".join(candidates), r["page"]["sha256"], *(r.get("page_scope", {}).get(k) for k in scope_columns)])
    return stream.getvalue().encode()


def check_recovery_prefix(envelope_hashes):
    manifest = "".join(f"{envelope_hashes[name]}  {name}\n" for name in sorted(envelope_hashes))
    require(digest(manifest.encode()) == RECOVERY_PREFIX_SHA256, "Different retained recovery envelopes")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "canary", "full", "check-plan"))
    p.add_argument("--cohort", choices=PLANS, default="pii")
    p.add_argument("--plan", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--responses", type=Path, help="Existing response cache; reused offline")
    p.add_argument("--pilot-sha256")
    p.add_argument("--canary-pmid", help="One explicit frozen-plan PMID for a single recovery canary")
    p.add_argument("--canary-sha256", help="Verify the persisted recovery canary before resuming full")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    plan_sha, works, positions_count, pilot_pmid = PLANS[args.cohort]
    plan = json.loads(checked_file(args.plan, plan_sha))
    rows = plan["rows"]
    by_pmid = {r["pmid"]: r for r in rows}
    require(len(rows) == len(by_pmid) == works and pilot_pmid in by_pmid
            and sum(len(r["native_items"]) for r in rows) == positions_count, "Different planned cohort")
    recurrent = args.cohort == "recurrent"
    explicit_identity = args.cohort == "case-linked"
    allow_short = recurrent or explicit_identity
    canary = args.canary_pmid
    if args.phase == "check-plan":
        require(explicit_identity and not args.fetch and not canary and not args.canary_sha256
                and not args.pilot_sha256, "Plan check is offline for explicit identity URLs")
        urls = [request_url(r["request"], explicit_identity=True) for r in rows]
        require(len(set(urls)) == works, "Duplicate explicit identity URL")
        args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
        publish(args.out / "plan-check.json", encoded({"plan_sha256": plan_sha, "works": works,
                "pilot_pmid": pilot_pmid, "selected_fields": list(IDENTITY_FIELDS),
                "ordered_urls_sha256": digest(encoded(urls)), "observed_responses": 0}), allow_identical=True)
        return
    if recurrent and args.fetch and args.phase != "pilot":
        require(canary == RECOVERY_PMID, "Live recovery requires the designated next PMID")
    if args.phase == "full" and canary is not None:
        require(canary == RECOVERY_PMID, "Full recovery requires the designated next PMID")
    if args.phase == "canary" or canary is not None or args.canary_sha256 is not None:
        require(recurrent and canary in by_pmid and canary != pilot_pmid and
                ((args.phase == "canary" and args.canary_sha256 is None) or
                 (args.phase == "full" and args.canary_sha256)), "Specify one planned recovery canary")
    args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory = args.responses or args.out / "responses"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    prefix_hashes = {} if canary == RECOVERY_PMID else None
    pilot, pilot_raw = measure(by_pmid[pilot_pmid], directory, args.fetch and args.phase == "pilot",
                               allow_short_page=allow_short, envelope_hashes=prefix_hashes,
                               explicit_identity=explicit_identity)
    control = encoded({"plan_sha256": plan_sha, "row": pilot})
    if args.phase == "pilot":
        publish(args.out / "pilot.json", control, allow_identical=True)
        return
    require(args.pilot_sha256 and checked_file(args.out / "pilot.json", args.pilot_sha256) == control,
            "Missing or different verified pilot")
    replayed = {pilot_pmid: (pilot, pilot_raw)}
    if canary is not None:
        # Reopen the complete frozen-plan prefix offline. Only the explicitly named
        # work may create a cache entry in the single-unit phase, even on a retry.
        for row in rows:
            if row["pmid"] == canary:
                break
            if row["pmid"] != pilot_pmid:
                replayed[row["pmid"]] = measure(row, directory, False, allow_short_page=True, envelope_hashes=prefix_hashes)
        if canary == RECOVERY_PMID:
            check_recovery_prefix(prefix_hashes)
        replayed[canary] = measure(by_pmid[canary], directory, args.fetch and args.phase == "canary", allow_short_page=True)
        observed, _ = replayed[canary]
        snapshot = encoded({"plan_sha256": plan_sha, "pilot_sha256": digest(control), "row": observed})
        checkpoint = args.out / f"canary-{canary}.json"
        if args.phase == "canary":
            publish(checkpoint, snapshot, allow_identical=True)
            return
        require(checked_file(checkpoint, args.canary_sha256) == snapshot, "Recovery canary differs")
    results = []
    pages = []
    for row in rows:
        if row["pmid"] in replayed:
            result, raw = replayed[row["pmid"]]
        else:
            if args.fetch:
                time.sleep(1.2)
            result, raw = measure(row, directory, args.fetch, allow_short_page=allow_short,
                                  explicit_identity=explicit_identity)
        results.append(result)
        pages.append((result["pmid"], result["page"], raw))
    states = Counter(r["state"] for r in results)
    positions = Counter()
    for r in results:
        positions[r["state"]] += len(r["native_items"])
    archive, manifest = source_archive(pages)
    publish(args.out / "crossref-bibliographic-responses.zip", archive, allow_identical=True)
    publish(args.out / "source-manifest.json", manifest, allow_identical=True)
    full = {"archive_sha256": digest(archive), "source_manifest_sha256": digest(manifest), "plan_sha256": plan_sha, "pilot_sha256": digest(control), "work_states": dict(states),
            "native_position_states": dict(positions), "rows": results,
            "scope": "Crossref registration metadata; native bibliography positions; zero field-owned DOI assignments."}
    if explicit_identity:
        full["source_scope"] = "Registration candidates only. Relationships unmeasured. Zero primary DOI assignments."
    if allow_short and any("page_scope" in r for r in results):
        full["page_scope_note"] = ("Comparison uses actual returned registrations only. A short first page leaves omitted "
                                   "registrations and their ranks unknown. A reported zero describes this provider query.")
    if canary is not None:
        full["recovery_canary"] = {"pmid": canary, "sha256": args.canary_sha256,
                                   "prior_envelopes_manifest_sha256": RECOVERY_PREFIX_SHA256}
    publish(args.out / "full.json", encoded(full), allow_identical=True)
    publish(args.out / "roles.tsv", report_rows(results), allow_identical=True)


if __name__ == "__main__":
    main()
