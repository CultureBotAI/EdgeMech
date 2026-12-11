"""Find exact retained registry records for 87 OpenAlex DOI candidates, 2026-12-11.

Follow-up to the saved OpenAlex/ESummary comparison. Inputs are a local M1
source inventory and pinned OpenAlex report. Output is a private metadata and
source-byte ledger. No retrieval, registry request or library transfer.
"""

import argparse
import gzip
import io
import json
import subprocess
import tarfile
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from bacdive_private_report_20261210 import publish
from compare_residual_openalex_bibliography_20261211 import FULL, encoded
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INPUT = "unresolved-1083-openalex-identity-20261211/full.json"
FIRST = "10.1016/s0300-9084(77)80145-4"
CONTROL = "10.29252/ibj.23.3.209"
CONTROL_SOURCE = "pubmed-two-journal-identifiers-20261211/crossref-record-30797225.json"
CONTROL_SHA = "913d099257227485451ac0b40ac7f4ef01f3d59ad23c065fb1a0c3ed5afd1d38"
GLOBS = (
    "*crossref*",
    "*datacite*",
    "*doi.org*",
    "*doi-org*",
    "*doiorg*",
    "*csl*.json",
    "**/crossref/**",
    "bacdive-99-registry-20261209/http/*",
    "datacite-straininfo-registrations-20261210/page-*.json",
    "datacite-straininfo-registrations-20261210/single-response.json",
    "datacite-straininfo-registrations-20261210/*.tar.gz",
    "pubmed-two-journal-identifiers-20261211/handle-*.json",
    "pubmed-two-journal-identifiers-20261211/registry-two-pmids.zip",
    "six-med-abstract-field-20261210/responses/*.json",
    "six-med-abstract-field-20261210/registry*.zip",
    "bacdive-exception-article-access-20261210/cross-pilot-raw.zip",
    "literature-463-crossref-abstracts-20261210/canary.response",
)
EXTENSIONS = (".json", ".json.gz", ".response", ".zip", ".tar.gz")
EXCLUDE = {"openalex-87-doi-registry-20261211", "openalex87-retained-registry-check-20261211"}


def inventory(root):
    command = ["rg", "--files", "--null", "--no-ignore", "--hidden"]
    for pattern in GLOBS:
        command.extend(["--iglob", pattern])
    for pattern in (
        "!**/.git/**",
        "!**/.venv/**",
        "!**/node_modules/**",
        "!**/pytest*/**",
        "!**/dist*/**",
        "!**/build/**",
        "!**/gates*/**",
    ):
        command.extend(["--glob", pattern])
    raw = subprocess.run(command, cwd=root, check=True, capture_output=True).stdout
    result = {}
    for entry in sorted(raw.decode().split("\0")):
        rel = Path(entry)
        if entry.endswith(EXTENSIONS) and rel.parts[0] not in EXCLUDE:
            path = root / rel
            if not path.is_symlink() and path.is_file():
                result[entry] = digest(path.read_bytes())
    require(result.get(CONTROL_SOURCE) == CONTROL_SHA, "Registry control is missing")
    return result


def responses(name, data):
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                if info.filename.endswith((".response", ".json")):
                    yield info.filename, archive.read(info)
    elif name.endswith(".tar.gz"):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for info in archive:
                if info.isfile() and info.name.endswith((".response", ".json")):
                    yield info.name, archive.extractfile(info).read()
    else:
        yield None, gzip.decompress(data) if name.endswith(".gz") else data


def records(obj):
    if not isinstance(obj, dict):
        return
    if "body" in obj and type(obj.get("status")) is int and obj["status"] == 200:
        obj = obj["body"]
        if not isinstance(obj, dict):
            return
    kind = obj.get("message-type")
    if kind in ("work", "work-list") and obj.get("status") == "ok":
        msg = obj["message"]
        direct = [msg] if kind == "work" else msg["items"]
        for i, record in enumerate(direct):
            doi = record.get("DOI")
            if doi:
                yield (
                    doi,
                    (
                        "Crossref",
                        "/message" if kind == "work" else f"/message/items/{i}",
                        record.get("title"),
                        record.get("type"),
                        record.get("relation"),
                        record.get("update-to"),
                        record.get("version"),
                    ),
                )
    data = obj.get("data")
    values = data if isinstance(data, list) else [data]
    for i, record in enumerate(values):
        if isinstance(record, dict) and record.get("type") == "dois":
            attrs = record.get("attributes", {})
            doi = attrs.get("doi")
            require(doi and doi.lower() == record["id"].lower(), "Conflicting DataCite identifier")
            yield (
                doi,
                (
                    "DataCite",
                    f"/data/{i}" if isinstance(data, list) else "/data",
                    attrs.get("titles"),
                    attrs.get("types"),
                    attrs.get("relatedIdentifiers"),
                    None,
                    attrs.get("version"),
                ),
            )
    status = obj.get("responseCode")
    if type(status) is int and status == 1 and isinstance(obj.get("values"), list):
        handle = obj.get("handle", "")
        if handle.lower().startswith("10."):
            locations = [v["data"]["value"] for v in obj["values"] if v["type"] == "URL"]
            yield handle, ("DOI.org handle", "/handle", None, None, None, None, None, locations)


