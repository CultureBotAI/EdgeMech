"""Join access evidence to each literal September BacDive DOI, December 10, 2026.

Inputs are frozen citation locators, raw roles, registry and literature
measurements. Output is a private DOI-keyed index with dated host holdings.
A single exported DOI with two historical PMID associations gates the full run.
"""

import argparse
import gzip
import os
import stat
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_citation_json_20261208 import load_artifact_json
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import FIELDS, MED, read_json
from verify_bacdive_med_completeness_20261210 import checked_file, require

ROSTER = ("all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
          "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0")
MENTIONS = ("all-bacdive-doi-locators/full/mentions.parquet",
            "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa")
WITNESSES = ("all-bacdive-doi-locators/full/witnesses.parquet",
             "0e17b1d3d6e9d9d6465ca0cda051a3faaf050adda1132e709b369377c75c55bc")
DATACITE = ("datacite-straininfo-registrations-20261210/full-final.json.gz",
            "82a9e027466b6ca26210771a933ba78c39d8907622cb401ffaf2f7c7cb2fe447")
HOSTS = {
    "m1": ("library-bacdive-availability-2200-20261210/m1-full.json",
           "aeba6b33ad13e73b08eee5dbdd6da699d5342c336c9756002badd9b798e55c5c"),
    "m5": ("library-bacdive-availability-2100-20261210/m5-full.json",
           "86cd454a03f7b4a76bb52f56d0a26908fe4c589f017bf4b68ffde2cb2c57ba6c"),
}
LEWIN = ("lewin-field-reference-20261210/neutral-6916420/SOURCE-EXTENT.md",
         "b5ba065ad5fab2e4ea44d92b869e089dc9feb0ccf5b01b3584d33e476f321a86")
PILOT = "10.5817/csf2021-5-172"
MED_TEXT = {"EXACT_ABSTRACT", "HELD_ABSTRACT_CORE_UNMEASURED", "HELD_OTHER_TEXT_CORE_UNMEASURED"}
EXCEPTION_TEXT = {"prior_text", "new_crossref_abstract", "new_core_abstract",
                  "index_abstract_measured_no_local_article", "publisher_abstract_passage_read_no_local_article"}


def check_partitions(keys, roles, datasets, med, exceptions, pairs):
    counts = Counter(list(datasets) + list(med) + list(exceptions))
    require(counts == dict.fromkeys(keys, 1), "Missing, extra or multiply assigned literal DOI")
    require(roles.keys() == set(keys), "Raw citation roles cover a different roster")
    require(sum(sum(row.values()) for row in roles.values()) == 231355, "Raw mention count differs")
    require((len(datasets), len(med), len(exceptions)) == (46260, 38286, 125), "Partition sizes differ")
    require(Counter(r["group"] for r in exceptions.values()) ==
            {"no_same_item_pmid": 99, "historical_med_exception": 26}, "Exception groups differ")
    actual = Counter((doi, pair["pmid"]) for doi, article in med.items() for pair in article["pairs"])
    expected = Counter((row["doi"], row["pmid"]) for row in pairs)
    require(actual == expected and len(expected) == sum(expected.values()) == 38287, "Historical pairs differ")
    require(all(article["raw_role_counts"] == roles[doi] for doi, article in med.items()),
            "MED source roles differ from the frozen raw roles")


def library_records(root, keys):
    index = defaultdict(list)
    as_of = {}
    for host, pin in HOSTS.items():
        report = read_json(root, pin)
        require(report["host"] == host and report["only_doi"] is None
                and report["selected_roster_keys"] == len(keys) and report["roster_sha256"] == ROSTER[1],
                "Dated host measurement covers a different roster")
        as_of[host] = report["finished"]
        for record in report["objects"]:
            require(record["state"] in {"catalog_only", "verified_local_bytes"}, "Unknown holdings state")
            for doi in record["matching_dois"]:
                require(doi in keys, "Host DOI outside the frozen roster")
                index[doi].append({"host": host, **{k: record[k] for k in (
                    "state", "kind", "size_bytes", "record_sha256", "object_sha256")}})
    return as_of, index


def matched_holdings(literal, work, library):
    """Keep one record per host and annotate each matching DOI in this citation."""
    found = {}
    for doi in dict.fromkeys((literal, work)):
        for original in library.get(doi, []):
            key = original["host"], original["record_sha256"]
            entry = found.setdefault(key, {**original, "matched_dois": []})
            entry["matched_dois"].append(doi)
    return list(found.values())


