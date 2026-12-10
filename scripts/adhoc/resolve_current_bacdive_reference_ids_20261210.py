"""Read only enrolled BacDive reference IRIs, retaining each result and query (2026-12-10)."""

import argparse
import collections
import fcntl
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bacdive_private_report_20261210 import publish

ENDPOINT = "https://sparql.dsmz.de/api/bacdive"
BASE = "https://purl.dsmz.de/bacdive/reference/"
KIND = "https://purl.dsmz.de/schema/Reference"
IDENTIFIER = "http://purl.org/dc/terms/identifier"
SEE = "http://www.w3.org/2000/01/rdf-schema#seeAlso"
DOC_TYPE = "https://purl.dsmz.de/schema/hasDocumentType"
FIELDS = {IDENTIFIER, SEE, DOC_TYPE}
COHORT = "d8fb886ef38fe9f856f3025ea5e1d8a79d4d356541a7fb01e8d143738c2f4823"
PILOT = "28677"
BATCH = 32
QUERY = Path(__file__).with_name("check_bacdive_reference_identifier_20261210.rq")
DOI = re.compile(r"10\.[0-9]{4,9}/[^\s<>\"#?]+", re.I)
PMID = re.compile(r"(?:PMID\s*:\s*|PubMed\s*:\s*)([1-9][0-9]*)", re.I)


def encode(value):
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stamp():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def roster(path):
    data = path.read_bytes()
    if sha(data) != COHORT:
        raise ValueError("Historical reference cohort digest differs")
    obj = json.loads(data)
    ids = {i for row in obj["originals"] for i in row["target_ids"]}
    if (
        ids != set(obj["target_number_matches"])
        or len(ids) != 3527
        or len(obj["originals"]) != 11154
    ):
        raise ValueError("Frozen original or target roster differs")
    if PILOT not in ids or not all(re.fullmatch(r"[1-9][0-9]*", i) for i in ids):
        raise ValueError("Expected enrolled positive numeric references")
    return sorted(ids - {PILOT}, key=int)


def query_bytes(ids):
    if not ids or len(ids) > BATCH or len(set(ids)) != len(ids):
        raise ValueError("Invalid finite SPARQL request")
    if any(not re.fullmatch(r"[1-9][0-9]*", i) for i in ids):
        raise ValueError("Unrecognized reference token")
    template = QUERY.read_text()
    if template.count("__REFERENCE_IRIS__") != 1:
        raise ValueError("Missing or ambiguous query template")
    return template.replace("__REFERENCE_IRIS__", " ".join(f"<{BASE}{i}>" for i in ids)).encode()


def value_id(prop, text):
    literal = text.strip()
    if prop == IDENTIFIER:
        plain = re.sub(r"^doi\s*:\s*", "", literal, flags=re.I)
        if DOI.fullmatch(plain):
            return "identifier_dois", plain.lower()
        matched = PMID.fullmatch(literal)
        if matched:
            return "identifier_pmids", matched[1]
    if prop not in {IDENTIFIER, SEE}:
        return None
    try:
        url = urlsplit(literal)
    except ValueError:
        return None
    if url.scheme.lower() not in {"http", "https"} or url.username or url.password:
        return None
    host = url.netloc.lower()
    path = unquote(url.path)
    if host in {"doi.org", "dx.doi.org", "www.doi.org"} and DOI.fullmatch(path[1:]):
        return "url_dois", path[1:].lower()
    if host in {"pubmed.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov"}:
        pattern = (
            r"/([1-9][0-9]*)/?"
            if host.startswith("pubmed.")
            else r"/(?:pubmed|pubmed/articles)/([1-9][0-9]*)/?"
        )
        match = re.fullmatch(pattern, path, re.I)
        if match:
            return "url_pmids", match[1]
    return None


def read_rows(raw, ids):
    answer = json.loads(raw)
    names = ["reference", "kind", "property", "value"]
    if answer.get("head", {}).get("vars") != names or "exception" in answer:
        raise ValueError("Unexpected SPARQL result schema")
    grouped = collections.defaultdict(list)
    allowed = {BASE + i for i in ids}
    for row in answer["results"]["bindings"]:
        ref = row["reference"]
        if ref.get("type") != "uri" or ref["value"] not in allowed or set(row) - set(names):
            raise ValueError("Off-roster SPARQL binding")
        if "kind" in row and row["kind"] != {"type": "uri", "value": KIND}:
            raise ValueError("Unexpected RDF type")
        if ("property" in row) != ("value" in row):
            raise ValueError("Unpaired bibliography predicate and value")
        if "property" in row:
            pred, val = row["property"], row["value"]
            if (
                pred.get("type") != "uri"
                or pred["value"] not in FIELDS
                or val.get("type") not in {"literal", "uri"}
            ):
                raise ValueError("Unrecognized result value or predicate")
        grouped[ref["value"]].append(row)
    if set(grouped) != allowed:
        raise ValueError("Response omits an enrolled VALUES row, including explicit misses")
    results = {}
    for i in ids:
        rows = grouped[BASE + i]
        typed = {"kind" in row for row in rows}
        if len(typed) != 1 or len({encode(row) for row in rows}) != len(rows):
            raise ValueError("Inconsistent or duplicate DISTINCT result")
        rdf_reference = typed.pop()
        raw_values = []
        classified = {
            k: set() for k in ("identifier_dois", "url_dois", "identifier_pmids", "url_pmids")
        }
        for row in rows:
            if "property" not in row:
                if len(rows) != 1:
                    raise ValueError("Empty optional value alongside a populated result")
                continue
            p, v = row["property"]["value"], row["value"]
            raw_values.append({"property": p, "value": v})
            token = value_id(p, v["value"])
            if token:
                classified[token[0]].add(token[1])
        dois = sorted(classified["identifier_dois"] | classified["url_dois"])
        pmids = sorted(classified["identifier_pmids"] | classified["url_pmids"])
        status = "UNIQUE_DOI" if dois else "NO_DOI"
        if len(dois) > 1 or len(pmids) > 1:
            status = "CONFLICT"
        if not rdf_reference:
            status = "UNCONFIRMED_TYPE" if raw_values else "NO_REFERENCE"
        results[i] = {
            "reference_id": i,
            "rdf_reference": rdf_reference,
            "status": status,
            "unique_doi": dois[0] if status == "UNIQUE_DOI" else None,
            "doi_keys": dois,
            "pmid_keys": pmids,
            **{k: sorted(v) for k, v in classified.items()},
            "raw_values": raw_values,
            "source_part_sha256": sha(raw),
        }
    return results


