#!/usr/bin/env python3
"""Prospective parameterized EuropePMC capture successor (issues220/228/267).
Not used for historical operations. Private reviewed invocation data is required.
One anonymous fixed-provider GET; raw source stays private, not scientific proof.
"""

import argparse
import hashlib
import json
import os
import re
import signal
import stat
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

READY = False
LIMIT = 2 * 1024 * 1024
REQUEST_HEADERS = {"Accept": "application/json", "User-Agent": "EdgeMech-source-witness/1"}
SOURCE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError("Nonfinite JSON value: " + value)


def load(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)


def read_pin(path, expected):
    path = Path(path)
    assert path.is_absolute() and not any(p.is_symlink() for p in (path, *path.parents))
    before = path.lstat()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        assert stat.S_ISREG(opened.st_mode) and opened.st_size <= 64 * 1024 * 1024
        assert (before.st_dev, before.st_ino) == (opened.st_dev, opened.st_ino)
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(64 * 1024 * 1024 + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)

    def key(value):
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns

    assert key(before) == key(after) == key(path.lstat())
    assert sha(raw) == expected, "Input pin changed"
    return raw, {"path": str(path), "sha256": expected, "bytes": len(raw)}


def save(root, name, raw):
    path = root / name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    directory = os.open(root, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    assert path.read_bytes() == raw
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # None retains the original response as HTTPError, without opening target.
        return None


def deadline(signum, frame):
    raise TimeoutError("Bounded single public GET deadline")


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "h1", "h2", "h3", "h4", "br", "div", "li"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"p", "h1", "h2", "h3", "h4", "div", "li"}:
            self.parts.append("\n")


def abstract_text(markup):
    parser = TextExtractor()
    parser.feed(markup)
    return "".join(parser.parts).strip()


def capture(url, url_query):
    """Exactly one unauthenticated HTTPS open; no redirect/retry/fallback."""
    parsed = urlsplit(url)
    assert parsed.scheme == "https" and parsed.hostname == "www.ebi.ac.uk"
    assert (
        parsed.username is None
        and parsed.password is None
        and parsed.query == url_query
        and not parsed.fragment
    )
    info = {
        "request_started_at_utc": now(),
        "status": None,
        "url": url,
        "headers": [],
        "content_type": None,
        "body_complete": False,
        "oversize": False,
        "header_representation": "ordered parsed response fields, not raw wire bytes",
    }
    body = bytearray()
    error = None
    previous_handler = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(60)
    try:
        request = Request(url, headers=REQUEST_HEADERS, method="GET")
        # No proxy credentials, .netrc, cookies or authentication handlers.
        opener = build_opener(ProxyHandler({}), NoRedirect())
        try:
            response = opener.open(request, timeout=30)
        except HTTPError as exc:
            response = exc
        with response:
            info.update(
                response_received_at_utc=now(),
                status=response.status,
                url=response.url,
                headers=list(response.headers.raw_items()),
                content_type=response.headers.get("Content-Type", ""),
            )
            assert response.url == url, "Redirect/response URL mismatch"
            lengths = response.headers.get_all("Content-Length", [])
            assert len(lengths) <= 1, "Duplicate Content-Length refused"
            assert not lengths or (lengths[0].isascii() and lengths[0].isdigit()), (
                "Invalid Content-Length"
            )
            expected_length = int(lengths[0]) if lengths else None
            assert expected_length is None or expected_length <= LIMIT, (
                "Declared body exceeds bound"
            )
            assert not (lengths and response.headers.get("Transfer-Encoding")), (
                "Conflicting transfer framing"
            )
            while True:
                remaining = LIMIT - len(body)
                chunk = response.read(min(65536, remaining + 1))
                if not chunk:
                    break
                body.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    info["oversize"] = True
                    raise ValueError("Response exceeds 2MiB; exact bounded prefix retained")
            assert expected_length is None or len(body) == expected_length, (
                "Incomplete declared response body"
            )
            info["body_complete"] = True
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)
    info["request_finished_at_utc"] = now()
    return info, bytes(body), error


