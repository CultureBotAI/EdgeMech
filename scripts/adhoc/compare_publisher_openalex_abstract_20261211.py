"""Compare one private publisher abstract with its retained OpenAlex index offline.

For the December 11, 2026 follow-up to PR #894. Supply its verified directory,
one literal DOI, the publisher's UTF-8 abstract transcription, and its local
source JSON (doi, title, publisher_url, observed_no_later_than_utc, access,
extent, source_file, sha256, size_bytes, capture_kind). Use capture_kind
"complete_rendered_publisher_abstract" when the operator observed the complete
displayed HTML abstract. For the enrolled OUP PDF use
"complete_publisher_pdf_summary" for the complete Summary on printed page 147.
Keep the original locator and reading notes in that JSON.
"""

import argparse
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bacdive_exception_article_inventory_20261210 import encoded, title_key
from bacdive_private_report_20261210 import publish
from check_openalex_residual_abstracts_20261211 import CONTROL, endpoint, words
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INVENTORY = "619f392480168046a49506719bc355a1bba61bf582a5b5151aef8b25477dbcff"
PRIOR_COMPARISONS = {CONTROL, "10.1099/00207713-21-1-3", "10.1099/00207713-33-3-480"}
COMPLETE_ABSTRACT = "complete_rendered_publisher_abstract"
COMPLETE_PDF_SUMMARY = "complete_publisher_pdf_summary"
OUP_PDF_DOI = "10.1111/j.1574-6968.1992.tb05081.x"
OUP_PDF_URL = "https://academic.oup.com/femsle/article-pdf/93/2/147/19091476/93-2-147.pdf"

# Primary landing-page families for the four publishers in the dated inventory.
# The DOI-bearing routes bind the path itself. Other routes identify the work
# through the operator's captured DOI and title.
PUBLISHER_ROUTES = {
    "10.1099": ("www.microbiologyresearch.org", r"/content/journal/[a-z0-9-]+/{doi}"),
    "10.1111": ("academic.oup.com", r"/femsle/article(?:-abstract)?/(?:[\w.-]+/)*\d+"),
    "10.1016": ("www.sciencedirect.com", r"/science/article/(?:abs/)?pii/[a-z0-9]+"),
    "10.1007": ("link.springer.com", r"/book/{doi}"),
}


def normalized(text):
    return "".join(unicodedata.normalize("NFKC", text).lower().split())


def measures(text):
    raw = text.encode("utf-8")
    return {"characters": len(text), "utf8_bytes": len(raw), "sha256": digest(raw)}


def publisher_locator(doi, raw_url, capture_kind=COMPLETE_ABSTRACT):
    if capture_kind == COMPLETE_PDF_SUMMARY:
        require(doi == OUP_PDF_DOI and raw_url == OUP_PDF_URL,
                "Expected the enrolled DOI and exact OUP Summary PDF URL")
        return OUP_PDF_URL
    require(capture_kind == COMPLETE_ABSTRACT,
            "Expected operator attestation of the complete rendered publisher abstract")
    url = urlsplit(raw_url)
    host, route = PUBLISHER_ROUTES[doi.split("/", 1)[0]]
    require(url.scheme == "https" and url.hostname == host and url.port in (None, 443)
            and url.username is None and url.password is None,
            "Expected the enrolled primary publisher origin")
    path = unquote(url.path).rstrip("/")
    require(re.fullmatch(route.format(doi=re.escape(doi)), path, re.IGNORECASE),
            "Publisher URL does not identify an enrolled article or book route")
    return "https://" + host + url.path


def publisher_input(doi, returned_title, abstract_file, source_file):
    metadata = source_file.read_bytes()
    source = json.loads(metadata)
    require(source["doi"].lower() == doi and title_key(source["title"]) == title_key(returned_title),
            "Publisher DOI or title differs from the enrolled work")
    require(source["source_file"] == abstract_file.name, "Transcription filename differs")
    raw = checked_file(abstract_file, source["sha256"])
    require(len(raw) == source["size_bytes"], "Transcription size differs")
    require(all(isinstance(source.get(k), str) and source[k].strip() for k in
                ("access", "extent", "observed_no_later_than_utc")), "Missing source provenance")
    capture_kind = source.get("capture_kind")
    locator = publisher_locator(doi, source["publisher_url"], capture_kind)
    observed = datetime.fromisoformat(source["observed_no_later_than_utc"].replace(" UTC", "+00:00"))
    require(observed.tzinfo and observed.utcoffset().total_seconds() == 0, "Expected UTC observation")
    text = raw.decode("utf-8")
    require(normalized(text), "Empty publisher transcription")
    return text, {"publisher_url": locator, "capture_kind": capture_kind,
                  "observed_no_later_than_utc": observed.isoformat(),
                  "source_metadata_sha256": digest(metadata), "extent_note_sha256": digest(source["extent"].encode()),
                  "transcription": measures(text)}


