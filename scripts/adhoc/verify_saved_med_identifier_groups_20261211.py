"""Independently check a saved MED comparison for EdgeMech #321, 2026-12-11.

Read the local PMID-only roster, literal DOI keys and API responses. Verify
request membership and recompute provider identifiers. Save aggregate counts.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from bacdive_private_report_20261210 import publish
from verify_bacdive_citation_sidecars_20261208 import require

ITEMS = "6bdb20085dac1d41e56597451589bdbd24e27739f8eb94f0545da36157286be6"
ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
ATTRIBUTIONS = "d03e15ebc444c342fb1cad9d8eed42599fbb51d492d347a4a9d8b9afd358531d"
RETAINED = "e01a1cc59b7558ba4cce49c7dd294df8d8c811272fd03a33eb85ed1f0babc903"
LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def pinned(path, sha):
    content = path.read_bytes()
    require(hashlib.sha256(content).hexdigest() == sha, f"Wrong digest for {path.name}")
    return content


def record_hits(page, wanted):
    hits = {}
    for obj in page["resultList"]["result"]:
        if obj["source"] == "MED" and obj["id"] in wanted:
            pmid = obj["id"]
            require(
                obj["pmid"] == pmid and pmid not in hits,
                "Missing, duplicate or conflicting MED identity",
            )
            hits[pmid] = obj.get("doi")
    return hits


def verify_page(stored, group, response_dir, *, positive_control=None):
    require(stored["requested"] == group and 1 <= len(group) <= 100, "Requested group differs")
    url = urlsplit(stored["url"])
    require(
        url.scheme == "https"
        and url.netloc == "www.ebi.ac.uk"
        and url.path == "/europepmc/webservices/rest/search"
        and not url.fragment,
        "Unexpected API source",
    )
    query = "SRC:MED AND (" + " OR ".join("EXT_ID:" + p for p in group) + ")"
    params = parse_qs(url.query, strict_parsing=True, keep_blank_values=True)
    require(
        params
        == {
            "query": [query],
            "resultType": ["lite"],
            "format": ["json"],
            "pageSize": [str(len(group))],
        },
        "URL query differs",
    )
    filename = hashlib.sha256(stored["url"].encode()).hexdigest() + ".json"
    require(stored["file"] == filename, "Response name differs")
    page = json.loads(pinned(response_dir / filename, stored["sha256"]))
    request = page["request"]
    require(
        request["queryString"] == query
        and request["resultType"] in {"lite", "LITE"}
        and type(request["pageSize"]) is int
        and request["pageSize"] == len(group),
        "Provider request echo differs",
    )
    hits = record_hits(page, set(group))
    require(
        type(page["hitCount"]) is int
        and len(hits) == page["hitCount"] == len(page["resultList"]["result"])
        and sorted(hits, key=int) == stored["returned"],
        "Wrong response membership",
    )
    require(positive_control is None or positive_control in hits, "Positive control did not return its PMID")
    return hits


def verify(args):
    report = json.loads(pinned(args.report, args.report_sha256))
    require(
        report["source_items_sha256"] == ITEMS
        and report["literal_roster_sha256"] == ROSTER
        and report["retained_manifest_sha256"] == RETAINED,
        "Report sources differ",
    )
    items = json.loads(gzip.decompress(pinned(args.items, ITEMS)))["rows"]
    desired = {p for item in items for p in item["pmids"]}
    roster = set(gzip.decompress(pinned(args.roster, ROSTER)).decode().splitlines())
    require(len(desired) == 1478 and len(roster) == 84671, "Source denominators differ")
    prior = {
        r["source_pmid"]: r["attributed_doi"].translate(LOWER)
        for r in json.loads(pinned(args.attributions, ATTRIBUTIONS))
    }
    require(
        {(p, doi) for p, doi in prior.items()}
        == {
            (a["pmid"], a["external_doi"].translate(LOWER))
            for item in items
            for a in item["external_attributions"]
        },
        "Earlier external attributions differ",
    )
    saved = defaultdict(dict)
    for line in pinned(args.retained, RETAINED).decode().splitlines():
        sha, name = line.split("  ", 1)
        for p, value in record_hits(json.loads(pinned(Path(name), sha)), desired).items():
            saved[p][sha] = value
    control = args.control
    require(
        control == report["pilot_pmid"] and control in desired and control not in saved,
        "Wrong pilot",
    )
    groups = [[control]]
    remaining = sorted(desired - saved.keys() - {control}, key=int)
    selected = {control} if args.pilot else desired
    if not args.pilot:
        groups.extend(remaining[i : i + 100] for i in range(0, len(remaining), 100))
    require(len(groups) == len(report["pages"]), "Page count differs")
    for page, group in zip(report["pages"], groups, strict=True):
        hits = verify_page(page, group, args.report.parent / "responses",
                           positive_control=control if group == [control] else None)
        for pmid, value in hits.items():
            saved[pmid][page["sha256"]] = value
    require(set(report["by_pmid"]) == selected, "Reported PMID roster differs")
    summary, unique_keys, old_roles = Counter(), set(), Counter()
    for pmid in selected:
        evidence = saved[pmid]
        keys, malformed = set(), []
        for pin, raw in evidence.items():
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                continue
            if isinstance(raw, str) and re.fullmatch(r"10\.[0-9]{4,9}/\S+", raw.strip()):
                keys.add(raw.strip().translate(LOWER))
            else:
                malformed.append(pin)
        if not evidence:
            status = "no_returned_med_record"
        elif malformed:
            status = "malformed_reported_doi"
        elif not keys:
            status = "med_without_reported_doi"
        elif len(keys) == 1:
            status = "one_reported_doi"
            unique_keys.update(keys)
        else:
            status = "multiple_reported_doi_keys"
        expected = {
            "med_doi_by_response_sha256": evidence,
            "normalized_reported_dois": sorted(keys),
            "status": status,
            "malformed_doi_response_sha256": sorted(malformed),
            "keys_in_literal_bacdive_roster": sorted(keys & roster),
            "previous_external_attributions": [prior[pmid]] if pmid in prior else [],
        }
        require(
            json.dumps(expected, sort_keys=True)
            == json.dumps(report["by_pmid"][pmid], sort_keys=True),
            "Raw provider evidence or derived work identity differs",
        )
        summary[status] += 1
        if pmid in prior:
            old_roles[
                "previous_attribution_matches_reported_key"
                if prior[pmid] in keys
                else "previous_attribution_separate_from_returned_keys"
            ] += 1
    summary["distinct_unambiguous_reported_keys"] = len(unique_keys)
    summary["distinct_unambiguous_keys_in_literal_roster"] = len(unique_keys & roster)
    summary["distinct_unambiguous_keys_outside_literal_roster"] = len(unique_keys - roster)
    require(
        json.dumps(report["summary"], sort_keys=True) == json.dumps(summary, sort_keys=True),
        "Provider summary differs",
    )
    return {
        "report_sha256": args.report_sha256,
        "verified_requested_groups": len(groups),
        "verified_pmids": len(selected),
        "retained_manifest_sha256": RETAINED,
        "summary": summary,
        "previous_external": old_roles,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "items", "roster", "attributions", "retained", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--report-sha256", required=True)
    parser.add_argument("--control", required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    publish(args.output, (json.dumps(verify(args), sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    main()
