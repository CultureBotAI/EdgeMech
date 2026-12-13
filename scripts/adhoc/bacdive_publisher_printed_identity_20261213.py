"""Read pinned first-party bibliographic projections for the literal identity join, 2026-12-13."""

import hashlib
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


def printed_identities(root, declarations, title_hash):
    """Each manifest key pins its literal's projection, publisher and first-party PDF URL."""
    proofs = {}
    for literal, spec in declarations.items():
        data = (root / spec["path"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != spec["sha256"]:
            raise ValueError("Printed publisher projection digest mismatch")
        projection = load_artifact_json(data)
        publication = projection["publication"]
        ids = projection["identifiers"]
        url = urlsplit(spec["publisher_pdf_url"])
        if not (
            projection["schema"] == "publication-bibliographic-identity/1"
            and ids["doi_on_printed_first_page"] == literal
            and ids["indexed_article_doi"]
            and ids["indexed_article_doi"] != literal
            and ids["same_publication"] is True
            and isinstance(publication["pmid"], str)
            and publication["pmid"].isdigit()
            and title_hash(publication["title"])
            and spec["publisher"].strip()
            and url.scheme == "https"
            and url.hostname
            and url.username is None
            and url.password is None
            and any(
                item.get("provider") == spec["publisher"]
                and item.get("url") == spec["publisher_pdf_url"]
                and item.get("media_type") == "application/pdf"
                and (item.get("location") or "").strip()
                and (item.get("mode") or "").strip()
                for item in projection["evidence"]
            )
        ):
            raise ValueError("Missing or inconsistent first-party printed identifier evidence")
        proofs[literal] = PrintedIdentity(
            ids["indexed_article_doi"],
            publication["pmid"],
            title_hash(publication["title"]),
            digest,
        )
    return proofs
