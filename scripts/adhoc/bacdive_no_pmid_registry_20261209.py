"""Resolve the 99 unclassified #522 keys without a same-item PMID, 2026-12-09.

Read the authenticated roster and any matching Crossref artifacts in the shared
library. Cache only public registry metadata. Replay using the saved responses.
"""

import argparse
import gzip
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

from bacdive_same_item_pmids_20261209 import publish

ROSTER = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"
CANARY = "10.1007/bf00305357"
CROSSREF = "https://api.crossref.org/works"
DATACITE = "https://api.datacite.org/dois/"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (
        json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def select_rows(payload):
    if digest(payload) != ROSTER:
        raise ValueError("wrong #522 roster")
    keys = json.loads(gzip.decompress(payload))["doi_keys"]
    rows = {
        doi: item["metadata_triage"]
        for doi, item in keys.items()
        if item["resource_type_from_scheme"] == "unclassified" and not item["same_item_pmids"]
    }
    if len(rows) != 99 or CANARY not in rows:
        raise ValueError("unexpected #522 population")
    return rows


def local_sources(root, targets):
    sources = {}
    for path in sorted((root / "records").glob("*.json")):
        record = json.loads(path.read_bytes())
        url = record.get("source_url") or ""
        if record.get("kind") != "artifact" or not url.startswith(CROSSREF + "/"):
            continue
        doi = unquote(url.removeprefix(CROSSREF + "/")).lower()
        if doi not in targets:
            continue
        sha = record["object_sha256"]
        data = (root / "objects/sha256" / sha[:2] / sha).read_bytes()
        if digest(data) != sha:
            raise ValueError("shared-library object mismatch")
        item = parse(doi, "Crossref", json.loads(data))
        if item is None:
            raise ValueError("empty local registry object")
        if doi in sources and sources[doi]["metadata"] != item:
            raise ValueError("inconsistent local registry records")
        sources[doi] = {"provider": "Crossref", "url": url, "sha256": sha, "metadata": item}
    return sources


def parse(doi, provider, response):
    if provider == "Crossref":
        if response.get("status") != "ok":
            raise ValueError("unrecognized Crossref response")
        record = response["message"]
        if response.get("message-type") == "work-list":
            items = record["items"]
            total = record["total-results"]
            if type(total) is not int or not isinstance(items, list):
                raise ValueError("invalid Crossref result count or items")
            if len(items) != total or len(items) > 1:
                raise ValueError("ambiguous Crossref result")
            if not items:
                return None
            record = items[0]
        elif response.get("message-type") != "work":
            raise ValueError("unexpected Crossref representation")
        identifier, resource, titles = record["DOI"], record["type"], record.get("title", [])
    else:
        item = response["data"]
        record = item["attributes"]
        identifier = item["id"]
        if record["doi"].lower() != doi:
            raise ValueError("unexpected DataCite attributes DOI")
        resource = record["types"]["resourceTypeGeneral"]
        titles = [row["title"] for row in record.get("titles", [])]
    if identifier.lower() != doi or not isinstance(resource, str) or not resource.strip():
        raise ValueError("registry identity or type mismatch")
    if not isinstance(titles, list) or any(not isinstance(title, str) for title in titles):
        raise ValueError("invalid registry title")
    return {"doi": identifier, "type": resource, "titles": titles}


def request_url(doi, provider):
    if provider == "Crossref":
        return (
            CROSSREF
            + "?"
            + urlencode({"filter": f"doi:{doi}", "select": "DOI,type,title", "rows": "2"})
        )
    return DATACITE + doi + "?" + urlencode({"fields[dois]": "doi,titles,types"})


def response_for(doi, provider, cache, offline):
    url = request_url(doi, provider)
    path = cache / (digest(url.encode()) + ".json")
    if path.exists():
        return json.loads(path.read_bytes())
    if offline:
        raise FileNotFoundError(f"Missing saved {provider} response for {doi}")
    status, body = None, None
    for attempt in range(3):
        time.sleep(0.3 if not attempt else 2**attempt)
        try:
            request = Request(
                url, headers={"Accept": "application/json", "User-Agent": "EdgeMech-metadata/1.0"}
            )
            with urlopen(request, timeout=20) as result:
                status = result.status
                body = json.load(result)
            break
        except HTTPError as exc:
            status = exc.code
            if status != 429 and status < 500:
                break
            if exc.headers.get("Retry-After", "").isdigit():
                delay = int(exc.headers["Retry-After"])
                if delay > 60:
                    break
                time.sleep(delay)
        except (URLError, TimeoutError):
            status = "transport_error"
    value = {"url": url, "status": status, "body": body}
    publish(path, encoded(value))
    return value


def resolve(doi, local, cache, offline):
    if doi in local:
        return {"state": "resolved", "source": "existing_library", **local[doi]}
    checked = []
    for provider in ("Crossref", "DataCite"):
        saved = response_for(doi, provider, cache, offline)
        url = request_url(doi, provider)
        if saved["url"] != url:
            raise ValueError("cache request mismatch")
        status = saved["status"]
        checked.append(
            {"provider": provider, "url": url, "status": status, "sha256": digest(encoded(saved))}
        )
        if status == 404:
            continue
        if status != 200:
            return {"state": "registry_error", "checked": checked}
        item = parse(doi, provider, saved["body"])
        if item is not None:
            return {
                "state": "resolved",
                "source": "selective_api",
                "provider": provider,
                "metadata": item,
                "checked": checked,
            }
    return {"state": "missing_at_both_registries", "checked": checked}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "library", "cache", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    targets = select_rows(args.roster.read_bytes())
    selected = [CANARY] if args.phase == "canary" else sorted(targets)
    args.cache.mkdir(mode=0o700, exist_ok=True)
    local = local_sources(args.library, selected)
    records = {
        doi: {"bacdive_metadata": targets[doi], **resolve(doi, local, args.cache, args.offline)}
        for doi in selected
    }
    if args.phase == "canary" and records[CANARY]["state"] != "resolved":
        raise ValueError(f"canary failed: {records[CANARY]['state']}")
    types = Counter(
        (r["provider"] + "/" + r["metadata"]["type"])
        for r in records.values()
        if r["state"] == "resolved"
    )
    states = Counter(r["state"] for r in records.values())
    data = encoded(
        {
            "phase": args.phase,
            "prior_roster_sha256": ROSTER,
            "registry_types": types,
            "states": states,
            "records": records,
        }
    )
    publish(args.out, data)
    print(args.phase, digest(data), dict(states), dict(types))


if __name__ == "__main__":
    main()
