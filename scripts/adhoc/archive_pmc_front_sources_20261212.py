"""Archive verified PMC GetRecord front matter and its direct article identifiers (#321).

Inputs are the pinned pilot/full reports, their local responses and the retained
control's XML, projection and provenance. Output is a reproducible ZIP plus
an operator receipt. This offline packaging step does not contact PMC. 2026-12-12.
"""

import argparse
import io
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from xml.etree import ElementTree
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from compare_pmc_front_identifiers_20261212 import (
    deposit,
    digest,
    json_bytes,
    pinned_json,
    row,
    source,
)
from read_pmc_bibliographic_front_matter_20261211 import ENDPOINT, extract


def checked(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def member(args, entry, prior_sha):
    pmid, pmcid = entry["pmid"], entry["pmcid"]
    checked(re.fullmatch(r"[1-9][0-9]*", pmid) and re.fullmatch(r"PMC[1-9][0-9]*", pmcid),
            "Malformed source identifier")
    origin = entry["origin"]
    if origin == "PMC front matter":
        projection = source(args.series, pmid, pmcid, offline=True)
        raw = (args.series / pmid / "front.xml").read_bytes()
        observed = projection["observed_utc"]
    elif origin == "prior source receipt":
        raw = args.retained_xml.read_bytes()
        projection = extract(raw, entry["xml_sha256"], pmid, pmcid)
        archived = pinned_json(args.retained_projection, prior_sha)
        checked(json_bytes(archived) == json_bytes(projection), "Retained projection differs from XML")
        provenance = pinned_json(args.retained_provenance, args.retained_provenance_sha256)
        request = provenance["request"]
        checked(provenance["provider"] == "NCBI PubMed Central" and request["method"] == "GET"
                and request["parameters"] == {"id": pmcid, "format": "pmc_fm"},
                "Retained observation is for a different request")
        observed = provenance["retrieved_at"]
    else:
        raise ValueError("Unrecognized source origin")
    checked(digest(raw) == projection["response_sha256"], "Archived bytes differ from checked XML")
    checked(datetime.fromisoformat(observed.replace("Z", "+00:00")).utcoffset() == timedelta(0),
            "Observation requires UTC")
    # The deposited XML itself is selected. Exclude embedded bodies as well as the main body.
    checked(not any(node.tag.rsplit("}", 1)[-1] == "body" for node in ElementTree.fromstring(raw).iter()),
            "XML contains an article body")
    checked(json_bytes(row(pmid, entry, projection, origin)) == json_bytes(entry),
            "Report row differs from the direct source")
    params = {"verb": "GetRecord", "identifier": projection["oai_identifier"], "metadataPrefix": "pmc_fm"}
    return raw, {"member": f"responses/{pmid}.xml", "bytes": len(raw), "sha256": digest(raw),
                 "request_url": ENDPOINT + "?" + urlencode(params), "observed_utc": observed,
                 "observation": origin, "pmid": pmid, "pmcid": pmcid,
                 "direct_article_doi_literals": projection["article_ids"].get("doi", []),
                 "doi_status": entry["doi_status"]}


def archive(observations):
    records = []
    members = {}
    pmcids = set()
    for raw, record in observations:
        name = record["member"]
        checked(name not in members and record["pmcid"] not in pmcids, "Repeated source identity")
        members[name] = raw
        pmcids.add(record["pmcid"])
        records.append(record)
    members["manifest.json"] = json_bytes({"provider": "NCBI PubMed Central",
        "representation": "OAI-PMH GetRecord pmc_fm", "records": sorted(records, key=lambda r: int(r["pmid"]))})
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_STORED) as bundle:
        for name in sorted(members):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, members[name])
    return buffer.getvalue(), members


def check_saved(path, payload, members):
    saved = path.read_bytes()
    checked(saved == payload, "Saved archive differs from replay")
    with ZipFile(io.BytesIO(saved)) as bundle:
        checked(bundle.namelist() == sorted(members), "Archive member list differs")
        for name, expected in members.items():
            checked(bundle.read(name) == expected, "Archive member bytes differ")


def publish(path, payload, members):
    if not path.exists():
        with TemporaryDirectory(dir=path.parent) as temp:
            staged = Path(temp) / "archive"
            staged.write_bytes(payload)
            staged.chmod(0o600)
            os.link(staged, path)
    check_saved(path, payload, members)


def run(args):
    pilot = pinned_json(args.series / "pilot.json", args.pilot_sha256)
    control = member(args, pilot["pilot"], pilot["previous_projection_sha256"])
    checked(pilot["pilot"]["origin"] == "PMC front matter", "Expected fresh source control")
    pilot_bytes, pilot_members = archive([control])
    pilot_path = args.out / "pilot.zip"
    if args.phase == "pilot":
        publish(pilot_path, pilot_bytes, pilot_members)
        return
    check_saved(pilot_path, pilot_bytes, pilot_members)
    full = pinned_json(args.series / "full.json", args.full_sha256)
    results = full["results"]
    checked(full["pilot_sha256"] == args.pilot_sha256 and full["plan_sha256"] == pilot["plan_sha256"]
            and type(full["works"]) is int and full["works"] == len(results), "Full report scope differs")
    for kind in ("pilot", "retained"):
        target = pilot[kind]
        checked(json_bytes(target) == json_bytes(results[target["pmid"]]), "Control row changed")
    checked(pilot["retained"]["origin"] == "prior source receipt"
            and sum(entry["origin"] == "prior source receipt" for entry in results.values()) == 1,
            "Expected one retained source")
    observations = []
    for pmid, entry in results.items():
        checked(pmid == entry["pmid"], "Mismatched result key")
        observations.append(control if pmid == pilot["pilot"]["pmid"] else
                            member(args, entry, pilot["previous_projection_sha256"]))
    payload, members = archive(observations)
    name = "pmc-front-matter-records.zip"
    publish(args.out / name, payload, members)
    deposit(args.out / "archive-receipt.json", {"archive": name, "sha256": digest(payload),
            "bytes": len(payload), "records": len(results), "raw_xml_bytes": sum(len(raw) for raw, _ in observations),
            "fresh_records": len(results) - 1, "retained_records": 1, "manifest_sha256": digest(members["manifest.json"]),
            "pilot_archive_sha256": digest(pilot_bytes), "series_pilot_sha256": args.pilot_sha256,
            "series_full_sha256": args.full_sha256, "retained_projection_sha256": pilot["previous_projection_sha256"],
            "retained_provenance_sha256": args.retained_provenance_sha256})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("series", "retained-xml", "retained-projection", "retained-provenance", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("pilot", "full", "retained-provenance"):
        parser.add_argument(f"--{name}-sha256", required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    run(args)
