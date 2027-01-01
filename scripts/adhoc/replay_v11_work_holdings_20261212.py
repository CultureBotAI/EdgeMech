"""Replay a saved BacDive v11 work and item roster against an offline catalogue, #321.

2026-12-12. Read the frozen input tables, saved reports and local library bytes.
Emit an ordered per-DOI TSV on stdout after verifying the saved measurements.
"""

import argparse
import csv
import gzip
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

CONTROL = "10.1128/msphere.00237-17"
CONTROL_PMID = "28776041"
CONTROL_RECORD = "2edabccfcac07dd0e726822d05ab61bb50963421dd85c0800717620663aa9e3c"
CONTROL_OBJECT = "4c1b88c218fe1ea3853ea9eb66cac2f8593b26fa65c78a649ce0b54112dd1489"
PUBLICATIONS = {"pdf", "fulltext", "abstract", "supplement"}
WORK_PIN = "4def0234055c54ffef795c494872ca7cfe9f5438f2639229e53c88017e745eec"
ITEM_PIN = "c4941aefab293bd38e0d1b89275fa29a4c4b03ea947a4a3fb54f16199797de53"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def table(path, expected):
    with path.open("rb") as compressed:
        require(hashlib.file_digest(compressed, "sha256").hexdigest() == expected, "Wrong v11 input")
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def check_record(library, pin, entry):
    obj = entry["object_sha256"]
    require(all(re.fullmatch(r"[0-9a-f]{64}", x) for x in (obj, pin)), "Invalid library hash")
    canonical = (library / "records" / (pin + ".json")).read_bytes()
    require(hashlib.sha256(canonical).hexdigest() == pin and json.loads(canonical) == entry,
            f"Canonical record mismatch at {pin}")
    path = library / "objects" / "sha256" / obj[:2] / obj
    if not path.exists():
        return False
    with path.open("rb") as f:
        prefix = f.read(1024)
        require(prefix and (entry["kind"] != "pdf" or b"%PDF-" in prefix), f"Invalid payload at {pin}")
        f.seek(0)
        require(hashlib.file_digest(f, "sha256").hexdigest() == obj
                and path.stat().st_size == entry["size_bytes"], f"Payload mismatch at {pin}")
    return True


def check_identifiers(works, items):
    pairs = {(row["doi"], row["v11_external_pmid"]) for row in works if row["v11_external_pmid"]}
    observed = {(row["v11_effective_doi"], row["pmid"]) for row in items if row["v11_effective_doi"]}
    titles = {(r["doi"], r["numbered_title_attributed_pmid"]) for r in works
              if "numbered_title" in r["v11_source_routes"].split("+")}
    require(pairs == observed | titles, "Effective PMID/DOI pairs disagree with source items and titles")
    require(len(works) == len({r["doi"] for r in works}) == 85_134, "Unexpected v11 roster")
    require(len(items) == 1_827 and len(pairs) == len({p for _, p in pairs}) == 469,
            "Unexpected v11 item or PMID coverage")
    return pairs


def reported_records(rows, catalog):
    by_pin = {}
    for row in rows:
        pin = row["record_sha256"]
        require(pin not in by_pin, "Repeated report record")
        entry = catalog[pin]
        require(all(row[field] == entry[field] for field in ("size_bytes", "kind", "object_sha256")),
                f"Reported payload differs from canonical metadata at {pin}")
        by_pin[pin] = row
    return by_pin


