"""Measure local M1 stock catalogue holdings for external PMID/DOI works, #321, 2026-12-11.

A plan joins the pinned MED and supplementary identifiers and selects a genuine
one-work control. The pilot and full phases share the catalogue and byte verifier.
"""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from find_cached_bacdive_publications_20261209 import PUBLICATION_KINDS, SHA256, object_state
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

MED = "d1eadec68862f861bb81acd46227a420d3e84f06e4ebad094f47f07af3a4f8b2"
PRIOR = "1ae7b69465c191bb9dffff6b5897349ebc796f114c9873a3ae7a2d40fae4ae41"
PUBLISHER = "230b179c86449ed3f14f74493b55b0b06087e141a2ce849be1f47bf76b7699d7"


def check(test, message):
    if not test:
        raise ValueError(message)


def read(path, sha):
    data = path.read_bytes()
    check(digest(data) == sha, f"Input hash differs for {path.name}")
    return data


def roster(args):
    by_pmid = json.loads(read(args.med, MED))["by_pmid"]
    pairs = {}
    for pmid, source in by_pmid.items():
        if source["status"] == "one_reported_doi":
            (doi,) = source["normalized_reported_dois"]
            pairs[pmid] = (doi, ["MED"])
    extra = [
        (r["source_pmid"], r["attributed_doi"].lower(), "earlier_external")
        for r in json.loads(read(args.prior, PRIOR))["malformed_doi_fields"]
    ]
    note = read(args.publisher, PUBLISHER).decode()
    (pmid,) = re.findall(r"^# Publisher identifier for PMID (\d+)$", note, re.M)
    (doi,) = re.findall(r"complete DOI \*\*(10\.[^*\s]+)\*\*", note)
    extra.append((pmid, doi.lower(), "journal_header"))
    for pmid, doi, role in extra:
        check(pmid in by_pmid, "Supplementary PMID absent")
        stored_doi, roles = pairs.setdefault(pmid, (doi, []))
        check(stored_doi == doi, "Competing DOI identity")
        roles.append(role)
    check(len(pairs) == len({d for d, _ in pairs.values()}) == 393, "Unexpected unique pair count")
    return dict(sorted(pairs.items(), key=lambda entry: int(entry[0])))


def catalog_routes(record, pmid, doi):
    identifiers = {value.lower() for value in record["identifiers"]}
    routes = []
    if "doi:" + doi in identifiers:
        routes.append("doi")
    if "pmid:" + pmid in identifiers:
        routes.append("pmid")
    return routes


def work_measurement(pmid, doi, catalog, root):
    matches = []
    for sha, record in catalog.items():
        routes = catalog_routes(record, pmid, doi)
        if not routes:
            continue
        check(bool(SHA256.fullmatch(sha)), "Invalid record pin")
        saved = json.loads(read(root / "records" / (sha + ".json"), sha))
        check(encoded(saved) == encoded(record), "Saved record differs from catalogue")
        state = object_state(root, record)
        matches.append(
            {
                "record_sha256": sha,
                "object_sha256": record["object_sha256"],
                "size_bytes": record["size_bytes"],
                "kind": record["kind"],
                "publication_kind": record["kind"] in PUBLICATION_KINDS,
                "state": state,
                "matching_routes": routes,
            }
        )
    return {"pmid": pmid, "doi": doi, "matches": matches}


def measure_full(pairs, control, catalog, root, plan_sha, pilot_path, started):
    pilot = json.loads(pilot_path.read_bytes())
    check(
        set(pilot) == {"scope", "plan", "works", "started", "finished"}
        and pilot["scope"] == "pilot"
        and pilot["plan"] == plan_sha,
        "Wrong saved control or plan",
    )
    start, finish = (datetime.fromisoformat(pilot[k]) for k in ("started", "finished"))
    check(
        start.utcoffset() == finish.utcoffset() == timezone.utc.utcoffset(None)
        and start <= finish <= datetime.fromisoformat(started),
        "Invalid pilot interval",
    )
    measured = work_measurement(control, pairs[control][0], catalog, root)
    check(encoded(pilot["works"]) == encoded([measured]), "Control differs before batch")
    rows = [
        measured if p == control else work_measurement(p, d, catalog, root)
        for p, (d, _) in pairs.items()
    ]
    check(
        encoded(pilot["works"]) == encoded([r for r in rows if r["pmid"] == control]),
        "Control differs in full output",
    )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("med", "prior", "publisher", "catalog", "status", "out"):
        parser.add_argument("--" + field, required=True, type=Path)
    for field in ("catalog", "status"):
        parser.add_argument("--" + field + "-sha256", required=True)
    parser.add_argument("--phase", choices=["plan", "pilot", "full"], required=True)
    args = parser.parse_args()
    started = datetime.now(timezone.utc).isoformat()
    pairs = roster(args)
    pairs_bytes = (
        "pmid\tdoi\tattribution\n"
        + "".join(f"{p}\t{d}\t{','.join(a)}\n" for p, (d, a) in pairs.items())
    ).encode()
    catalog = json.loads(read(args.catalog, args.catalog_sha256))
    status = json.loads(read(args.status, args.status_sha256))
    check(
        status["node"] == "m1"
        and status["status"] == "ok"
        and status["network_used"] is False
        and type(status["catalog_records"]) is int
        and status["catalog_records"] == len(catalog),
        "Wrong catalogue or host",
    )
    pins = {
        "med": MED,
        "prior": PRIOR,
        "publisher": PUBLISHER,
        "pairs": digest(pairs_bytes),
        "catalog": args.catalog_sha256,
        "status": args.status_sha256,
    }
    positive = next(
        (
            p
            for p, (d, _) in pairs.items()
            if any(catalog_routes(r, p, d) for r in catalog.values())
        ),
        None,
    )
    control = positive or next(iter(pairs))
    plan = {
        "pins": pins,
        "control": control,
        "positive_control": positive is not None,
        "works": len(pairs),
        "catalog_records": len(catalog),
    }
    if args.phase == "plan":
        save_once(args.out / "pairs.tsv", pairs_bytes)
        save_once(args.out / "plan.json", encoded(plan))
        return
    check(
        (args.out / "plan.json").read_bytes() == encoded(plan)
        and (args.out / "pairs.tsv").read_bytes() == pairs_bytes,
        "Saved plan differs",
    )
    root = Path(status["root"])
    plan_sha = digest(encoded(plan))
    if args.phase == "pilot":
        rows = [work_measurement(control, pairs[control][0], catalog, root)]
    else:
        rows = measure_full(
            pairs, control, catalog, root, plan_sha, args.out / "pilot.json", started
        )
    result = {
        "scope": args.phase,
        "plan": plan_sha,
        "works": rows,
        "started": started,
        "finished": datetime.now(timezone.utc).isoformat(),
    }
    save_once(args.out / (args.phase + ".json"), encoded(result))


if __name__ == "__main__":
    main()
