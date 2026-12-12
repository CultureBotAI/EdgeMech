"""Verify retained Europe PMC abstract provenance for the #321 frozen 779 census, 2026-12-12.

Inputs are the local zero-link DOI holdings, prior MED pair index and response
manifests below. Writes one TSV row per requested DOI to stdout, with source
pointers and digests only. Run the Wang pilot before the full population.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from collections import defaultdict
from functools import cache
from html.parser import HTMLParser
from pathlib import Path

HOLDINGS = (
    "zero-link-release-doi-holdings-779-20261212/all-3215.tsv",
    "0549ae93ef1e9ac2ed83bbad1b0a64d0ca9725a44afe5709350438a5f1d1a7eb",
)
INDEX = (
    "bacdive-residual-med-abstracts-20261210/all-med-abstracts.json.gz",
    "f48c8b47ac726de80092bfd74de7a764c70edc7341d4c8943c649f2c18587ff2",
)
MANIFESTS = (
    (
        "bacdive-field-med-abstracts-20261210/CORE.sha256",
        "daa9b4cfea048c3d813b549e30668819101b1590c16cfb2a8bf4e34c32f7ab41",
    ),
    (
        "compiler-med-abstract-access-20261210/CORE.sha256",
        "480cd102e8204da5430c1b596c4db5c4ebd3bf3c6351332a909d7f57d5eb42fd",
    ),
    (
        "bacdive-residual-med-abstracts-20261210/CORE-PAGES.sha256",
        "869699710f7366d1afd8f21a9ad638dfe12039be311a6357b1e8ef89b7faea1c",
    ),
    (
        "literature-463-epmc-abstracts-20261210/SOURCES.sha256",
        "5c200d61f7cb4c162b56d9b7362af872ea8d70d9d1fae687cec0bb8ed13bd644",
    ),
)
WANG = "10.1099/ijsem.0.002538"
WANG_ABSTRACT = "d0df8f495548302737ff209e9c149397ed6038dacad5acd6c35f9c40f6928e10"
FIELDS = (
    "doi",
    "release_originals",
    "m1_verified_body",
    "m5_verified_body",
    "raw_med_status",
    "indexed_pairs",
    "verified_abstract_pmids",
    "pair_evidence",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def checked(path, pin):
    value = path.read_bytes()
    require(digest(value) == pin, f"SHA-256 mismatch: {path}")
    return value


class AbstractText(HTMLParser):
    """Ignore storage fields containing only whitespace or markup."""

    has_text = False

    def handle_data(self, data):
        if data.strip():
            self.has_text = True


def page_items(raw):
    page = json.loads(raw)
    require(page["request"]["resultType"].lower() == "core", "Expected a CORE response")
    found = defaultdict(list)
    for i, item in enumerate(page["resultList"]["result"]):
        pmid, doi = item.get("pmid"), item.get("doi")
        if item.get("source") != "MED" or not pmid or item.get("id") != pmid or not doi:
            continue
        abstract = item.get("abstractText")
        if abstract is None:
            abstract = ""
        require(isinstance(abstract, str), "Invalid abstract field type")
        text = AbstractText()
        text.feed(abstract)
        text.close()
        facts = {
            "pointer": f"/resultList/result/{i}",
            "returned_doi": doi,
            "pmid": pmid,
            "abstract_characters": len(abstract),
            "abstract_sha256": digest(abstract.encode()) if text.has_text else None,
        }
        found[doi.strip().lower(), pmid].append(facts)
    return found


def source_reader(root, manifests):
    members = defaultdict(list)
    for name, checksum in manifests:
        for line in checked(root / name, checksum).decode().splitlines():
            pin, member = line.split("  ", 1)
            path = Path(name).parent / member
            require(not path.is_absolute() and ".." not in path.parts, "Invalid manifest path")
            members[pin].append({"manifest": name, "manifest_sha256": checksum, "page": str(path)})

    @cache
    def load(pin):
        for ref in members.get(pin, []):
            path = root / ref["page"]
            if path.is_file():
                return ref, page_items(checked(path, pin))
        if pin in members:
            return {"status": "listed_page_missing", "listed_locations": members[pin]}, None
        return {"status": "page_outside_manifests"}, None

    return load


def verify_pair(doi, pair, load):
    pmid, status = pair["pmid"], pair["status"]
    expected, pins = pair["abstract_sha256"], pair["core_response_sha256"]
    require(isinstance(pmid, str) and pmid.isdigit(), "Invalid indexed PMID")
    require(len(pins) == len(set(pins)), "Duplicate response in indexed pair")
    result = {
        "pmid": pmid,
        "indexed_status": status,
        "indexed_abstract_sha256": expected,
        "responses": [],
    }
    if status in {"HELD_ABSTRACT_CORE_UNMEASURED", "HELD_OTHER_TEXT_CORE_UNMEASURED"}:
        require(not pins and expected is None, "Contradictory unmeasured observation")
        result["status"] = "indexed_core_unmeasured"
        return result
    require(
        status in {"EXACT_ABSTRACT", "EXACT_NO_ABSTRACT"}
        and pins
        and (expected is not None) == (status == "EXACT_ABSTRACT"),
        "Invalid measured observation",
    )
    verified = False
    for pin in pins:
        location, items = load(pin)
        evidence = {"page_sha256": pin, **location}
        if items is not None:
            matched = items.get((doi, pmid), [])
            require(len(matched) == 1, f"Expected exactly one raw MED DOI/PMID: {doi} / {pmid}")
            require(
                matched[0]["abstract_sha256"] == expected, f"Raw abstract differs: {doi} / {pmid}"
            )
            evidence.update(status="raw_match", **matched[0])
            verified = True
        result["responses"].append(evidence)
    result["status"] = (
        ("verified_abstract" if expected else "verified_no_abstract")
        if verified
        else "unverified_page"
    )
    return result


def project(holdings, index, load):
    rows = []
    seen = set()
    for row in holdings:
        doi = row["doi"]
        require(
            doi and doi == doi.strip().lower() and doi not in seen,
            "Invalid or duplicate holdings DOI",
        )
        require(int(row["release_originals"]) > 0, "Invalid physical multiplicity")
        seen.add(doi)
        member = index.get(doi)
        evidence = []
        if member is not None:
            pairs = member["pairs"]
            require(
                pairs and len({p["pmid"] for p in pairs}) == len(pairs),
                "Missing or duplicate indexed PMID",
            )
            evidence = [verify_pair(doi, pair, load) for pair in pairs]
        pmids = [p["pmid"] for p in evidence if p["status"] == "verified_abstract"]
        states = sorted({p["status"] for p in evidence})
        status = "verified_abstract" if pmids else "+".join(states) or "doi_absent_from_med_index"
        rows.append(
            {
                **row,
                "raw_med_status": status,
                "indexed_pairs": len(evidence),
                "verified_abstract_pmids": "|".join(pmids),
                "pair_evidence": evidence,
            }
        )
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", type=Path, required=True)
    args = cli.parse_args()
    holdings = list(
        csv.DictReader(
            io.StringIO(checked(args.root / HOLDINGS[0], HOLDINGS[1]).decode()), delimiter="\t"
        )
    )
    index = json.loads(gzip.decompress(checked(args.root / INDEX[0], INDEX[1])))["by_doi"]
    require(
        len(holdings) == 3215 and sum(int(r["release_originals"]) for r in holdings) == 151516,
        "Unexpected holdings population",
    )
    selected = [r for r in holdings if r["doi"] == WANG] if args.phase == "pilot" else holdings
    rows = project(selected, index, source_reader(args.root, MANIFESTS))
    (wang,) = [r for r in rows if r["doi"] == WANG]
    require(
        wang["verified_abstract_pmids"] == "29458462"
        and any(
            p.get("abstract_characters") == 1683 and p.get("abstract_sha256") == WANG_ABSTRACT
            for pair in wang["pair_evidence"]
            for p in pair["responses"]
        ),
        "Wang pilot evidence differs",
    )
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {**row, "pair_evidence": json.dumps(row["pair_evidence"], separators=(",", ":"))}
        )


if __name__ == "__main__":
    main()
