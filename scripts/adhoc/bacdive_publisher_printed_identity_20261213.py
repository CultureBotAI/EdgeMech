"""Read pinned first-party bibliographic projections for the literal identity join, 2026-12-13."""

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from bacdive_citation_json_20261208 import load_artifact_json


@dataclass(frozen=True)
class PrintedIdentity:
    indexed_doi: str
    pmid: str
    title_sha256: str
    sha256: str

    @property
    def locator(self):
        return f"publisher_projection_sha256:{self.sha256}#/identifiers/doi_on_printed_first_page"

    def check_redirect(self, source, native_pmid):
        target = urlsplit(source["resolver_target"])
        if not (
            source["resolver_status"] in {"301", "302", "303", "307", "308"}
            and source["cited_work_matches_target"] == "true"
            and target.scheme in {"http", "https"}
            and target.netloc.lower() in {"doi.org", "dx.doi.org"}
            and not target.query
            and not target.fragment
            and unquote(target.path).casefold() == "/" + self.indexed_doi.casefold()
            and source["indexed_doi"] == self.indexed_doi
            and source["indexed_pmid"] == self.pmid
            and native_pmid in {"", self.pmid}
            and source["native_hash"] == self.title_sha256
        ):
            raise ValueError("Printed publisher identity differs from the cited work or redirect")


def pinned_bytes(root, spec):
    data = (root / spec["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Printed publisher evidence digest mismatch")
    return data


def pdf_url_identifies_work(url, identifiers):
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.password is not None
    ):
        return False
    # Accept DOI-bearing publisher paths. Opaque article URLs require a separate identity bridge.
    doi = re.search(r"/(10\.[0-9]+/.+)$", unquote(url.path), flags=re.I)
    if not doi:
        return False
    return doi[1].casefold() in {key.casefold() for key in identifiers}


def header_observed(item, publication):
    # Version 1 has prose instead of a typed extent. Recognize the affirmative masthead record
    # or an explicit typed observation; free-form prose alone does not establish the source role.
    if "observation" in item or "page" in item:
        return (
            item.get("observation") == "printed_doi_and_title_in_first_page_masthead"
            and type(item.get("page")) is int
            and item["page"] == 1
            and "location" not in item
            and "mode" not in item
        )
    return (
        item.get("location")
        == f"First page, printed {publication['first_page']}, journal masthead beside the DOI label; article title immediately below."
        and item.get("mode")
        == "First-page PDF text made available by the web reader. The DOI and title were both visible."
    )


def check_header(data, literal, publication, title_hash):
    """The retained extract starts with the first-page journal masthead then the complete title."""
    lines = data.decode("utf-8").splitlines()
    text = []
    for index, line in enumerate(lines, start=1):
        prefix = f"L{index}@P0: "
        if not line.startswith(prefix) or not line[len(prefix) :].strip():
            raise ValueError("Invalid first-page bibliographic header line")
        text.append(line[len(prefix) :].strip())
    if len(text) < 2:
        raise ValueError("Missing first-page masthead and title")
    masthead = re.fullmatch(r"(.+?)\s+DOI:\s*(\S+)", text[0], re.I)
    if not (
        masthead
        and masthead[2] == literal
        and publication["journal"].strip()
        and publication["journal"].casefold() in masthead[1].casefold()
        and all(
            re.fullmatch(r"[0-9]+", str(publication[k]))
            and re.search(rf"(?<!\w){re.escape(str(publication[k]))}(?!\w)", masthead[1])
            for k in ("year", "volume", "first_page")
        )
        and title_hash(" ".join(text[1:])) == title_hash(publication["title"])
    ):
        raise ValueError(
            "The retained first-page masthead or adjacent title differs from the publication"
        )


def printed_identities(root, declarations, title_hash):
    """Each manifest key pins its literal's projection, publisher and first-party PDF URL."""
    proofs = {}
    for literal, spec in declarations.items():
        data = pinned_bytes(root, spec)
        projection = load_artifact_json(data)
        publication = projection["publication"]
        ids = projection["identifiers"]
        url = urlsplit(spec["publisher_pdf_url"])
        if not (
            projection["schema"] == "publication-bibliographic-identity/1"
            and ids["doi_on_printed_first_page"] == literal
            and ids["indexed_article_doi"]
            and ids["indexed_article_doi"].casefold() != literal.casefold()
            and ids["same_publication"] is True
            and isinstance(publication["pmid"], str)
            and publication["pmid"].isdigit()
            and title_hash(publication["title"])
            and spec["publisher"].strip()
            and pdf_url_identifies_work(url, (literal, ids["indexed_article_doi"]))
            and any(
                item.get("provider") == spec["publisher"]
                and item.get("url") == spec["publisher_pdf_url"]
                and item.get("media_type") == "application/pdf"
                and header_observed(item, publication)
                for item in projection["evidence"]
            )
        ):
            raise ValueError("Missing or inconsistent first-party printed identifier evidence")
        check_header(
            pinned_bytes(root, spec["first_page_header"]), literal, publication, title_hash
        )
        proofs[literal] = PrintedIdentity(
            ids["indexed_article_doi"],
            publication["pmid"],
            title_hash(publication["title"]),
            spec["sha256"],
        )
    return proofs
