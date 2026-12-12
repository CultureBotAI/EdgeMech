"""Replay a pinned PMC bibliography plan against deposited article identifiers.

Inputs are a PMID/PMCID plan and one previously verified projection. Preserve
individual PMC front-matter responses on disk and write item-level DOI results
for the private BacDive citation inventory, issue #321, 2026-12-12.
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from read_pmc_bibliographic_front_matter_20261211 import ENDPOINT, extract


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pinned_json(path, expected):
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"Digest differs for {path.name}")
    return json.loads(raw)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def deposit(path, value):
    data = json_bytes(value)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing {path.name} differs")
        return
    with TemporaryDirectory(dir=path.parent) as temporary:
        staged = Path(temporary) / "output"
        staged.write_bytes(data)
        os.link(staged, path)


def source(out, pmid, pmcid, *, offline):
    query = urlencode({"verb": "GetRecord", "identifier": "oai:pubmedcentral.nih.gov:" + pmcid[3:],
                       "metadataPrefix": "pmc_fm"})
    url = ENDPOINT + "?" + query
    directory = out / pmid
    if not directory.exists():
        if offline:
            raise ValueError(f"Missing offline PMC source for {pmid}")
        with TemporaryDirectory(dir=out) as temporary:
            stage = Path(temporary) / "source"
            stage.mkdir()
            body = stage / "front.xml"
            subprocess.run(["curl", "--disable", "--silent", "--show-error", "--fail", "--compressed",
                            "--connect-timeout", "15", "--max-time", "60", "--output", str(body), url],
                           check=True)
            raw = body.read_bytes()
            # Verify the returned record and representation before caching it.
            extract(raw, digest(raw), pmid, pmcid)
            receipt = {"url": url, "bytes": len(raw), "sha256": digest(raw),
                       "observed_utc": datetime.now(timezone.utc).isoformat()}
            (stage / "receipt.json").write_bytes(json_bytes(receipt))
            stage.rename(directory)
        time.sleep(0.4)
    receipt_bytes = (directory / "receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    raw = (directory / "front.xml").read_bytes()
    observed = datetime.fromisoformat(receipt["observed_utc"])
    if observed.utcoffset() != timedelta(0):
        raise ValueError("PMC observation requires a UTC clock")
    if (receipt["url"] != url or type(receipt["bytes"]) is not int
            or receipt["bytes"] != len(raw)):
        raise ValueError(f"Source identity or size differs for {pmid}")
    result = extract(raw, receipt["sha256"], pmid, pmcid)
    result.update(receipt_sha256=digest(receipt_bytes), observed_utc=receipt["observed_utc"])
    return result


def row(pmid, target, projection, origin):
    ids = projection["article_ids"]
    if ids.get("pmid") != [pmid] or ids.get("pmcid") != [target["pmcid"]]:
        raise ValueError("Projection identifiers differ from the native plan")
    literals = ids.get("doi", [])
    keys = sorted({value.lower() for value in literals if re.fullmatch(r"10\.[0-9]{4,9}/\S+", value)})
    malformed = any(not re.fullmatch(r"10\.[0-9]{4,9}/\S+", value) for value in literals)
    if malformed:
        status = "malformed literal present"
    elif len(keys) > 1:
        status = "conflicting distinct identifiers"
    elif keys:
        status = "unique deposited identifier"
    else:
        status = "no deposited DOI"
    result = {"pmid": pmid, "pmcid": target["pmcid"], "native_items": target["native_items"],
              "origin": origin, "article_id_dois": literals, "well_formed_keys": keys,
              "doi_status": status, "unique_deposited_doi": keys[0] if status == "unique deposited identifier" else None,
              "xml_sha256": projection["response_sha256"]}
    if origin == "PMC front matter":
        result.update(receipt_sha256=projection["receipt_sha256"], observed_utc=projection["observed_utc"])
    return result


def run(args):
    plan = pinned_json(args.plan, args.plan_sha256)
    previous = pinned_json(args.previous, args.previous_sha256)
    previous_id, = previous["article_ids"]["pmid"]
    targets = {k: v for k, v in plan["by_pmid"].items() if v["needs_front_matter"] is True}
    for pmid, target in targets.items():
        if not re.fullmatch(r"[1-9]\d*", pmid) or not re.fullmatch(r"PMC[1-9]\d*", target["pmcid"]):
            raise ValueError("Malformed plan identifier")
        if target["existing_attributed_doi"] is not None or not target["native_items"]:
            raise ValueError("Expected a residual work with at least one native item")
    items = [item for target in targets.values() for item in target["native_items"]]
    if (len(targets) != plan["unresolved_pmids"] or len(set(items)) != len(items)
            or len(items) != plan["unresolved_native_items"]):
        raise ValueError("Work or native-item counts differ")
    previous_row = row(previous_id, targets[previous_id], previous, "prior source receipt")
    fresh = sorted(targets.keys() - {previous_id}, key=int)
    if not fresh:
        raise ValueError("Plan has no additional source records")
    pilot = fresh[0]
    pilot_file = args.out / "pilot.json"
    offline = args.offline or (args.out / "full.json").exists()
    if args.phase == "full" and not pilot_file.is_file():
        raise ValueError("The saved real pilot is required")
    if args.phase == "full" and not (args.out / pilot / "receipt.json").is_file():
        raise ValueError("The previously retrieved pilot source is required")
    control = row(pilot, targets[pilot], source(args.out, pilot, targets[pilot]["pmcid"], offline=offline), "PMC front matter")
    basis = {"plan_sha256": args.plan_sha256, "previous_projection_sha256": args.previous_sha256,
             "retained": previous_row, "pilot": control}
    if args.phase == "pilot":
        deposit(pilot_file, basis)
        return
    pilot_bytes = pilot_file.read_bytes()
    if pilot_bytes != json_bytes(basis):
        raise ValueError("Saved pilot differs from the complete source replay")
    results = {previous_id: previous_row, pilot: control}
    for pmid in fresh[1:]:
        target = targets[pmid]
        results[pmid] = row(pmid, target, source(args.out, pmid, target["pmcid"], offline=offline), "PMC front matter")
    positive = [r for r in results.values() if r["unique_deposited_doi"] is not None]
    deposit(args.out / "full.json", {"plan_sha256": args.plan_sha256, "pilot_sha256": digest(pilot_bytes),
            "works": len(results), "native_items": len(items),
            "works_with_any_doi_literal": sum(bool(r["article_id_dois"]) for r in results.values()),
            "works_with_unique_deposited_doi": len(positive),
            "native_items_with_unique_deposited_doi": sum(len(r["native_items"]) for r in positive), "results": results})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("plan", type=Path)
    cli.add_argument("plan_sha256")
    cli.add_argument("previous", type=Path)
    cli.add_argument("previous_sha256")
    cli.add_argument("out", type=Path)
    cli.add_argument("--offline", action="store_true", help="Check saved responses without network requests")
    args = cli.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (args.out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run(args)
