"""Export the 16 UTC native/external DOI union as a private lookup TSV for #321, 2026-12-11.

Inputs are the checked native literal roster, raw citation counts, external PMID
item crosswalk, supplementary DOI pairs, two-host holdings and M1 work audit.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from export_bacdive_literal_doi_holdings_20261211 import flags
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = "10.1271/bbb.61.884"
PINS = {
    "native": (
        "portable-bacdive-doi-731-1100-20261211/literal-doi-holdings.tsv.gz",
        "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832",
    ),
    "roster": (
        "all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
        "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0",
    ),
    "items": (
        "pmid-only-item-source-crosswalk-20261211/full.json.gz",
        "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7",
    ),
    "pairs": (
        "pmid-only-393-m1-library-20261211/pairs.tsv",
        "4a6d24aa07c7322fba0f785832a7873a39607da929d84946bc7cb51d9450ef65",
    ),
    "publisher_note": (
        "bacdive-pmid-only-med-identity-20261211/PUBLISHER-IDENTIFIER-ADDENDUM.md",
        "230b179c86449ed3f14f74493b55b0b06087e141a2ce849be1f47bf76b7699d7",
    ),
    "held": (
        "library-bacdive-availability-1600-20261211/bound-summary.json",
        "e586b36db125926de6396a7b7b76f54dea22c1be66113e8cfe6824ae5d19c25f",
    ),
    "m1_work_audit": (
        "pmid-only-393-m1-library-20261211/full.json",
        "b9471f3ecb10836562741ac058c7023dfff0d96c50207d806d3be37e3db40ad8",
    ),
}

HEADER = (
    "doi",
    "membership",
    "literal_numbered_reference_mentions",
    "literal_bibliography_mentions",
    "pmid_only_numbered_reference_items",
    "pmid_only_bibliography_items",
    "external_pmid",
    "external_doi_evidence",
    "med_doi_status",
    "med_doi_as_reported",
    "m1_held",
    "m1_abstract",
    "m1_body",
    "m5_held",
    "m5_abstract",
    "m5_body",
)
EVIDENCE = {
    "MED": "MED",
    "earlier_external": "OpenAlex",
    "MED,earlier_external": "MED+publisher",
    "journal_header": "SciELO",
}


def read(root, name):
    path, sha = PINS[name]
    data = checked_file(root / path, sha)
    return gzip.decompress(data) if path.endswith(".gz") else data


def tsv_dicts(data):
    return csv.DictReader(io.StringIO(data.decode()), delimiter="\t")


def as_tsv(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return stream.getvalue().encode()


def attribution_rows(items, pairs):
    counts, metadata = defaultdict(Counter), {}
    for item in items:
        pmid = item["pmid"]
        if pmid not in pairs:
            require(
                item["med_status"] == "med_without_reported_doi",
                "Unassigned item has a different MED status",
            )
            continue
        pair = pairs[pmid]
        key, source = pair["doi"], EVIDENCE[pair["attribution"]]
        require(item["source_role"] in ("reference", "bibliography"), "Unknown native role")
        if source.startswith("MED"):
            require(item["unambiguous_med_doi"] == key, "Different MED key")
        else:
            require(
                item["unambiguous_med_doi"] is None
                and item["med_status"] == "malformed_reported_doi",
                "Supplementary work differs from its MED evidence",
            )
        if item["prior_external"]:
            require(
                {x["external_doi"].lower() for x in item["prior_external"]} == {key},
                "Earlier independent attribution differs",
            )
        (raw,) = {r["reported_doi"] for r in item["med_results_by_page_sha256"].values()}
        annotation = (pmid, source, item["med_status"], raw)
        require(key not in metadata or metadata[key] == annotation, "Conflicting work identities")
        metadata[key] = annotation
        counts[key][item["source_role"]] += 1
    return counts, metadata


def project(key, native, counts, metadata, held):
    literal = native.get(key)
    external = metadata.get(key)
    membership = "both" if literal and external else "literal_only" if literal else "external_only"
    ref, bib = literal if literal else (0, 0)
    extra = counts.get(key, {})
    source = external or ("", "", "", "")
    resources = held.get(key, {})
    m1 = flags({r["kind"] for r in resources.get("m1", [])})
    m5 = flags({r["kind"] for r in resources.get("m5", [])}) if literal else ("NA",) * 3
    return (
        key,
        membership,
        ref,
        bib,
        extra.get("reference", 0),
        extra.get("bibliography", 0),
        *source,
        *m1,
        *m5,
    )


def run(root, out, saved_pin):
    native = {
        r["literal_doi"]: (int(r["numbered_reference_mentions"]), int(r["bibliography_mentions"]))
        for r in tsv_dicts(read(root, "native"))
    }
    roster = read(root, "roster").decode().splitlines()
    require(list(native) == roster and len(native) == 84671, "Literal source membership differs")
    pairs = {r["pmid"]: r for r in tsv_dicts(read(root, "pairs"))}
    keys = {r["doi"] for r in pairs.values()}
    require(
        len(keys) == len(pairs) == 393 and len(keys & native.keys()) == 5,
        "External key denominator or overlap differs",
    )
    rows = json.loads(read(root, "items"))["rows"]
    require(
        len({r["item_pointer"] for r in rows}) == len(rows) == 1827,
        "Duplicate source item or incomplete coverage",
    )
    work_audit = json.loads(read(root, "m1_work_audit"))
    require(
        work_audit["scope"] == "full"
        and len(work_audit["works"]) == len(pairs)
        and {r["pmid"]: r["doi"] for r in work_audit["works"]}
        == {p: r["doi"] for p, r in pairs.items()}
        and all(r["matches"] == [] for r in work_audit["works"]),
        "M1 external work audit differs from measured empty scope",
    )
    held = json.loads(read(root, "held"))["resources"]
    require(
        held.keys() <= native.keys() and held.keys().isdisjoint(keys), "Changed holdings or key"
    )
    read(root, "publisher_note")
    control_pmids = {pmid for pmid, pair in pairs.items() if pair["doi"] == PILOT}
    counts, metadata = attribution_rows((r for r in rows if r["pmid"] in control_pmids), pairs)
    control = project(PILOT, native, counts, metadata, held)
    require(
        control[:10] == (PILOT, "both", 0, 2, 0, 2, "9178566", "MED", "one_reported_doi", PILOT)
        and control[10:] == (0,) * 6,
        "Genuine dual-route control differs",
    )
    if saved_pin is None:
        output, data = "pilot.tsv.gz", as_tsv([control])
    else:
        saved = gzip.decompress(checked_file(out / "pilot.tsv.gz", saved_pin))
        require(
            saved == as_tsv([control]), "Persisted control differs before population projection"
        )
        counts, metadata = attribution_rows(rows, pairs)
        require(metadata.keys() == keys, "Missing external source objects")
        result = [project(k, native, counts, metadata, held) for k in sorted(native.keys() | keys)]
        require(
            len(result) == 85059
            and [sum(r[i] for r in result) for i in range(2, 6)] == [173899, 57456, 1, 503]
            and saved == as_tsv([r for r in result if r[0] == PILOT]),
            "Full membership, source counts or repeated control differs",
        )
        output, data = "doi-lookup.tsv.gz", as_tsv(result)
    publish(out / output, gzip.compress(data, mtime=0), allow_identical=True)
    persisted = (out / output).read_bytes()
    require(gzip.decompress(persisted) == data, "Persisted lookup differs")
    print(output, digest(persisted), "uncompressed", digest(data))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--verified-pilot-sha256")
    args = cli.parse_args()
    run(args.root, args.out, args.verified_pilot_sha256)
