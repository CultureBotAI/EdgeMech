"""Attach eight completed originals to the frozen 221 citation index, 2026-12-11.

Use private source packets, authenticated ordinary lookups and the public owner return.
Write only citation roles, record-local occurrences, source extents and physical identities.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import stat
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish

RETURN = "d406370d7c2a4dc7ffd81dc535b51a42c8c220d5fad3c657702cde16429844a8"
PILOT = "52eb7d2ff3442002020e36bdd755609c0eed0a97c2447047daa432797513c22f"
FULL = "611522c96f4656f2fd42700f19702bbb547e5704b3c65f6263bde4b66a6e3b4b"
LPSN = "a32b2e0ab572b674af189888240f1a1d74b7ba84409aa7cc14e3e7cd1738042b"
LITERATURE = "7f9673390fcfca6961d56ddeed5b6db4330a9a34ebcfd2ba30022427a89488ae"
PRIOR = "98120d3dd620b563d7fb23c3af80f981459dffcebf41690f323e41af6b1cb33e"
COUNTS = "6e96cf30a4c4d25ce6fef6acff973973a1a921294b30f8b52fff482d81b0aa09"
LOOKUPS = "00a1bf9616a78a4bc6a99eabb9baf84ace0948f32f079939dde8bf63d3e68894"
LOOKUP_PILOT = "e478279a11128c1873dcfaeef4c2e7f672b2e21e6766258f83a731db416a5c8a"
SAVED_PILOT = "e6ac3edddf4d746192abd6e5b9e5eed49afc334118a715c67988c364da3e4770"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, pin):
    data = path.read_bytes()
    require(sha(data) == pin, "Input digest differs: " + path.name)
    return data


def manifest(blob):
    return dict(line.split("  ", 1)[::-1] for line in blob.decode().splitlines())


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def private_pilot(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        fd = os.fstat(stream.fileno())
        require(stat.S_ISREG(fd.st_mode) and stat.S_IMODE(fd.st_mode) == 0o600 and fd.st_uid == os.getuid(),
                "Expected an owned private pilot")
        data = stream.read()
        end = path.lstat()
        require(os.path.samestat(fd, end) and (fd.st_mode, fd.st_uid) == (end.st_mode, end.st_uid)
                and sha(data) == SAVED_PILOT, "Saved pilot integrity differs")
        return data


def triple(row):
    return int(row["ordinal"] if "ordinal" in row else row["original"]), row["occurrence_id"], row["row_sha256"]


def release_publication(headers, raw, lineage, saved):
    released = dict(zip(headers.decode().rstrip("\n").split("\t"),
                        raw.decode().rstrip("\n").split("\t"), strict=True))
    work, = lineage["article_identifiers"]
    require(lineage["route"] == "literal" and released["publications"] == "doi:" + work
            and saved["paper_keys_by_role"]["literal"] == [work], "Released and native citations differ")
    return work


def literature_case(packet, outer, case):
    number = case["original"]
    names = manifest(checked(packet / f"CASE-{number}.sha256", outer[f"CASE-{number}.sha256"]))

    def source(name):
        key = f"neutral-{number}/{name}"
        return checked(packet / key, names[key])

    lineage = json.loads(source("SOURCE-LINEAGE.json"))
    saved = json.loads(source("BACDIVE-CITATION-ROLES.json"))
    raw = source("RELEASE-ROW.tsv")
    require(triple(lineage) == triple(saved["row"]) == triple(case) and sha(raw) == case["row_sha256"],
            "Literature physical identity differs")
    work = release_publication(source("RELEASE-HEADER.tsv"), raw, lineage, saved["row"])
    pmid, = re.findall(r"\bPMID\s+(\d+)\b", source("SOURCE-LOCATORS.md").decode())
    strain, record = saved["native_strain_record"], saved["bacdive_record"]
    require(strain["owner_bacdive_id"] == record["bacdive_id"] and strain["owner_raw_index"] == record["raw_index"]
            and not saved["row"]["paper_doi_on_strain_record"]
            and work not in {item["normalized_doi"] for item in record["doi_occurrences"]}, "Strain-record role differs")
    return dict(primary_doi=work, primary_pmid=pmid, pmid_source="verified_source_locator",
                released_role="publications", native_role="literal_literature_field",
                native_citation_sha256=lineage["native_citation_sha256"], native_record=lineage["native_record"],
                producer_rows=lineage["producer_rows"], native_strain_owner=strain["owner_disposition"],
                related_bacdive_record=record, source_packet_members=names)


def lpsn_case(packet, pins, case):
    def source(key):
        return checked(packet / key, pins[key])

    def json_rows(key):
        return [json.loads(line) for line in source(key).splitlines()]

    originals = json.loads(source("operator/EXISTING-NATIVE-COMPARISON.json"))
    selected, = [r for r in originals if triple(r) == triple(case)]
    numbered = source("operator/NUMBERED-PUBLICATION-EDGES.tsv").splitlines(keepends=True)
    raw, = [line.split(b":", 1)[1] for line in numbered if line.split(b":", 1)[0] == str(case["original"]+1).encode()]
    require(sha(raw) == case["row_sha256"], "Numbered LPSN release row differs")
    subject, _, obj = raw.decode().split("\t")[:3]
    require((subject, obj) == (selected["taxon"], selected["publication"]), "LPSN released endpoints differ")
    primary = json.loads(source("neutral/LPSN-BIBLIOGRAPHY.json"))
    metadata = json.loads(source("neutral/INDEXED-PUBLICATION.json"))
    if str(primary["id"]) != subject.removeprefix("lpsn:"):
        primary, = [r for r in json_rows("operator/LPSN-REFILL.jsonl") if "lpsn:" + str(r["id"]) == subject]
        metadata, = [r for r in json_rows("operator/MED-REFILL.jsonl") if r["doi"] == primary["publication_doi"]]
    work, pmid = primary["publication_doi"], str(primary["publication_pmid"])
    require(obj == "doi:" + work and (metadata["doi"], str(metadata["id"])) == (work, pmid)
            and primary["ijsem_list_doi"] != work, "Primary and comparison-list citations differ")
    index = json.loads(source("operator/BACDIVE-INDEX-FOUR.json"))[work]
    require(index["work_doi"] == work, "Index work differs")
    return dict(primary_doi=work, primary_pmid=pmid, released_role="publication_object",
                native_role="lpsn_publication", native_lpsn_id=primary["id"], ijsem_list_doi=primary["ijsem_list_doi"],
                ijsem_list_kind=primary["ijsem_list_kind"], work_index_context=index,
                numbered_release_file_sha256=pins["operator/NUMBERED-PUBLICATION-EDGES.tsv"])


def run(args):
    verified = private_pilot(args.verified_pilot) if args.verified_pilot else None
    public = json.loads(checked(args.public, RETURN))
    one, = json.loads(checked(args.physical_pilot, PILOT))["rows"]
    pilot, = [r for r in public["cases"] if triple(r) == triple(one)]
    lpsn = manifest(checked(args.lpsn / "HANDOFF.sha256", LPSN))

    def attach(case, lookups, native):
        n = case["original"]
        name = f"lookups/{n}.json"
        report = json.loads(checked(args.reports / name, lookups[name]))
        require(triple(case) == triple(report) and report["scope_disposition"] == "eligible"
                and report["record_resolution"] == "no_explicit_locator" and not report["strains"],
                "Unexpected direct BacDive lookup")
        source = lpsn_case(args.lpsn, lpsn, case) if case["cohort"] == "LPSN" else literature_case(args.literature, native, case)
        return dict(ordinal=n, occurrence_id=case["occurrence_id"], row_sha256=case["row_sha256"],
                    ordinary_lookup_sha256=lookups[name], direct_bacdive_resolution=report["record_resolution"],
                    public_source_extent=case["source_extent"], source_owner_sha256=case["source_owner_receipt_sha256"],
                    **source)

    first = attach(pilot, {f"lookups/{pilot['original']}.json": LOOKUP_PILOT}, {})
    if args.verified_pilot is None:
        publish(args.out, encoded(first))
        return
    require(verified == encoded(first), "Saved pilot differs")
    census = json.loads(checked(args.census, FULL))
    native = manifest(checked(args.literature / "HANDOFF.sha256", LITERATURE))
    lookups = manifest(checked(args.reports / "lookup-inputs.sha256", LOOKUPS))
    rows = [attach(r, lookups, native) for r in public["cases"]]
    require(first in rows and len(rows) == 8 and {triple(r) for r in rows} == {triple(r) for r in census["newly_enrolled"]},
            "New citation/physical census differs")
    prior_index = checked(args.prior / "case-index-221.tsv", PRIOR)
    old = list(csv.DictReader(prior_index.decode().splitlines(), delimiter="\t"))
    previous = json.loads(checked(args.prior / "counts.json", COUNTS))["result"]
    bases = {"B": args.root, "Task93": args.prior, "B/authored-field-worklist-209-20261211/handoff-v2":
             args.root / "authored-field-worklist-209-20261211/handoff-v2"}
    for entry in old:
        item = json.loads(checked(bases[entry["path_base"]] / entry["path"], entry["sha256"]))
        require(triple(item) == triple(entry), "Prior citation identity differs")
    all_rows = [triple(r) for r in old + rows]
    authored = {triple(r) for r in census["rows"] if r["role"] in {"authored", "authored_and_historical"}}
    require(len(old) == previous["originals"] and len(all_rows) == len(set(all_rows)) == len(authored)
            and set(all_rows) == authored, "Cumulative authored source roster differs")
    marks = [m for r in rows if "related_bacdive_record" in r for m in r["related_bacdive_record"]["doi_occurrences"]]
    distinct = defaultdict(set)
    for m in marks:
        distinct[m["role"]].add(m["normalized_doi"])
    summary = dict(originals=len(rows), distinct_primary_dois=len({r["primary_doi"] for r in rows}),
                   release_routes=dict(Counter(r["released_role"] for r in rows)),
                   distinct_list_dois=len({r["ijsem_list_doi"] for r in rows if "ijsem_list_doi" in r}),
                   native_record_mentions_by_role=dict(Counter(m["role"] for m in marks)),
                   native_record_distinct_by_role={k:len(v) for k,v in distinct.items()},
                   native_record_distinct_acquisition_works=len({m["identity"]["acquisition_doi"] for m in marks
                       if (m.get("identity") or {}).get("acquisition_doi")}),
                   native_record_distinct_dataset_keys=len({m["identity"]["dataset_doi"] for m in marks
                       if (m.get("identity") or {}).get("dataset_doi")}))
    updated = dict(previous, originals=len(all_rows), without_exact_bacdive_field=previous["without_exact_bacdive_field"] + len(rows))
    result = dict(rows=rows, delta=summary, cumulative_direct_bacdive=updated, prior_index_sha256=PRIOR,
                  public_return_sha256=RETURN, census_sha256=FULL, source_reading_attribution=public["source_reading_attribution"],
                  new_scientific_assessments=0)
    publish(args.out, encoded(result), allow_identical=True)
    added = [f"{n}\t{u}\t{s}\tTask94\tlookups/{n}.json\t{lookups[f'lookups/{n}.json']}\n"
             for n,u,s in sorted(triple(r) for r in rows)]
    publish(args.index_out, prior_index + "".join(added).encode(), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ["public", "physical-pilot", "lpsn", "reports", "out"]:
        parser.add_argument("--" + option, type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    for option in ["census", "literature", "prior", "root", "index-out"]:
        parser.add_argument("--" + option, type=Path)
    args = parser.parse_args()
    if args.verified_pilot and not all([args.census, args.literature, args.prior, args.root, args.index_out]):
        parser.error("Full run needs census, literature, prior, root and index-out")
    run(args)
