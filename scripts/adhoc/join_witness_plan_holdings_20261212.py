"""Join selected BacDive DOI witnesses to Task208's saved holdings for #321, 2026-12-12.

Inputs are a per-DOI plan, the native roster and holdings join, and paired external
zero-match reports. Writes a TSV of measured/unknown holdings and source choices.
"""

import argparse
import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path


def zero_selectors(report, native):
    m1 = report["node"] == "m1"
    typed = ("doi_match", "pmid_match") if m1 else ("doi_records", "pmid_records")
    results = report["results"]
    if len(results) != report["external_works"] or not results:
        raise ValueError("External row count differs from the declared count")
    selectors = []
    for row in results:
        if row["literal_overlap"] != (row["doi"] in native):
            raise ValueError("Incorrect external/native overlap")
        alts = row["alternate_spelling_lookups"]
        if (
            row["records"]
            or any(row[name] for name in typed)
            or any(a["records"] or (not m1 and a["doi_records"]) for a in alts.values())
        ):
            raise ValueError("This comparison requires external zero-match reports")
        tested = sorted(k for k, a in alts.items() if not m1 or a["selector"] == "doi:" + k)
        selectors.append((row["doi"], row["pmid"], tested))
    dois = {doi for doi, _, _ in selectors}
    if len(dois) != len(results) or len(dois & native) != report["literal_overlap"]:
        raise ValueError("External distinct or overlap count disagrees with its report")
    return selectors


def external_keys(m1, m5, native):
    if (m1["node"], m5["node"]) != ("m1", "m5") or m1["table_sha256"] != m5["table_sha256"]:
        raise ValueError("Expected two host-specific measurements of the same target table")
    pairs = zero_selectors(m1, native)
    if pairs != zero_selectors(m5, native):
        raise ValueError(
            "External hosts measured different ordered DOI/PMID or alternate selectors"
        )
    return {doi for doi, _, _ in pairs}


def holdings(items):
    if any(not item["object_sha256"] or item["size_bytes"] <= 0 for item in items):
        raise ValueError("Missing payload identity or size")
    kinds = sorted({item["kind"] for item in items})
    return (int(bool(items)), int(bool({"pdf", "fulltext"}.intersection(kinds))), ",".join(kinds))


def native_resources(bound):
    resources = bound["resources"]
    both = bodies = 0
    for doi, row in resources.items():
        m1 = holdings(row["m1"])
        m5 = holdings(row["m5"])
        if not (m1[0] or m5[0]):
            raise ValueError(f"Empty native resource at {doi}")
        both += m1[0] and m5[0]
        bodies += m1[1] or m5[1]
    if (len(resources), both, bodies) != (
        bound["distinct_dois"],
        bound["dois_on_both_hosts"],
        bound["dois_with_pdf_or_fulltext_bytes"],
    ):
        raise ValueError("Native resource entries disagree with the saved holdings counts")
    return resources


def joined_rows(plan, native, resources, external, only_doi):
    previous = ""
    visited_native = set()
    visited_external = set()
    rows = []
    for item in plan:
        doi = item["doi"]
        if doi <= previous:
            raise ValueError("The plan must contain distinct DOI keys in sorted order")
        previous = doi
        if doi in native:
            visited_native.add(doi)
        if doi in external:
            visited_external.add(doi)
        if only_doi is not None and doi != only_doi:
            continue
        flags = item["supplied_strong"], item["best_strong"]
        cohort = {("0", "0"): "other", ("1", "1"): "retained", ("0", "1"): "gained"}.get(flags)
        if cohort is None:
            raise ValueError(f"Unsupported field-coverage transition {flags} at {doi}")

        if doi in native:
            scope = "native_and_external" if doi in external else "native"
        elif doi in external:
            scope = "external"
        else:
            scope = "unmeasured"
        row = [doi, item["record"], item["route"], item["best_ordinal"], cohort, scope]
        for host in ("m1", "m5"):
            if scope == "unmeasured":
                row.extend(("", "", ""))
            else:
                resource = resources.get(doi)
                row.extend(holdings(resource[host] if resource is not None else []))
        rows.append(row)
    if visited_native != native or visited_external != external or not rows:
        raise ValueError("Plan is missing measured DOI keys or requested pilot")
    return rows


def run(args):
    native_bytes = args.native_roster.read_bytes()
    bound = json.loads(args.bound.read_bytes())
    if hashlib.sha256(native_bytes).hexdigest() != bound["source_roster_sha256"]:
        raise ValueError("Native roster differs from the holdings report")
    native = set(gzip.decompress(native_bytes).decode().splitlines())
    resources = native_resources(bound)
    if set(resources) - native or bound["only_doi"] != args.only_doi:
        raise ValueError("Native holdings and requested selection have different scope")
    external = external_keys(
        json.loads(args.m1_external.read_bytes()), json.loads(args.m5_external.read_bytes()), native
    )
    with args.plan.open(newline="") as stream:
        rows = joined_rows(
            csv.DictReader(stream, delimiter="\t"), native, resources, external, args.only_doi
        )
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(
        ["doi", "record", "route", "chosen_ordinal", "field_coverage", "measurement"]
        + [f"{host}_{metric}" for host in ("m1", "m5") for metric in ("bytes", "body", "kinds")]
    )
    writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "native-roster", "bound", "m1-external", "m5-external"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--only-doi", help="Match the scoped native pilot report")
    run(parser.parse_args())