def compare(root, paths, wanted):
    hits = []
    mentions = []
    counts = Counter()
    for name, expected in paths.items():
        raw = checked_file(root / name, expected)
        for member, body in responses(name, raw):
            counts["source_units"] += 1
            try:
                obj = json.loads(body)
                text = json.dumps(obj, ensure_ascii=False).lower()
            except (ValueError, UnicodeDecodeError):
                counts["non_json_units"] += 1
                obj = None
                text = body.decode("utf-8", errors="replace").lower()
            for doi in sorted(wanted):
                if doi in text:
                    mentions.append(
                        dict(
                            doi=doi,
                            source_path=name,
                            member=member,
                            source_response_sha256=digest(body),
                        )
                    )
            for doi, fields in records(obj):
                provider, pointer, title, kind, related, updates, version, *urls = fields
                counts[provider] += 1
                key = doi.lower()
                if key in wanted:
                    hit = dict(
                        doi=key,
                        provider=provider,
                        source_path=name,
                        file_sha256=expected,
                        member=member,
                        source_response_sha256=digest(body),
                        record_pointer=pointer,
                        title=title,
                        type=kind,
                        relations=related,
                        updates=updates,
                        version=version,
                    )
                    if urls:
                        hit["resolver_locations"] = urls[0]
                    hits.append(hit)
    return dict(counts=counts, hits=hits, literal_mentions=mentions)


def read_candidates(root):
    report = json.loads(checked_file(root / INPUT, FULL))
    candidates = {}
    for uid, group in report["by_pmid"].items():
        if group["status"] == "same_work_doi":
            (work,) = group["matches"]
            doi = work["doi"]
            require(
                work["work_doi"] == work["typed_doi"]
                and urlsplit(work["work_doi"]).path[1:].lower() == doi,
                "OpenAlex work DOI differs",
            )
            require(doi not in candidates, "Duplicate candidate DOI")
            candidates[doi] = uid
    require(
        len(candidates) == report["counts"]["same_work_doi"] == 87 and FIRST in candidates,
        "Different DOI cohort",
    )
    return candidates


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["inventory", "pilot", "full"])
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--inventory-sha256")
    args = cli.parse_args()
    if args.phase == "inventory":
        publish(args.out / "inventory.json", encoded(inventory(args.root)))
        return
    require(args.inventory_sha256, "An inventory digest is required")
    paths = json.loads(checked_file(args.out / "inventory.json", args.inventory_sha256))
    candidates = read_candidates(args.root)
    pilot = compare(args.root, {CONTROL_SOURCE: paths[CONTROL_SOURCE]}, {CONTROL, FIRST})
    require(
        len(pilot["hits"]) == 1
        and pilot["hits"][0]["source_response_sha256"] == CONTROL_SHA
        and pilot["hits"][0]["doi"] == CONTROL
        and pilot["hits"][0]["type"] == "journal-article",
        "Retained Crossref control differs",
    )
    require(
        any(
            m["doi"] == CONTROL and m["source_response_sha256"] == CONTROL_SHA
            for m in pilot["literal_mentions"]
        ),
        "Missing control in decoded source text",
    )
    pilot.update(candidate_sha256=FULL, target=FIRST, inventory_sha256=args.inventory_sha256)
    if args.phase == "pilot":
        publish(args.out / "pilot.json", encoded(pilot))
        return
    require((args.out / "pilot.json").read_bytes() == encoded(pilot), "Persisted control differs")
    full = compare(args.root, paths, set(candidates) | {CONTROL})
    require(pilot["hits"][0] in full["hits"], "Different control in full search")
    full["hits"] = [h for h in full["hits"] if h["doi"] in candidates]
    full["literal_mentions"] = [m for m in full["literal_mentions"] if m["doi"] in candidates]
    matched = {h["doi"] for h in full["hits"]}
    full.update(
        candidate_sha256=FULL,
        inventory_sha256=args.inventory_sha256,
        source_files=len(paths),
        candidates=len(candidates),
        exact_dois=sorted(matched),
        unmatched_dois=sorted(candidates.keys() - matched),
    )
    publish(args.out / "full.json", encoded(full))


if __name__ == "__main__":
    main()
