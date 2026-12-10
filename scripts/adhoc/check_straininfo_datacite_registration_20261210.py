"""Check frozen StrainInfo DOI keys with sparse, read-only DataCite queries, 2026-12-10.

Use one frozen key, one bounded page and then the remaining exact-key pages.
Keep source responses and per-key findings in the caller's private directory.
"""

import argparse
import gzip
import hashlib
import io
import json
import math
import re
import tarfile
import time
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from bacdive_private_report_20261210 import publish

ROSTER_SHA = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
REGEX = re.compile(r"10\.60712/si-id([0-9]+)\.([0-9]+)")
ENDPOINT = "https://api.datacite.org/dois"
BATCH = 200
MAX_BYTES = 1_000_000
SINGLE_SHA = "ff7891f36e66a45bc5e4de98d4963d1ca33d9aeeb51dac592dd0f16012737904"
FIRST_SHA = "40438d0acceddd521bf282e3b107b72daeadae8125d964fd7464b503341a3989"
FULL_PAGE_MANIFEST_SHA = "7a49451d82e250bd8d001448cdf967ec7d568accca918a70df74d2f062c3063b"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def roster(path):
    data = path.read_bytes()
    if sha(data) != ROSTER_SHA:
        raise ValueError("Unexpected frozen roster")
    keys = [k for k in gzip.decompress(data).decode().splitlines() if REGEX.fullmatch(k)]
    if len(keys) != 46_260 or keys != sorted(set(keys)):
        raise ValueError("Frozen StrainInfo cohort mismatch")
    return keys


def request_params(keys):
    suffixes = " OR ".join('"' + key.split("/")[1] + '"' for key in keys)
    return {
        "prefix": "10.60712",
        "query": f"suffix:({suffixes})",
        "disable-facets": "true",
        "fields[dois]": "doi,types,url",
        "page[size]": str(len(keys)),
    }


def verify(data, keys):
    source = json.loads(data)
    link = urlsplit(source["links"]["self"])
    params = {k: [v] for k, v in request_params(keys).items()}
    if (link.scheme, link.netloc, link.path) != ("https", "api.datacite.org", "/dois") or parse_qs(
        link.query
    ) != params:
        raise ValueError("The server echoed another request")
    rows = source["data"]
    meta = source["meta"]
    if (
        type(rows) is not list
        or not all(type(meta[k]) is int for k in ("total", "page", "totalPages"))
        or meta["total"] != len(rows)
        or meta["page"] != 1
        or meta["totalPages"] != int(bool(rows))
        or source["links"].get("next")
    ):
        raise ValueError("Incomplete or unexpected source page")
    found = {}
    wanted = set(keys)
    for row in rows:
        attributes = row["attributes"]
        key = row["id"]
        if (
            row["type"] != "dois"
            or row.get("relationships")
            or set(attributes) != {"doi", "types", "url"}
            or key != attributes["doi"]
            or key not in wanted
            or key in found
        ):
            raise ValueError("Unexpected identifier, fields, or duplicate in response")
        strain_number = REGEX.fullmatch(key)[1]
        typ = attributes["types"].get("resourceTypeGeneral")
        target = attributes["url"]
        if (typ is not None and not isinstance(typ, str)) or (
            target is not None and not isinstance(target, str)
        ):
            raise ValueError("Malformed registered type or landing URL")
        found[key] = {
            "resource_type_general": typ,
            "registered_url": target,
            "landing_id_matches": target == f"https://straininfo.dsmz.de/strain/{strain_number}",
        }
    return {key: found.get(key) for key in keys}


def load_page(directory, name, keys, fetch):
    path = directory / (name + ".json")
    if fetch and not path.exists():
        req = Request(
            ENDPOINT + "?" + urlencode(request_params(keys)),
            headers={
                "Accept": "application/vnd.api+json",
                "User-Agent": "EdgeMech-bibliographic-audit/1",
            },
        )
        for attempt in range(3):
            try:
                with urlopen(req, timeout=40) as response:
                    data = response.read(MAX_BYTES + 1)
                    if (
                        response.status != 200
                        or response.geturl() != req.full_url
                        or len(data) > MAX_BYTES
                    ):
                        raise ValueError("Unexpected HTTP source, status or size")
                break
            except HTTPError as exc:
                if attempt == 2 or exc.code not in (429, 502, 503, 504):
                    raise
                pause = exc.headers.get("Retry-After")
                if pause is not None and not pause.isdigit():
                    raise  # Stop so a dated instruction can be honored by the operator.
                time.sleep(max(10 * 2**attempt, int(pause or 0)))
        verify(data, keys)
        publish(path, data)
    data = path.read_bytes()
    return verify(data, keys), sha(data)