def replay(snapshot, workdir, library, only):
    external = snapshot / "external"
    raw = (external / "catalog.json").read_bytes()
    catalog = json.loads(raw)
    external_report = json.loads((external / "full.json").read_bytes())
    require(hashlib.sha256(raw).hexdigest() == external_report["catalog_sha256"],
            "Dated catalogue seal mismatch")
    works = table(workdir / "doi-lookup-v11.tsv.gz", WORK_PIN)
    pairs = check_identifiers(works, table(workdir / "item-attributions-v11.tsv.gz", ITEM_PIN))
    index = defaultdict(set)
    for pin, entry in catalog.items():
        raw_record = json.dumps(entry, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        require(hashlib.sha256(raw_record.encode()).hexdigest() == pin, f"Catalogue key differs at {pin}")
        for identifier in entry["identifiers"]:
            index[identifier.casefold()].add(pin)
    native = json.loads((snapshot / "m1-full.json").read_bytes())
    reported_native = defaultdict(set)
    for item in reported_records(native["objects"], catalog).values():
        require(item["matching_dois"], "Native record has no DOI")
        for doi in item["matching_dois"]:
            reported_native[doi].add((item["record_sha256"], item["state"]))
    literal_keys = {r["doi"] for r in works if r["v11_membership"] in {"both", "literal_only"}}
    require(set(reported_native) <= literal_keys and native["selected_roster_keys"] == len(literal_keys),
            "Native DOI report falls outside frozen roster")
    reported_external = {(r["doi"], r["pmid"]): r for r in external_report["results"]}
    require(len(reported_external) == len(external_report["results"]) and set(reported_external) == pairs,
            "Reported external selectors differ from v11")
    require(index["doi:" + CONTROL] == index["pmid:" + CONTROL_PMID] == {CONTROL_RECORD},
            "Barberán typed-identifier control differs")
    guard = catalog[CONTROL_RECORD]
    require((guard["object_sha256"], guard["size_bytes"], guard["kind"]) ==
            (CONTROL_OBJECT, 141076, "fulltext") and check_record(library, CONTROL_RECORD, guard),
            "Barberán positive-control payload differs")
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(("doi", "membership", "external_pmid", "doi_records", "pmid_records",
                     "held_publications", "body_records", "other_kinds"))
    checked = {}
    for row in works:
        doi, pmid, role = row["doi"], row["v11_external_pmid"], row["v11_membership"]
        if only and doi != only:
            continue
        doi_hits = index["doi:" + doi.casefold()]
        pmid_hits = index["pmid:" + pmid] if pmid else set()
        records = doi_hits | pmid_hits
        for pin in records.difference(checked):
            checked[pin] = check_record(library, pin, catalog[pin])
        pubs = {pin for pin in records if catalog[pin]["kind"] in PUBLICATIONS}
        held = {pin for pin in pubs if checked[pin]}
        bodies = {pin for pin in held if catalog[pin]["kind"] in {"pdf", "fulltext"}}
        if role in {"literal_only", "both"}:
            expected = {(p, "verified_local_bytes" if checked[p] else "catalog_only")
                        for p in pubs & doi_hits}
            require(reported_native.get(doi, set()) == expected, f"Native report differs for {doi}")
        if pmid:
            seen = reported_external[doi, pmid]
            saved_records = reported_records(seen["records"], catalog)
            flags = [bool(doi_hits), bool(pmid_hits), bool(doi_hits & pmid_hits), bool(held), bool(bodies)]
            require(flags == [seen[k] for k in ("doi_match", "pmid_match", "same_record_both",
                                                "verified_publication", "verified_body")]
                    and records == saved_records.keys(),
                    f"External report differs for {doi}")
            for pin, saved in saved_records.items():
                matched = sorted(k for k in ("doi:" + doi, "pmid:" + pmid) if pin in index[k])
                state = "verified_local_bytes" if checked[pin] else "catalog_only"
                require(saved["matched"] == matched and saved["state"] == state
                        and saved["publication_kind"] == (pin in pubs), f"Wrong selector match at {pin}")
        writer.writerow([doi, role, pmid, *["|".join(sorted(x)) for x in
                          (doi_hits, pmid_hits, held, bodies, records - pubs)]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("workdir", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("--control-only", action="store_true")
    args = parser.parse_args()
    replay(args.snapshot, args.workdir, args.library, CONTROL if args.control_only else None)