def citation(doi, roles, datasets, med, exceptions, library):
    work = exceptions[doi]["work"] if doi in exceptions else doi
    row = {"raw_mention_counts": roles[doi], "work_doi": work, "library": matched_holdings(doi, work, library)}
    evidence = set()
    if doi in datasets:
        row.update(group="straininfo_dataset", registration=datasets[doi])
    elif doi in med:
        pairs = med[doi]["pairs"]
        row.update(group="historical_med_match", pairs=pairs)
        evidence.update(p["status"] for p in pairs if p["status"] in MED_TEXT)
    else:
        original = exceptions[doi]
        require(original["literal"] == doi, "Exception row belongs to a different literal DOI")
        row.update(group=original["group"], exception=original)
        if original["access_status"] in EXCEPTION_TEXT:
            evidence.add(original["access_status"])
    if doi == "10.1099/00221287-58-2-189":
        row["publisher_summary_readback_sha256"] = LEWIN[1]
        evidence.add("publisher_summary_read")
    for record in row["library"]:
        if record["state"] == "verified_local_bytes" and record["kind"] in {"abstract", "fulltext", "pdf"}:
            evidence.add("local_" + record["kind"])
    row["text_evidence"] = sorted(evidence)
    return row


def report(dois, inputs, as_of, roles, datasets, med, exceptions, library):
    rows = {doi: citation(doi, roles, datasets, med, exceptions, library) for doi in dois}
    totals = defaultdict(Counter)
    for doi, row in rows.items():
        group = totals[row["group"]]
        group["keys"] += 1
        group["mentions"] += sum(row["raw_mention_counts"].values())
        group["keys_with_text_evidence"] += bool(row["text_evidence"])
        body_dois = {matched for x in row["library"]
                     if x["state"] == "verified_local_bytes" and x["kind"] in {"pdf", "fulltext"}
                     for matched in x["matched_dois"]}
        group["keys_with_verified_literal_body"] += doi in body_dois
        group["keys_with_verified_work_body"] += row["work_doi"] in body_dois
    return {"source_sha256": inputs, "host_finished_utc": as_of, "by_group": totals,
            "keys": len(rows), "rows": rows, "new_scientific_assessments": 0}


def confirm_saved_pilot(path, expected):
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode) == 0o600, "Expected private pilot")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(os.path.samestat(before, opened) and before.st_mode == opened.st_mode
                and stream.read() == expected, "Saved pilot source binding or bytes differ")
        end = path.lstat()
        require(os.path.samestat(end, opened) and end.st_mode == opened.st_mode, "Saved pilot identity changed")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "med", "exceptions", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--med-sha256", required=True)
    cli.add_argument("--exceptions-sha256", required=True)
    cli.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    pins = [ROSTER, FIELDS, DATACITE, MED, MENTIONS, WITNESSES, LEWIN, *HOSTS.values()]
    inputs = dict(pins)
    inputs.update(med_text=args.med_sha256, exception_text=args.exceptions_sha256)
    for name, pin in (MENTIONS, WITNESSES, LEWIN):
        checked_file(args.root / name, pin)
    keys = gzip.decompress(checked_file(args.root / ROSTER[0], ROSTER[1])).decode().splitlines()
    require(len(keys) == len(set(keys)) == 84671, "Different literal DOI roster")
    roles = read_json(args.root, FIELDS)["doi_mention_counts"]
    datasets = read_json(args.root, DATACITE)["registrations"]
    med = load_artifact_json(gzip.decompress(checked_file(args.med, args.med_sha256)))["by_doi"]
    exceptions = load_artifact_json(checked_file(args.exceptions, args.exceptions_sha256))["rows"]
    check_partitions(keys, roles, datasets, med, exceptions, read_json(args.root, MED)["pairs"])
    as_of, library = library_records(args.root, set(keys))
    data = (inputs, as_of, roles, datasets, med, exceptions, library)
    pilot = gzip.compress(encoded(report([PILOT], *data)), mtime=0)
    if args.verified_pilot:
        confirm_saved_pilot(args.verified_pilot, pilot)
        output = gzip.compress(encoded(report(keys, *data)), mtime=0)
    else:
        output = pilot
    publish(args.out, output, allow_identical=True)


if __name__ == "__main__":
    main()
