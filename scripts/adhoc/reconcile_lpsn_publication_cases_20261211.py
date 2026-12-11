"""Match 18 saved LPSN publication endpoints to the dated 754-case census for #224, 2026-12-11.

Inputs are sealed release identities, physical rows and an existing census. Outputs
are private locator-request metadata. An absent identity has unknown review status.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SOURCE = "wei-gu-publication-endpoints-20261210/"
INPUTS = {
    SOURCE + "endpoint-original-identities.json": "4f647ab1fac288072cfef41a1f3d79bc71dfda8a4bb8b2fda19e4dd28948d345",
    SOURCE + "endpoint-physical-lines.tsv": "09f5a053090a7ebf878304c3d4da525c7f18bd64130a591b039b6f490c80d825",
    "task136-census-263-20261211/handoff/exact-754.tsv": "519a49f4ae7c3ff2af8076e0d2243fbddf5680ac46abe48bb125dfd9d8f25585",
}
ENDPOINTS = {"doi:10.1099/ijsem.0.003609", "PMID:31339481"}
CONTROL = 16836062


def reconcile(identity, row, census):
    ordinal = identity["ordinal"]
    require(type(ordinal) is int and identity["scope_disposition"] == "eligible", "Unexpected release identity")
    require(digest(row) == identity["row_sha256"], "Physical source row digest differs")
    subject, predicate, target, relation, source, *_ = row.decode().rstrip("\n").split("\t")
    require(subject.startswith("lpsn:") and target in ENDPOINTS and source == "infores:lpsn"
            and (predicate, relation) == ("biolink:close_match", "skos:closeMatch"), "Unexpected release tuple")
    role = None
    if ordinal in census:
        urn, sha, role = census[ordinal]
        require((urn, sha) == (identity["occurrence_id"], identity["row_sha256"]), "Census identity conflict")
    return {**identity, "physical_line": ordinal + 1, "subject": subject, "object": target, "census_role": role}


def run(root, out, phase):
    identities_raw, physical_raw, census_raw = [checked_file(root / name, pin) for name, pin in INPUTS.items()]
    identities = json.loads(identities_raw)
    physical = {}
    for line in physical_raw.splitlines(keepends=True):
        number, row = line.split(b":", 1)
        ordinal = int(number) - 1
        require(ordinal not in physical, "Duplicate physical line")
        physical[ordinal] = row
    census = {}
    for line in census_raw.decode().splitlines():
        n, urn, sha, role = line.split("\t")
        require(int(n) not in census, "Duplicate census ordinal")
        census[int(n)] = (urn, sha, role)
    require(len(census) == 754 and len(identities) == len(physical) == 18
            and set(physical) == {r["ordinal"] for r in identities}, "Frozen populations differ")
    control, = (r for r in identities if r["ordinal"] == CONTROL)
    pilot = reconcile(control, physical[CONTROL], census)
    require(pilot["census_role"] == "authored", "Expected authored control")
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = out / "pilot.json"
    if phase == "pilot":
        publish(path, encoded(pilot), allow_identical=True)
        return
    checked_file(path, digest(encoded(pilot)))
    rows = [reconcile(r, physical[r["ordinal"]], census) for r in identities]
    by_subject = defaultdict(list)
    for row in rows:
        by_subject[row["subject"]].append(row["object"])
    require(len(by_subject) == 9 and all(len(v) == 2 and set(v) == ENDPOINTS for v in by_subject.values()),
            "Expected separate DOI and PMID originals for nine subjects")
    require(pilot in rows, "Control changed in full comparison")
    counts = Counter(r["census_role"] or "absent_from_dated_census" for r in rows)
    publish(out / "full.json", encoded({"source_sha256": INPUTS, "pilot_sha256": digest(encoded(pilot)),
            "documented_population": len(census), "cohort_counts": dict(counts), "originals": rows,
            "additional_reviews_or_credit": 0}), allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("root", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    run(args.root, args.out, args.phase)