def fetch(group, query, ids):
    group.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = sha(query)
    dest = group / key
    if not dest.exists():
        time.sleep(1)
        with tempfile.TemporaryDirectory(dir=group) as temporary:
            stage = Path(temporary)
            publish(stage / "request.rq", query)
            started = stamp()
            cmd = [
                "curl",
                "--silent",
                "--show-error",
                "--fail",
                "--max-time",
                "65",
                "--get",
                ENDPOINT,
                "-H",
                "Accept: application/sparql-results+json",
                "--data-urlencode",
                f"query@{stage / 'request.rq'}",
                "--output",
                str(stage / "response.srj"),
                "--write-out",
                "%{http_code} %{content_type}",
            ]
            outcome = subprocess.run(cmd, capture_output=True, check=True, text=True).stdout
            ended = stamp()
            if not outcome.startswith("200 ") or outcome[4:].split(";")[0] not in {
                "application/sparql-results+json",
                "application/json",
            }:
                raise ValueError("Unexpected HTTP status or content type")
            raw = (stage / "response.srj").read_bytes()
            read_rows(raw, ids)
            (stage / "response.srj").chmod(0o600)
            publish(
                stage / "receipt.json",
                encode(
                    {
                        "ids": ids,
                        "endpoint": ENDPOINT,
                        "started_utc": started,
                        "finished_utc": ended,
                        "request_sha256": key,
                        "response_sha256": sha(raw),
                        "response_bytes": len(raw),
                        "http": outcome,
                    }
                ),
            )
            os.rename(stage, dest)
    return reopen(group, query, ids)


def reopen(group, query, ids):
    part = group / sha(query)
    info = json.loads((part / "receipt.json").read_bytes())
    raw = (part / "response.srj").read_bytes()
    if (part / "request.rq").read_bytes() != query or info["request_sha256"] != sha(query):
        raise ValueError("Checkpoint request differs")
    if (
        info["ids"] != ids
        or info["endpoint"] != ENDPOINT
        or info["response_sha256"] != sha(raw)
        or info["response_bytes"] != len(raw)
    ):
        raise ValueError("Checkpoint source identity differs")
    return info, read_rows(raw, ids)


def report(parts, references):
    return {
        "cohort_sha256": COHORT,
        "endpoint": ENDPOINT,
        "query_template_sha256": sha(QUERY.read_bytes()),
        "queried_utc_range": [
            min(p["started_utc"] for p in parts),
            max(p["finished_utc"] for p in parts),
        ],
        "parts": parts,
        "references": references,
        "status_counts": dict(collections.Counter(v["status"] for v in references.values())),
        "new_scientific_assessments": 0,
    }


def run(args):
    remaining = roster(args.cohort)
    read = fetch if args.acquire else reopen
    parts_dir = args.cache / "responses"
    args.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (args.cache / "reader.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        first, refs = read(parts_dir, query_bytes([PILOT]), [PILOT])
        pilot = report([first], refs)
        row = refs[PILOT]
        if (
            row["status"] != "UNIQUE_DOI"
            or row["identifier_dois"] != ["10.1099/ijs.0.65520-0"]
            or row["identifier_dois"] != row["url_dois"]
        ):
            raise ValueError("Positive independent canary fails its DOI-literal and URL checks")
        if args.verified_pilot is None:
            publish(args.out, encode(pilot), allow_identical=True)
            return
        if args.verified_pilot.read_bytes() != encode(pilot):
            raise ValueError("Saved same-path pilot differs")
        parts = [first]
        for n in range(0, len(remaining), BATCH):
            ids = remaining[n : n + BATCH]
            info, rows = read(parts_dir, query_bytes(ids), ids)
            refs.update(rows)
            parts.append(info)
            print(f"{len(refs)}/3527 reference IDs checked", flush=True)
        if set(refs) != set(remaining) | {PILOT}:
            raise ValueError("Incomplete final roster")
        publish(args.out, encode(report(parts, refs)), allow_identical=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cohort", "cache", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    parser.add_argument(
        "--acquire", action="store_true", help="Fetch missing enrolled requests serially"
    )
    run(parser.parse_args())


if __name__ == "__main__":
    main()
