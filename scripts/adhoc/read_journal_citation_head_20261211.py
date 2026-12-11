"""Capture selected public journal bibliographic fields (#321, 2026-12-11).

One anonymous request, no automatic redirects. Head mode stops at the HTML body.
Front-matter mode stops after named citation fields or before the abstract.
"""

import argparse
import codecs
import hashlib
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bacdive_private_report_20261210 import publish

BOUNDARY = re.compile(br"</head\s*>|<body(?:\s|>)", re.I)
CHARSET = re.compile(br"charset\s*=\s*[\"']?([\w-]+)", re.I)
FRONT_FIELDS = {"publisher-citations": ("copy_CN", "copy_EN"), "publisher-doi": ("DOI",),
                "cnki-paper": ("paperDetail_tt", "paperDetail_vol", "paperDetail_author", "paperDetail_doi")}
FIELDS = {
    "citation_title", "citation_author", "citation_authors", "citation_journal_title", "citation_doi",
    "citation_issn", "citation_date", "citation_publication_date", "citation_volume", "citation_issue",
    "citation_firstpage", "citation_lastpage", "dc.title", "dc.creator", "dc.date", "dc.identifier",
    "dc.source", "dc.source.issn", "dc.identifier.doi", "dc.source.volume", "dc.source.issue",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Citation(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.title = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag != "meta":
            return
        values = dict(attrs)
        name = (values.get("name") or values.get("property") or "").strip().lower()
        content = (values.get("content") or "").strip()
        if name in FIELDS and content and "@" not in content:
            selected = {"name": name, "content": content}
            for key in ("lang", "xml:lang"):
                if label := values.get(key):
                    if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", label):
                        raise ValueError("Invalid language on a selected citation tag")
                    selected[key] = label
            self.tags.append(selected)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)


class FrontComplete(Exception):
    """The selected elements or the start of the abstract have been reached."""


class ContentsLinks(HTMLParser):
    """Read only the displayed article-title links from the named 2016 journal issue."""

    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.href = None
        self.text = []
        self.matches = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.text = []

    def handle_data(self, data):
        if self.href:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            text = " ".join("".join(self.text).split())
            parsed = urlsplit(urljoin(self.url, self.href))
            if (parsed.scheme == "https" and parsed.netloc == "xbfm.cbpt.cnki.net"
                    and re.fullmatch(r"/portal/journal/portal/client/paper/[\w-]+", parsed.path)
                    and "pam3csk4" in text.casefold() and len(text) < 500):
                self.matches.append({"title": text, "url": parsed.geturl()})
            self.href = None


class FrontCitation(HTMLParser):
    def __init__(self, ids, cnki=False):
        super().__init__(convert_charrefs=True)
        self.ids = ids
        self.fields = {}
        self.active = None
        self.elements = []
        self.text = []
        self.cnki = cnki
        self.paper_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        label = attrs.get("id")
        classes = (attrs.get("class") or "").split()
        if label == "AbstractLabel" or "abs" in classes or "paperDetailCtrlZone" in classes:
            raise FrontComplete
        if self.cnki:
            if tag == "div" and classes == ["paperDetail"] and not self.paper_depth:
                self.paper_depth = 1
                return
            if not self.paper_depth:
                return
            if tag == "div":
                self.paper_depth += 1
            label = classes[0] if tag == "div" and len(classes) == 1 and self.paper_depth == 2 else None
            if label == "paperDetail_author" and label in self.fields:
                label = None
        if label in self.ids:
            if self.active is not None or label in self.fields:
                raise ValueError("Repeated or nested citation field")
            self.active = label
        if self.active is not None and tag not in {"br", "img", "hr", "input", "meta", "link", "wbr"}:
            self.elements.append(tag)

    def handle_endtag(self, tag):
        if self.cnki and tag == "div" and self.paper_depth:
            self.paper_depth -= 1
            if not self.paper_depth:
                raise FrontComplete
        if self.active is not None and self.elements and self.elements[-1] == tag:
            self.elements.pop()
            if not self.elements:
                value = "".join(self.text).strip()
                if not value or "@" in value:
                    raise ValueError("Empty citation field or contact information")
                self.fields[self.active] = " ".join(value.split()) if self.cnki else value
                self.text = []
                self.active = None
                if set(self.fields) == set(self.ids):
                    raise FrontComplete

    def handle_data(self, data):
        if self.active is not None:
            self.text.append(data)


def front_fields(stream, mode, encoding):
    reader = FrontCitation(FRONT_FIELDS[mode], cnki=(mode == "cnki-paper"))
    decoder = codecs.getincrementaldecoder(encoding)()
    consumed = 0
    try:
        while consumed < 128 * 1024:
            chunk = stream.read(256)
            if not chunk:
                break
            consumed += len(chunk)
            reader.feed(decoder.decode(chunk))
    except FrontComplete:
        pass
    if set(reader.fields) != set(reader.ids):
        raise ValueError("Selected citation fields incomplete within the metadata prefix")
    return reader.fields, consumed


def head_bytes(stream):
    data = bytearray()
    while len(data) < 256 * 1024:
        block = stream.read(512)
        if not block:
            break
        data.extend(block)
        stop = BOUNDARY.search(data)
        if stop:
            return bytes(data[:stop.start()])
    raise ValueError("No HTML head/body boundary in the bounded read")


def capture(url, out, mode, display_url=None, redirect_receipt_sha256=None):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("Expected a public HTTPS URL")
    if mode == "issue-contents":
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
        if (parsed.netloc != "xbfm.cbpt.cnki.net" or parsed.path != "/portal/journal/portal/client/paperPage_list"
                or query.get("year") != ["2016"] or query.get("issue") != ["02"]
                or not set(query) <= {"year", "issue", "pageNum"}
                or not re.fullmatch(r"[1-9][0-9]*", "".join(query.get("pageNum", ["1"])))
                or len(query.get("pageNum", [])) > 1):
            raise ValueError("Expected the journal's 2016 issue 2 catalogue")
    if display_url and (not redirect_receipt_sha256 or not re.fullmatch(r"[0-9a-f]{64}", redirect_receipt_sha256)):
        raise ValueError("Missing upstream redirect receipt digest")
    started = datetime.now(timezone.utc).isoformat()
    req = Request(url, headers={"Accept": "text/html", "User-Agent": "Bibliographic-Metadata-Reader/1"})
    try:
        response = build_opener(NoRedirect()).open(req, timeout=25)
    except HTTPError as error:
        response = error
    with response:
        result = {"url": display_url or url, "status": response.status, "requested_at": started,
                  "content_type": response.headers.get("Content-Type"), "citation_tags": []}
        if display_url:
            result.update(requested_origin_path=parsed._replace(query="", fragment="").geturl(),
                          requested_url_sha256=hashlib.sha256(url.encode()).hexdigest(),
                          redirect_receipt_sha256=redirect_receipt_sha256)
        if response.status == 200 and response.headers.get_content_type() == "text/html" and mode == "issue-contents":
            data = response.read(512 * 1024 + 1)
            if len(data) > 512 * 1024:
                raise ValueError("Unexpectedly large contents catalogue")
            reader = ContentsLinks(url)
            reader.feed(data.decode(response.headers.get_content_charset() or "utf-8"))
            reader.close()
            result.update(mode=mode, matches=reader.matches, catalogue_sha256=hashlib.sha256(data).hexdigest())
        elif response.status == 200 and response.headers.get_content_type() == "text/html" and mode in FRONT_FIELDS:
            encoding = response.headers.get_content_charset() or "utf-8"
            fields, count = front_fields(response, mode, encoding)
            result.update(mode=mode, encoding=encoding, selected_elements=fields, prefix_bytes_inspected=count)
        elif response.status == 200 and response.headers.get_content_type() == "text/html":
            data = head_bytes(response)
            charset = CHARSET.search(data)
            encoding = charset[1].decode("ascii") if charset else response.headers.get_content_charset() or "utf-8"
            reader = Citation()
            reader.feed(data.decode(encoding))
            reader.close()
            title = "".join(reader.title).strip()
            result.update(encoding=encoding, head_bytes=len(data), head_sha256=hashlib.sha256(data).hexdigest(),
                          citation_tags=reader.tags, document_title=title if "@" not in title else "")
        if 300 <= response.status < 400:
            location = response.headers.get("Location")
            if display_url:
                result["location_sha256"] = hashlib.sha256(location.encode()).hexdigest() if location else None
            else:
                result["location"] = location
    result["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    publish(out, (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("out", type=Path)
    parser.add_argument("--mode", choices=("head", "issue-contents", *FRONT_FIELDS), default="head")
    parser.add_argument("--from-cnki-redirect", type=Path, help="Use the HTTPS metadata location in a saved CNKI DOI response")
    args = parser.parse_args()
    if args.from_cnki_redirect:
        raw = args.from_cnki_redirect.read_bytes()
        receipt = json.loads(raw)
        target = urlsplit(receipt["location"])
        if (receipt["url"] != args.url or receipt["status"] not in (301, 302, 303, 307, 308)
                or urlsplit(args.url).netloc != "link.oversea.cnki.net" or target.netloc != "oversea.cnki.net"
                or target.path != "/kcms2/article/abstract"):
            raise ValueError("Expected the official DOI resolver and its article metadata route")
        capture(receipt["location"], args.out, args.mode, display_url=args.url,
                redirect_receipt_sha256=hashlib.sha256(raw).hexdigest())
    else:
        capture(args.url, args.out, args.mode)
