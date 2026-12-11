"""Audit retained OpenAlex identifiers and the local stock catalog for #321 (2026-12-11).

Inputs are the dated 1,083-PMID plan and local retained files. Output contains identifiers,
file digests and search boundaries. The only library operation is a local catalog list.
"""

import argparse
import io
import json
import re
import subprocess
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PLAN = "27f777313b82f47480b569734729bfb40bb2e924fdacae43897b6b68f0ab4c0e"
PREVIOUS = "0588096f066f658e2a9c365bb2492b38e6b8c75179bc2c473262106adc2e1ed3"
CONTROL = "wsm2073-shape-field-paper-20261209/primary-openalex.json"
CONTROL_SHA = "0580b32250037afa7a3ca96abe8fd2fb3a1ab33f88399c5b82089a5d3a816a68"
PREDECLARED = "bacdive-openalex-residual-37-20261211/retained-files.txt"
PREDECLARED_SHA = "82fd1c20670e16a14247f97cdb9085997a677dbb47cb322b256c335d2a68b8a7"
EXCLUDED = {"unresolved-1083-openalex-identity-20261211", "retained-openalex-1083-offline-20261211"}
ARCHIVES = (
    "bacdive-openalex-residual-37-20261211/openalex-residual-37-source-receipts.zip",
    "bacdive-publisher-abstract-46-20261210/publisher-abstract-availability-46.zip",
    "bacdive-residual-med-abstracts-20261210/pilot-provider-pages.zip",
)
WORK = re.compile(r"https://openalex\.org/(W[1-9][0-9]*)")
PMID = re.compile(r"https?://pubmed\.ncbi\.nlm\.nih\.gov/([1-9][0-9]*)/?")
DOI = re.compile(r"https?://doi\.org/(10\.[0-9]{4,9}/\S+)", re.I | re.ASCII)


def identity_rows(raw):
    """Read direct work objects or OpenAlex search results, excluding nested works."""
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeError):
        return []
    if not isinstance(obj, dict):
        return []
    if str(obj.get("request", "")).startswith("https://api.openalex.org/works") and obj.get("status") == 200:
        body = obj["body_utf8"].encode()
        require(digest(body) == obj["body_sha256"], "Retained response body digest differs")
        obj = json.loads(body)
    works = obj.get("results", [obj])
    if not isinstance(works, list):
        return []
    rows = []
    for item in works:
        if not isinstance(item, dict) or not (work := WORK.fullmatch(str(item.get("id")))):
            continue
        ids = item.get("ids") or {}
        require(isinstance(ids, dict), "Invalid OpenAlex ids")
        if ids.get("openalex"):
            require(ids["openalex"] == item["id"], "Conflicting OpenAlex work identity")
        pmid = PMID.fullmatch(str(ids.get("pmid")))
        dois = set()
        for token in [ids.get("doi"), item.get("doi")]:
            if token and (hit := DOI.fullmatch(str(token))):
                dois.add(hit[1].lower())
        rows.append((work[1], pmid[1] if pmid else "", tuple(sorted(dois))))
    return rows


def eligible_path(base, path):
    relative = path.resolve(strict=True).relative_to(base)
    require(".." not in path.parts and relative.parts[0] not in EXCLUDED, "Excluded source path")
    return base / relative


def local_paths(base):
    """Search hidden and ignored files, plus the deep previously named locators."""
    roster = checked_file(base / PREDECLARED, PREDECLARED_SHA).decode().splitlines()
    paths = {eligible_path(base, base / name) for name in roster}
    patterns = ["*.json", "*.body"]
    args = ["rg", "-l", "-0", "--hidden", "--no-ignore", "--max-depth", "5", "--max-filesize", "2M",
            "-g", "!**/unresolved-1083-openalex-identity-20261211/**",
            "-g", "!**/retained-openalex-1083-offline-20261211/**"]
    for pattern in patterns:
        args.extend(["-g", pattern])
    found = subprocess.run([*args, "openalex[.]org/(W[0-9]+|works)", str(base)], check=True,
                           stdout=subprocess.PIPE).stdout
    for entry in found.split(b"\0"):
        if entry:
            path = Path(entry.decode())
            if path.relative_to(base).parts[0] not in EXCLUDED:
                paths.add(path)
    paths.update(base / name for name in ARCHIVES)
    return sorted({eligible_path(base, path) for path in paths})