def run(args):
    keys = roster(args.roster)
    single, single_sha = load_page(
        args.directory, "single-list", keys[:1], args.fetch and args.phase == "single"
    )
    first = single[keys[0]]
    if (
        single_sha != SINGLE_SHA
        or not first
        or first["resource_type_general"] != "Dataset"
        or not first["landing_id_matches"]
    ):
        raise ValueError("Single-key dataset registration and landing ID did not verify")
    results = single
    page_pins = {}
    requested = {}
    if args.phase != "single":
        results = {}
        batches = [keys[i : i + BATCH] for i in range(0, len(keys), BATCH)]
        for index, batch in enumerate(batches if args.phase == "full" else batches[:1]):
            # The complete run reopens the saved first page before making further requests.
            may_fetch = args.fetch and (args.phase == "page" or index > 0)
            name = f"page-{index + 1:03}"
            cached = (args.directory / (name + ".json")).exists()
            accepted, page_pins[name] = load_page(args.directory, name, batch, may_fetch)
            requested[name] = batch
            if index == 0 and (page_pins[name] != FIRST_SHA or accepted[keys[0]] != first):
                raise ValueError("The single-key result differs on the first page")
            results.update(accepted)
            if may_fetch and not cached:
                print(name, len(accepted), page_pins[name], flush=True)
                time.sleep(1.0)
    page_manifest = "".join(f"{pin}  {name}.json\n" for name, pin in sorted(page_pins.items()))
    if args.phase == "full" and sha(page_manifest.encode()) != FULL_PAGE_MANIFEST_SHA:
        raise ValueError("Source pages differ from the frozen DataCite snapshot")
    n = len(results)
    registered = [r for r in results.values() if r is not None]
    report = {
        "phase": args.phase,
        "frozen_cohort": len(keys),
        "selected": n,
        "outside_selected": len(keys) - n,
        "not_returned": n - len(registered),
        "resource_types": dict(
            Counter(r["resource_type_general"] or "unspecified" for r in registered)
        ),
        "dataset_and_landing_id_match": sum(
            r["resource_type_general"] == "Dataset" and r["landing_id_matches"] for r in registered
        ),
        "roster_sha256": ROSTER_SHA,
        "single_sha256": single_sha,
        "expected_full_pages": math.ceil(len(keys) / BATCH),
        "page_sha256": page_pins,
        "page_manifest_sha256": sha(page_manifest.encode()),
        "requested_dois_by_page": requested,
        "registrations": results,
        "scientific_review_credit": 0,
    }
    raw = (json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode()
    data = gzip.compress(raw, mtime=0)
    publish(args.out, data, allow_identical=True)
    if args.archive:
        buffer = io.BytesIO()
        with tarfile.open(mode="w", fileobj=buffer, format=tarfile.USTAR_FORMAT) as archive:
            for name, expected in {"single-list": single_sha, **page_pins}.items():
                filename = name + ".json"
                page = (args.directory / filename).read_bytes()
                if sha(page) != expected:
                    raise ValueError("The verified source bytes changed before archiving")
                info = tarfile.TarInfo(filename)
                info.size = len(page)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(page))
        publish(args.archive, gzip.compress(buffer.getvalue(), mtime=0), allow_identical=True)
    print(sha(data), n, report["resource_types"], report["dataset_and_landing_id_match"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "directory", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--phase", choices=("single", "page", "full"), required=True)
    cli.add_argument(
        "--fetch", action="store_true", help="Anonymous GET for missing enrolled source pages"
    )
    cli.add_argument(
        "--archive", type=Path, help="Archive the original sparse responses after verification"
    )
    run(cli.parse_args())
