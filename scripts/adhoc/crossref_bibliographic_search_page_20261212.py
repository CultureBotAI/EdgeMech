"""Retrieve or replay an anonymous, field-selected Crossref Works search from a frozen plan.

2026-12-12, EdgeMech #321. Record the exact provider body, URL, HTTP status
and acquisition interval. The stored payload contains work-level metadata.
"""

import base64
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import digest, require

ENDPOINT = "https://api.crossref.org/works"
FIELDS = ("DOI", "alternative-id", "title", "original-title", "type", "author", "container-title",
          "ISSN", "issued", "published-print", "published-online", "volume", "issue", "page",
          "article-number", "relation")
IDENTITY_FIELDS = ("DOI", "alternative-id", "title", "original-title", "container-title", "author",
                   "ISSN", "issued", "published-print", "published-online", "volume", "issue",
                   "page", "type", "article-number")
AUTHOR = {k: str for k in ("given", "family", "name", "prefix", "suffix", "sequence", "ORCID")}
AUTHOR.update({"authenticated-orcid": bool, "role": [{"role": str, "vocabulary": str}],
               "affiliation": [{"name": str, "place": [str], "department": str,
                                "id": [{"id": str, "id-type": str, "asserted-by": str}]}]})
DATE = {"date-parts": [[(int, type(None))]], "date-time": str, "timestamp": int}
IDENTITY_SHAPE = {"DOI": (str, int, float, bool, type(None)),
                  **dict.fromkeys(("volume", "issue", "page", "type", "article-number"), str),
                  **dict.fromkeys(("alternative-id", "title", "original-title", "container-title", "ISSN"), [str]),
                  **dict.fromkeys(("issued", "published-print", "published-online"), DATE), "author": [AUTHOR]}
MAX_BYTES = 2_000_000
DOI = re.compile(r"10\.[0-9]{4,9}/[^\s]+", re.I)
RECEIPT_FIELDS = {"requested_url", "effective_url", "method", "http_status", "started_utc",
                  "finished_utc", "size_bytes", "sha256", "planned_url"}