def read_container(name, blob, seen, counts, hits, wanted):
    """Record a container once, retaining paths for every explicit target/control match."""
    members = [(name, blob)]
    if blob.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            members = [(name + "!" + m.filename, archive.read(m)) for m in archive.infolist()
                       if m.filename.endswith((".json", ".body")) and m.file_size <= 2 * 1024**2]
    for locator, data in members:
        if b"openalex.org" not in data:
            continue
        pin = digest(data)
        for work, pmid, dois in identity_rows(data):
            seen.add((work, pmid, dois))
            if pmid in wanted:
                hits.append({"work": work, "pmid": pmid, "dois": dois, "locator": locator, "sha256": pin})
        counts["candidate_members"] += 1


def audit(args):
    base = args.base.resolve()
    plan_bytes = checked_file(base / "unresolved-1083-openalex-identity-20261211/plan.json", PLAN)
    plan = json.loads(plan_bytes)
    esummary = json.loads(checked_file(base / "bacdive-med-1085-pubmed-esummary-20261211/full.json", PREVIOUS))
    wanted = {pmid for pmid, item in esummary["by_pmid"].items() if item["status"] == "no_typed_doi"}
    named = {v for group in plan["requested"] for v in group}
    require(len(wanted) == 1083 and named - {plan["positive_control"]} == wanted
            and plan["positive_control"] not in wanted, "Unexpected PMID cohort")
    control = identity_rows(checked_file(base / CONTROL, CONTROL_SHA))
    require(control == [("W2095910697", "19605705", ("10.1099/ijs.0.005728-0",))], "Source control failed")
    pilot = encoded({"source": CONTROL, "sha256": CONTROL_SHA, "parsed": control, "plan": PLAN})
    if args.phase == "pilot":
        publish(args.out / "pilot.json", pilot, allow_identical=True)
        return
    require((args.out / "pilot.json").read_bytes() == pilot, "Saved source pilot changed")
    seen, hits, counts, sources = set(), [], Counter(), {}
    for path in local_paths(base):
        name = str(path.relative_to(base))
        blob = path.read_bytes()
        sources[name] = digest(blob)
        read_container(name, blob, seen, counts, hits, named)
    sampled = datetime.now(timezone.utc).isoformat()
    catalog_bytes = subprocess.run([args.literature, "list"], check=True, stdout=subprocess.PIPE).stdout
    catalog = json.loads(catalog_bytes)
    direct, artifacts = [], {}
    for key, record in catalog.items():
        identifiers = record["identifiers"]
        for token in identifiers:
            if token.startswith("pmid:") and token[5:] in named:
                direct.append({"pmid": token[5:], "record": key, "kind": record["kind"]})
        if "openalex" not in json.dumps([record.get("source_url"), identifiers]).lower():
            continue
        if record["media_type"] not in {"application/json", "application/zip"}:
            continue
        pin = record["object_sha256"]
        path = args.library / "objects/sha256" / pin[:2] / pin
        if not path.is_file():
            artifacts[key] = {"status": "catalog_only", "object": pin}
            continue
        blob = checked_file(path, pin)
        require(len(blob) == record["size_bytes"], "Size differs")
        artifacts[key] = {"status": "bytes_verified", "object": pin}
        read_container("stock:" + key, blob, seen, counts, hits, named)
    require(tuple(control[0]) in seen, "Full search omitted the saved control")
    report = {"scope": "Existing direct OpenAlex works, own ids.pmid and local catalog pmid identifiers",
              "plan": PLAN, "source_control": CONTROL_SHA, "target_count": len(wanted),
              "distinct_work_ids": len({row[0] for row in seen}),
              "distinct_own_pmids": len({row[1] for row in seen if row[1]}),
              "target_hits": [hit for hit in hits if hit["pmid"] in wanted],
              "off_cohort_control_hits": [hit for hit in hits if hit["pmid"] not in wanted],
              "catalog_sample_utc": sampled, "catalog_sha256": digest(catalog_bytes),
              "catalog_records": len(catalog), "catalog_identifier_hits": direct,
              "catalog_openalex_json_zip": artifacts, "files": sources, **counts}
    publish(args.out / "full.json", encoded(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    for arg in ("base", "out", "literature", "library"):
        parser.add_argument("--" + arg, type=Path, required=True)
    audit(parser.parse_args())