def validate_response(response, body, error, doi, url):
    result = {
        "status": "NOT_VALIDATED",
        "identity_verified": False,
        "abstract_representation_available": False,
        "native_replay": False,
    }
    if error is not None:
        return {**result, "status": "CAPTURE_FAILED", "error_type": error["type"]}
    try:
        assert response["status"] == 200, "HTTP_STATUS"
        assert response["url"] == url, "RESPONSE_URL"
        assert response["body_complete"] is True and len(body) <= LIMIT, "BODY_BOUND_OR_INCOMPLETE"
        assert response["content_type"].split(";", 1)[0].strip().lower() == "application/json", (
            "CONTENT_TYPE"
        )
        value = load(body)
        assert type(value) is dict and type(value.get("resultList")) is dict, "RESPONSE_SHAPE"
        results = value["resultList"].get("result")
        assert type(value.get("hitCount")) is int and value["hitCount"] == 1, "EXACT_ONE_HIT"
        assert type(results) is list and len(results) == 1 and type(results[0]) is dict, (
            "EXACT_ONE_RESULT"
        )
        record = results[0]
        assert record.get("source") == "MED", "PRIMARY_MED_SOURCE"
        assert type(record.get("pmid")) is str and re.fullmatch(r"[1-9][0-9]*", record["pmid"]), (
            "PRIMARY_PMID"
        )
        pmid = record["pmid"]
        assert type(record.get("id")) is str and record["id"] == pmid, "PRIMARY_ID_PMID_CONSISTENCY"
        assert type(record.get("doi")) is str and record["doi"].lower() == doi, "PRIMARY_DOI"
        title = record.get("title")
        assert type(title) is str and title.strip(), "PRIMARY_TITLE"
        pmcid = record.get("pmcid")
        if pmcid is None or (type(pmcid) is str and pmcid == ""):
            pmcid = None
        assert pmcid is None or (type(pmcid) is str and re.fullmatch(r"PMC[1-9][0-9]*", pmcid)), (
            "PRIMARY_PMCID"
        )
        markup = record.get("abstractText")
        result.update(
            identity_verified=True,
            primary_identity={
                "source": "MED",
                "id": pmid,
                "pmid": pmid,
                "doi": doi,
                "pmcid": pmcid,
            },
            title_sha256=sha(title.encode()),
            title_characters=len(title),
            api_version=value.get("version") if type(value.get("version")) is str else "",
            raw_abstract_present=type(markup) is str and bool(markup.strip()),
            provider_rights_metadata={
                "isOpenAccess": record.get("isOpenAccess")
                if record.get("isOpenAccess") in ("Y", "N")
                else None,
                "inPMC": record.get("inPMC") if record.get("inPMC") in ("Y", "N") else None,
                "license_present": type(record.get("license")) is str
                and bool(record["license"].strip()),
                "license_value_sha256": sha(record["license"].encode())
                if type(record.get("license")) is str
                else None,
            },
            rights="unknown",
            rights_review_by_Root_pending=True,
        )
        assert type(markup) is str and markup.strip(), "ABSTRACT_MISSING"
        # Same text-readability helper as pinned consumer; no excerpt/offset/proof output.
        readable = abstract_text(markup)
        assert readable.strip(), "ABSTRACT_NO_READABLE_TEXT"
        result.update(
            status="EXACT_IDENTITY_AND_CORE_ABSTRACT_AVAILABLE_NOT_NATIVE_PROOF",
            abstract_representation_available=True,
            abstract_markup_sha256=sha(markup.encode()),
            abstract_text_characters=len(readable),
            normalized_source_artifact_created=False,
        )
    except Exception as exc:
        result.update(status="REFUSED", error_type=type(exc).__name__)
        # Assertion labels are fixed code constants; provider strings are never emitted.
        result["failed_predicate"] = (
            str(exc) if type(exc) is AssertionError else "JSON_OR_REPRESENTATION_PARSE"
        )
    return result