class DirectRequest(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def matches_shape(value, shape):
    """Permit only the selected bibliography fields, including their nested structures."""
    if isinstance(shape, dict):
        return isinstance(value, dict) and all(k in shape and matches_shape(v, shape[k]) for k, v in value.items())
    if isinstance(shape, list):
        return isinstance(value, list) and all(matches_shape(v, shape[0]) for v in value)
    if isinstance(shape, tuple):
        return type(value) in shape
    return type(value) is shape


def request_url(request, *, explicit_identity=False):
    params = request["parameters"]
    expected = {"query.bibliographic", "rows", "select"} if explicit_identity else {"query.bibliographic", "rows"}
    require(request["method"] == "GET" and set(params) == expected
            and params["rows"] == "5" and isinstance(params["query.bibliographic"], str)
            and params["query.bibliographic"].strip(), "Unexpected query plan")
    ordered = {"query.bibliographic": params["query.bibliographic"], "rows": "5"}
    if explicit_identity:
        require(params["select"] == ",".join(IDENTITY_FIELDS) and "@" not in ordered["query.bibliographic"],
                "Unexpected identity selection or contact")
        ordered["select"] = params["select"]
    require(request["url"] == ENDPOINT + "?" + urlencode(ordered), "Unexpected planned endpoint")
    if explicit_identity:
        return request["url"]
    return ENDPOINT + "?" + urlencode({**ordered, "select": ",".join(FIELDS)})


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_page(directory, request, fetch=False, *, allow_short_page=False, envelope_hashes=None,
              explicit_identity=False):
    url = request_url(request, explicit_identity=explicit_identity)
    name = digest(url.encode()) + ".json"
    target = directory / name
    pending = None
    if not target.exists():
        require(fetch, "Source response has not been acquired")
        started = utc_now()
        req = Request(url, headers={"Accept": "application/json", "User-Agent": "EdgeMech-metadata/1.0"})
        try:
            response = build_opener(DirectRequest()).open(req, timeout=45)
        except HTTPError as exc:
            response = exc
        with response:
            raw = response.read(MAX_BYTES + 1)
            meta = {"requested_url": url, "effective_url": response.geturl(), "method": "GET",
                    "http_status": response.status, "started_utc": started, "finished_utc": utc_now(),
                    "size_bytes": len(raw), "sha256": digest(raw), "planned_url": request["url"]}
        require(len(raw) <= MAX_BYTES, "Selected source page exceeds size limit")
        envelope = encoded({**meta, "body_b64": base64.b64encode(raw).decode("ascii")})
        if explicit_identity:
            pending = envelope
        else:
            publish(target, envelope)
    payload = target.read_bytes() if pending is None else pending
    stored = json.loads(payload)
    require(isinstance(stored, dict) and set(stored) == RECEIPT_FIELDS | {"body_b64"},
            "Unexpected transfer receipt fields")
    raw = base64.b64decode(stored.pop("body_b64"), validate=True)
    require(stored["requested_url"] == stored["effective_url"] == url and stored["method"] == "GET"
            and stored["planned_url"] == request["url"] and type(stored["http_status"]) is int
            and stored["http_status"] == 200 and type(stored["size_bytes"]) is int
            and len(raw) == stored["size_bytes"] <= MAX_BYTES and digest(raw) == stored["sha256"],
            "Returned page or HTTP receipt differs")
    times = [datetime.fromisoformat(stored[k]) for k in ("started_utc", "finished_utc")]
    require(all(t.utcoffset() == timezone.utc.utcoffset(None) for t in times) and times[0] <= times[1],
            "Acquisition timestamps differ")
    body = json.loads(raw)
    require(body["status"] == "ok" and body["message-type"] == "work-list", "Unexpected provider response")
    msg = body["message"]
    items, total, page_size = msg["items"], msg["total-results"], msg["items-per-page"]
    start = msg["query"]["start-index"]
    require(type(start) is int and start == 0 and type(total) is int and total >= 0 and
            type(page_size) is int and page_size == int(request["parameters"]["rows"]) and
            isinstance(items, list) and len(items) <= min(total, page_size) and
            (allow_short_page or len(items) == min(total, page_size)), "Incomplete first result page")
    allowed = set(IDENTITY_FIELDS if explicit_identity else FIELDS)
    require(all(isinstance(i, dict) and set(i) <= allowed for i in items),
            "Unexpected count or fields in returned works")
    if explicit_identity:
        require(set(body) <= {"status", "message-type", "message-version", "message"}
                and isinstance(body.get("message-version", ""), str)
                and set(msg) <= {"items", "total-results", "items-per-page", "query", "facets"}
                and msg.get("facets", {}) == {} and set(msg["query"]) == {"start-index", "search-terms"}
                and msg["query"]["search-terms"] in (None, request["parameters"]["query.bibliographic"]),
                "Unexpected response metadata or query echo")
        require(all(matches_shape(item, IDENTITY_SHAPE) for item in items),
                "Unexpected nested registration fields")
        ids = [item.get("DOI", "") for item in items]
        reason = None
        if not all(isinstance(v, str) and DOI.fullmatch(v) for v in ids):
            reason = "missing-or-malformed-doi"
        elif len({v.lower() for v in ids}) != len(ids):
            reason = "repeated-doi"
        if reason:
            # Preserve the successful scoped response separately. It is not the accepted cache entry.
            rejected = directory / "rejected" / name.removesuffix(".json") / reason
            rejected.mkdir(mode=0o700, parents=True, exist_ok=True)
            witness = rejected / (digest(payload) + ".json")
            publish(witness, payload, allow_identical=True)
            raise ValueError(f"Registration DOI validation failed ({reason}). Retained transfer: {witness}")
    if pending is not None:
        publish(target, pending, allow_identical=True)
    if envelope_hashes is not None:
        envelope_hashes[name] = digest(payload)
    return stored, raw, items


def source_archive(pages):
    """Store each original body and its transfer receipt with a stable ZIP timestamp."""
    members = {}
    receipts = []
    for uid, receipt, raw in pages:
        name = "responses/" + uid + ".json"
        require(set(receipt) == RECEIPT_FIELDS and uid.isascii() and uid.isdecimal() and name not in members and
                len(raw) == receipt["size_bytes"] and digest(raw) == receipt["sha256"],
                "Archive member or acquisition receipt differs")
        members[name] = raw
        receipts.append({**receipt, "requested_pmid": uid, "member": name})
    manifest = encoded({"provider": "Crossref", "scope": "Field-selected public work metadata",
                        "pages": receipts})
    members["manifest.json"] = manifest
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(buffer) as archive:
        require(archive.namelist() == list(members) and
                all(archive.read(k) == v for k, v in members.items()), "Source archive differs")
    return buffer.getvalue(), manifest
