"""Compare retained HTML links and cite elements with unresolved BacDive bibliography items.

EdgeMech coverage, 2026-12-14. Inputs are stock full texts and the pinned native
PMID, position and article metadata used by the XML comparison. The private JSON
output locates each match at its HTML line and column for independent inspection.
"""

import re
from collections import Counter, defaultdict
from html.parser import HTMLParser
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

from compare_cited_article_coordinates_20261212 import norm
from compare_resident_jats_to_native_pmids import citation_observations, run_comparison
from compare_resident_xml_bibliography_delta_20261212 import XLINK


class ArticleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.citations = []
        self.open_cites = []
        self.base = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "a" and attr.get("href"):
            self.links.append((self.getpos(), attr["href"]))
        elif tag == "base" and self.base is None and attr.get("href"):
            self.base = attr["href"]
        elif tag == "cite":
            self.open_cites.append((self.getpos(), []))
        elif tag == "br":
            self.handle_data(" ")

    def handle_endtag(self, tag):
        if tag == "cite" and self.open_cites:
            pos, parts = self.open_cites.pop()
            self.citations.append((pos, "".join(parts)))

    def handle_data(self, data):
        if self.open_cites:
            self.open_cites[-1][1].append(data)


def decode_html(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    charset = re.search(rb"""<meta\b[^>]*?charset\s*=\s*["']?([a-z0-9._-]+)""", raw[:4096], re.I)
    return raw.decode(charset[1].decode("ascii") if charset else "utf-8")


def inspect_html(raw, indexes, control, source_urls):
    document = ArticleHTML()
    document.feed(decode_html(raw))
    document.close()
    counts = Counter(
        links=len(document.links),
        cite_elements=len(document.citations),
        unclosed_cite_elements=len(document.open_cites),
    )
    observed = []
    controls = []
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
