"""Compare retained HTML links and cite elements with unresolved BacDive bibliography items.

EdgeMech coverage, 2026-12-14. Inputs are stock full texts and the pinned native
PMID, position and article metadata used by the XML comparison. The private JSON
output locates each match at its HTML line and column for independent inspection.
"""

import re
from collections import Counter, defaultdict
from email.message import Message
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

from compare_cited_article_coordinates_20261212 import norm
from compare_resident_jats_to_native_pmids import citation_observations, run_comparison
from compare_resident_xml_bibliography_delta_20261212 import XLINK

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


class ArticleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.citations = []
        self.open_cites = []
        self.hidden_tags = []
        self.base = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "a" and attr.get("href"):
            self.links.append((self.getpos(), attr["href"]))
        elif tag == "base" and self.base is None and attr.get("href"):
            self.base = attr["href"]
        if self.hidden_tags or "hidden" in attr or tag in {"script", "style", "template"}:
            if tag not in VOID_TAGS:
                self.hidden_tags.append(tag)
            return
        if tag == "cite":
            self.open_cites.append((self.getpos(), []))
        elif tag == "br":
            self.handle_data(" ")

    def handle_endtag(self, tag):
        if self.hidden_tags:
            if tag in self.hidden_tags:
                while self.hidden_tags.pop() != tag:
                    pass
            return
        if tag == "cite" and self.open_cites:
            pos, parts = self.open_cites.pop()
            self.citations.append((pos, "".join(parts)))

    def handle_data(self, data):
        if self.open_cites and not self.hidden_tags:
            self.open_cites[-1][1].append(data)


def decode_html(raw, content_types):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    charsets = set()
    for content_type in content_types:
        header = Message()
        header["Content-Type"] = content_type
        charset = header.get_content_charset()
        if charset:
            charsets.add(charset)
    if charsets:
        candidates = {raw.decode(charset) for charset in charsets}
        if len(candidates) != 1:
            raise ValueError("Catalogue charset declarations produce different HTML text")
        return candidates.pop()
    charset = re.search(rb"""<meta\b[^>]*?charset\s*=\s*["']?([a-z0-9._-]+)""", raw[:4096], re.I)
    return raw.decode(charset[1].decode("ascii") if charset else "utf-8")


def inspect_html(raw, indexes, control, source_urls, content_types=()):
    document = ArticleHTML()
    document.feed(decode_html(raw, content_types))
    document.close()
    counts = Counter(
        links=len(document.links),
        cite_elements=len(document.citations),
        unclosed_cite_elements=len(document.open_cites),
    )
    observed = []
    controls = []
    source_locations = {
        (parts.scheme, parts.netloc, parts.path) for parts in map(urlsplit, source_urls)
    }
    for pos, href in document.links:
        # A relative link has a unique owner only when the catalogue URLs agree
        # on its resolved destination.
        resolved = {urljoin(urljoin(url, document.base or ""), href) for url in source_urls or {""}}
        if len(resolved) != 1:
            counts["ambiguous_relative_links"] += 1
            continue
        url = resolved.pop()
        if not url.lower().startswith(("http://", "https://")):
            continue
        destination = urlsplit(url)
        if (
            (destination.scheme, destination.netloc, destination.path) in source_locations
            and (destination.fragment or not urlsplit(href).path)
            and destination.hostname != "scholar.google.com"
        ):
            counts["page_navigation_links"] += 1
            continue
        el = ET.Element("citation")
        ET.SubElement(el, "ext-link", {XLINK: url})
        for _, (pmids, pmcs, dois, titles, triples) in citation_observations(el):
            if not any((pmids, pmcs, dois, titles, triples)):
                continue
            counts["bibliographic_link_observations"] += 1
            matches = defaultdict(set)
            for kind, values in (
                ("pmid", pmids),
                ("pmcid", pmcs),
                ("title", titles),
                ("coordinates", triples),
            ):
                for value in values:
                    for target in indexes[kind].get(value, ()):
                        matches[target].add(kind)
            if matches or control in pmids:
                obs = dict(
                    source="hyperlink",
                    position=pos,
                    href=href,
                    resolved_url=url,
                    pmids=sorted(pmids),
                    pmcids=sorted(pmcs),
                    dois=sorted(dois),
                    titles=sorted(titles),
                    coordinates=sorted(triples),
                )
                if control in pmids:
                    controls.append(obs)
                observed.extend(
                    dict(obs, target=uid, matched=sorted(reasons))
                    for uid, reasons in sorted(matches.items())
                )

    for pos, rendered in document.citations:
        citation = norm(rendered)
        for title, targets in indexes["title"].items():
            if citation == title or (len(title.split()) >= 4 and f" {title} " in f" {citation} "):
                observed.extend(
                    dict(
                        source="cite_text",
                        position=pos,
                        target=uid,
                        matched=["title"],
                        matched_title=title,
                    )
                    for uid in sorted(targets)
                )
    return dict(counts=counts, matches=observed, positive_control=controls)


if __name__ == "__main__":
    run_comparison(__doc__, {"text/html"}, inspect_html)