def read_interpreter(binding):
    """Exact retained invocation/link chain; generic evidence read_pin stays strict."""
    current = Path(binding["invocation_path"])
    assert current.is_absolute() and Path(sys.executable).absolute() == current, (
        "INTERPRETER_INVOCATION"
    )
    assert list(sys.version_info[:3]) == binding["version"], "INTERPRETER_VERSION"
    assert {
        name: getattr(sys.flags, name)
        for name in ("isolated", "ignore_environment", "no_user_site")
    } == {
        name: binding["flags"][name] for name in ("isolated", "ignore_environment", "no_user_site")
    }, "INTERPRETER_FLAGS"
    assert sys.dont_write_bytecode is binding["flags"]["dont_write_bytecode"], (
        "INTERPRETER_BYTECODE"
    )

    def identity(path):
        value = path.lstat()
        return {
            "path": str(path),
            "device": value.st_dev,
            "inode": value.st_ino,
            "mode": value.st_mode,
            "size": value.st_size,
            "mtime_ns": value.st_mtime_ns,
        }

    for link in binding["symlink_chain"]:
        assert str(current) == link["path"] and not any(p.is_symlink() for p in current.parents), (
            "INTERPRETER_CHAIN_PATH"
        )
        assert current.is_symlink(), "INTERPRETER_EXPECTED_LINK"
        assert identity(current) == {key: link[key] for key in identity(current)}, (
            "INTERPRETER_LINK_IDENTITY"
        )
        assert os.readlink(current) == link["target"], "INTERPRETER_LINK_TARGET"
        target = Path(link["target"])
        current = target if target.is_absolute() else current.parent / target
    target = binding["canonical_target"]
    assert current == Path(target["path"]) and current.resolve(strict=True) == current, (
        "INTERPRETER_CANONICAL_TARGET"
    )
    raw, observed = read_pin(current, target["sha256"])
    assert observed["bytes"] == target["bytes"], "INTERPRETER_TARGET_SIZE"
    assert identity(current) == {key: target[key] for key in identity(current)}, (
        "INTERPRETER_TARGET_IDENTITY"
    )
    for link in binding["symlink_chain"]:
        path = Path(link["path"])
        assert path.is_symlink() and not any(p.is_symlink() for p in path.parents), (
            "INTERPRETER_POST_LINK"
        )
        assert (
            identity(path) == {key: link[key] for key in identity(path)}
            and os.readlink(path) == link["target"]
        ), "INTERPRETER_POST_IDENTITY"
    return raw, observed