def compare(verified, doi, abstract_file, source_file):
    rows = json.loads(checked_file(verified / "full.json", INVENTORY))["rows"]
    require(doi in rows and doi not in PRIOR_COMPARISONS, "DOI outside the 35 residual works")
    row = rows[doi]
    receipt_path = verified / "responses" / (digest(doi.encode()) + ".json")
    receipt = json.loads(checked_file(receipt_path, row["source_receipt_sha256"]))
    require(receipt["request"] == endpoint(doi) and receipt["status"] == 200 and receipt["error"] is None,
            "Unexpected OpenAlex lookup")
    body = receipt["body_utf8"].encode()
    require(digest(body) == receipt["body_sha256"] == row["source_body_sha256"], "Body digest differs")
    work = json.loads(body)
    require(work["id"] == row["work_id"] and work["title"] == row["returned_title"]
            and work["doi"] == row["returned_doi"] and work["doi"].lower() == "https://doi.org/" + doi,
            "OpenAlex work identity differs")
    primary, provenance = publisher_input(doi, work["title"], abstract_file, source_file)
    report = {"doi": doi, "openalex_work": work["id"], "verified_inventory_sha256": INVENTORY,
              "openalex_receipt_sha256": row["source_receipt_sha256"], "openalex_body_sha256": digest(body),
              "returned_title_sha256": digest(work["title"].encode()), "publisher": provenance,
              "normalization": "NFKC, lowercase, remove all Unicode whitespace",
              "unicode_version": unicodedata.unidata_version}
    index = work["abstract_inverted_index"]
    indexed = words(index)
    if indexed is None:
        require(row["state"] == "no_indexed_abstract" and row["indexed_text_sha256"] is None,
                "Missing index contradicts the inventory")
        return {**report, "comparison_scope": "no indexed text available for comparison",
                "status": "no_indexed_abstract", "concordant": None}
    extent = measures(indexed)
    positions = sum(map(len, index.values()))
    require(row["state"] == "indexed_abstract" and row["indexed_text_sha256"] == extent["sha256"]
            and row["indexed_characters"] == extent["characters"] and row["indexed_utf8_bytes"] == extent["utf8_bytes"]
            and row["token_positions"] == positions and row["distinct_tokens"] == len(index),
            "Reconstructed index differs from the verified inventory")
    publisher_normalized, indexed_normalized = normalized(primary), normalized(indexed)
    match = publisher_normalized == indexed_normalized
    return {**report, "comparison_scope": "entire supplied publisher transcription and entire reconstructed index",
            "indexed": extent, "token_positions": positions, "distinct_tokens": len(index),
            "normalized_publisher": measures(publisher_normalized), "normalized_index": measures(indexed_normalized),
            "status": "match" if match else "mismatch", "concordant": match}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verified", type=Path, required=True, help="Directory with full.json and responses/")
    parser.add_argument("--doi", required=True, help="Literal DOI from the residual inventory")
    parser.add_argument("--abstract", type=Path, required=True, help="Private rendered-page transcription")
    parser.add_argument("--source", type=Path, required=True, help="Private publisher-source metadata JSON")
    parser.add_argument("--out", type=Path, required=True, help="Private result JSON, identical replay allowed")
    args = parser.parse_args()
    try:
        report = compare(args.verified, args.doi, args.abstract, args.source)
        publish(args.out, encoded(report), allow_identical=True)
    except (KeyError, TypeError, OSError, ValueError) as exc:
        parser.exit(1, f"Comparison failed: {exc}\n")


if __name__ == "__main__":
    main()