def request_parameters(request):
    """Validate only private invocation data; never import or contact a provider."""
    required = {
        "ready",
        "capture_source_sha256",
        "source_review",
        "root_selection",
        "interpreter_binding",
        "fixed_inputs",
        "doi",
        "output_directory",
    }
    assert type(request) is dict and set(request) == required and request["ready"] is True, (
        "PRIVATE_SELECTION_REQUIRED"
    )
    assert type(request["capture_source_sha256"]) is str and re.fullmatch(
        r"[0-9a-f]{64}", request["capture_source_sha256"]
    ), "SOURCE_HASH"
    doi = request["doi"]
    assert (
        type(doi) is str
        and doi == doi.lower()
        and re.fullmatch(r"10\.[0-9]{4,9}/[a-z0-9._;()/:-]+", doi)
    ), "SELECTED_DOI"
    query = 'DOI:"' + doi + '"'
    url_query = urlencode({"query": query, "format": "json", "resultType": "core", "pageSize": "2"})
    url = SOURCE_URL + "?" + url_query
    out_value = request["output_directory"]
    assert type(out_value) is str and Path(out_value).is_absolute(), "ABSOLUTE_PRIVATE_OUTPUT"
    out = Path(out_value)
    assert (
        out.parent.resolve(strict=True) == out.parent
        and out.parent.is_dir()
        and not os.path.lexists(out)
    ), "EXCLUSIVE_PRIVATE_OUTPUT"
    fixed = request["fixed_inputs"]
    required_inputs = {
        "capture_predecessor",
        "native_consumer",
        "native_text_extractor",
        "actual_library_miss",
        "actual_library_intent",
        "python",
        "prior_tuple_result",
        "prior_tuple_response",
    }
    assert type(fixed) is dict and set(fixed) == required_inputs, "FIXED_INPUT_EXTENT"
    for item in [*fixed.values(), request["source_review"]]:
        assert type(item) is dict and set(item) == {"path", "sha256"}, "PIN_SHAPE"
        assert type(item["path"]) is str and Path(item["path"]).is_absolute(), "PIN_PATH"
        assert type(item["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", item["sha256"]), (
            "PIN_HASH"
        )
    binding = request["interpreter_binding"]
    assert type(binding) is dict and set(binding) == {
        "invocation_path",
        "symlink_chain",
        "canonical_target",
        "version",
        "flags",
    }, "INTERPRETER_SHAPE"
    assert binding["version"] == [3, 13, 2] and all(type(v) is int for v in binding["version"]), (
        "RETAINED_INTERPRETER_VERSION"
    )
    assert binding["flags"] == {
        "isolated": 1,
        "ignore_environment": 1,
        "no_user_site": 1,
        "dont_write_bytecode": True,
    }, "RETAINED_INTERPRETER_FLAGS"
    assert (
        type(binding["flags"]) is dict
        and all(
            type(binding["flags"][name]) is int
            for name in ("isolated", "ignore_environment", "no_user_site")
        )
        and binding["flags"]["dont_write_bytecode"] is True
    ), "INTERPRETER_FLAG_TYPES"
    assert (
        type(binding["invocation_path"]) is str and Path(binding["invocation_path"]).is_absolute()
    ), "INTERPRETER_PATH"
    assert type(binding["symlink_chain"]) is list and len(binding["symlink_chain"]) <= 8, (
        "BOUNDED_INTERPRETER_CHAIN"
    )
    target = binding["canonical_target"]
    identity_fields = {"path", "device", "inode", "mode", "size", "mtime_ns"}
    assert type(target) is dict and set(target) == identity_fields | {"sha256", "bytes"}, (
        "TARGET_SHAPE"
    )
    for value in [target, *binding["symlink_chain"]]:
        assert type(value) is dict, "INTERPRETER_ENTRY"
        assert set(value) == (
            identity_fields | ({"sha256", "bytes"} if value is target else {"target"})
        ), "INTERPRETER_ENTRY_SHAPE"
        assert type(value["path"]) is str and Path(value["path"]).is_absolute(), (
            "INTERPRETER_ENTRY_PATH"
        )
        assert all(type(value[k]) is int and value[k] >= 0 for k in identity_fields - {"path"}), (
            "INTERPRETER_STAT_TYPES"
        )
        if value is not target:
            assert type(value["target"]) is str and value["target"], "LINK_TARGET"
    assert (
        type(target["bytes"]) is int
        and target["bytes"] > 0
        and type(target["sha256"]) is str
        and re.fullmatch(r"[0-9a-f]{64}", target["sha256"])
    ), "INTERPRETER_TARGET_PIN"
    assert fixed["python"] == {"path": binding["invocation_path"], "sha256": target["sha256"]}, (
        "INTERPRETER_PIN_CORRESPONDENCE"
    )
    selection = request["root_selection"]
    assert type(selection) is dict and set(selection) == {
        "selected_by",
        "selected_at_utc",
        "url",
        "maximum_requests",
    }, "ROOT_SELECTION_SHAPE"
    assert (
        selection["selected_by"] == "Root"
        and selection["url"] == url
        and type(selection["maximum_requests"]) is int
        and selection["maximum_requests"] == 1
    ), "ONE_SELECTED_ENDPOINT"
    assert type(selection["selected_at_utc"]) is str and selection["selected_at_utc"].endswith(
        "Z"
    ), "ACTUAL_SELECTION_TIME"
    datetime.fromisoformat(selection["selected_at_utc"].replace("Z", "+00:00"))
    return doi, query, url, url_query, out


def read_inputs(request, doi, url):
    pins, values = [], {}
    for name, item in request["fixed_inputs"].items():
        raw, observed = (
            read_interpreter(request["interpreter_binding"])
            if name == "python"
            else read_pin(item["path"], item["sha256"])
        )
        pins.append(observed)
        values[name] = raw
    diag = load(values["actual_library_miss"])
    intent = load(values["actual_library_intent"])
    assert diag["system_exit_code"] == 1 and diag["pinned_source_before_after"] == "MATCH"
    assert any(
        e["function"] == "retrieve"
        and e["function_first_line"] == 499
        and e["line"] == 525
        and e.get("numeric_branch_counts") == {"hashes_count": 0, "matches_count": 0}
        for e in diag["events"]
    )
    assert intent["argv"][-5:] == ["get", "--id", "doi:" + doi, "--kind", "abstract"]
    prior_tuple = load(values["prior_tuple_result"])
    prior_envelope = load(values["prior_tuple_response"])
    assert (
        prior_tuple["reported_exit"] == 1
        and prior_tuple["network_requests_attempted"] == 1
        and prior_tuple["postchecks"] == "MATCH"
    )
    assert prior_envelope["hitCount"] == 0 and prior_envelope["resultList"]["result"] == []
    review = request["source_review"]
    assert type(review) is dict and set(review) == {"path", "sha256"}
    _, review_pin = read_pin(review["path"], review["sha256"])
    pins.append(review_pin)
    selection = request["root_selection"]
    assert type(selection) is dict and set(selection) == {
        "selected_by",
        "selected_at_utc",
        "url",
        "maximum_requests",
    }
    assert (
        selection["selected_by"] == "Root"
        and selection["url"] == url
        and selection["maximum_requests"] == 1
    )
    assert type(selection["selected_at_utc"]) is str and selection["selected_at_utc"].endswith("Z")
    datetime.fromisoformat(selection["selected_at_utc"].replace("Z", "+00:00"))
    return pins


def main():
    assert READY, "Disabled; exact Root selection required"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True)
    parser.add_argument("--request-sha256", required=True)
    args = parser.parse_args()
    request_path = Path(args.request)
    assert request_path.is_absolute(), "Absolute private request required"
    request_raw, request_pin = read_pin(request_path, args.request_sha256)
    assert len(request_raw) <= 128 * 1024, "Bounded private request required"
    request = load(request_raw)
    doi, query, url, url_query, out = request_parameters(request)
    producer = Path(__file__).resolve()
    producer_raw = producer.read_bytes()
    assert request["capture_source_sha256"] == sha(producer_raw)
    pins = read_inputs(request, doi, url)
    assert out.parent.resolve(strict=True) == out.parent and not os.path.lexists(out)
    out.mkdir(mode=0o700)
    os.umask(0o077)
    intent = {
        "started_at_utc": now(),
        "producer_sha256": sha(producer_raw),
        "request_pin": request_pin,
        "inputs": pins,
        "method": "GET",
        "url": url,
        "headers": REQUEST_HEADERS,
        "root_selection": request["root_selection"],
        "limits": {
            "requests": 1,
            "redirects": 0,
            "deadline_seconds": 60,
            "maximum_body_bytes": LIMIT,
        },
        "configured_catalog_miss_only": True,
        "CBORG403_preserved_no_probe": True,
    }
    save(out, "INTENT.json", encoded(intent))
    response, body, error = capture(url, url_query)
    body_pin = save(out, "response.body", body)
    response_pin = save(out, "RESPONSE.json", encoded({**response, "error": error}))
    validation = validate_response(response, body, error, doi, url)
    validation_pin = save(out, "VALIDATION.json", encoded(validation))
    provenance = {
        "provider": "Europe PMC",
        "dataset": "Europe PMC MED core record",
        "dataset_version": validation.get("api_version", ""),
        "retrieved_at": response["request_finished_at_utc"] if response["body_complete"] else None,
        "source_modified_at": None,
        "request": {
            "method": "GET",
            "parameters": {"query": query, "format": "json", "limit": "2"},
            "body_sha256": None,
            "summary": "One exact selected DOI response; returned MED identity requires actual validation, inherited PMID is unverified and no excerpt is selected.",
        },
    }
    provenance_pin = save(out, "artifact-provenance.json", encoded(provenance))
    post_error = None
    try:
        for item in [request_pin, *pins]:
            read_pin(item["path"], item["sha256"])
        read_interpreter(request["interpreter_binding"])
        assert producer.read_bytes() == producer_raw
    except Exception as exc:
        post_error = {"error_type": type(exc).__name__}
    success = (
        validation["identity_verified"]
        and validation["abstract_representation_available"]
        and post_error is None
    )
    result = {
        "finished_at_utc": now(),
        "status": validation["status"],
        "reported_exit": 0 if success else 1,
        "body": body_pin,
        "response": response_pin,
        "validation": validation_pin,
        "provenance": provenance_pin,
        "postchecks": "MATCH" if post_error is None else "FAILED",
        "postcheck_error": post_error,
        "source_url_for_library": SOURCE_URL,
        "artifact_id": (
            "source:europepmc:PMID" + validation["primary_identity"]["pmid"] + "-core-json"
        )
        if validation["identity_verified"]
        else None,
        "network_requests_attempted": 1,
        "body_complete": response["body_complete"],
        "library_registration_performed": False,
        "source_quoted": False,
        "native_calls": 0,
        "scientific_approval": False,
        "calibration_credit": 0,
        "production_credit": 0,
        "rights": "unknown",
    }
    result_pin = save(out, "RESULT.json", encoded(result))
    print(json.dumps({"result": result_pin, "status": result["status"]}, sort_keys=True))
    return result["reported_exit"]


if __name__ == "__main__":
    sys.exit(main())
