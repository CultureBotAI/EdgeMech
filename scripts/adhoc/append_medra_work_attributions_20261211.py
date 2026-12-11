"""Extend the private v4 DOI and citation tables with verified mEDRA work identities.

EdgeMech #321, 2026-12-11. Pinned local v4, registry, PubMed-comparison
and catalogue inputs. The positive control and full outputs use the same path.
"""

import argparse
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from append_corroborated_openalex_dois_20261211 import HEADER as V4_HEADER
from append_corroborated_openalex_dois_20261211 import rows_of
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import digest, require

V4 = "portable-bacdive-openalex-doi-20261211/"
MEDRA = "medra-27-registration-metadata-20261211/"
INPUTS = {
    "works": (V4 + "doi-lookup-v4.tsv.gz", "b0bdcefc8efd25a7a264204905bc07f091e402882d2c4efce67389445921fe77"),
    "items": (V4 + "item-attributions-v4.tsv.gz", "b28f40a18223e0cbe8b6c345bdc3dbfbbc470a78df3d4c589959db9a9b90474b"),
    "source": (MEDRA + "full.json", "4150eb33161fae3a9c627aa8b968232aa2b42d02e1f52bb5fa47afc005785e17"),
    "archive": (MEDRA + "medra-article-metadata.zip", "c37dc2267929cc0e30310d2edebc6ce79267be471d3c57dc9eb931a678a29355"),
    "roles": (MEDRA + "reconciled/full.json", "f8344825899a2eb514cf51ae1648215933410f8f3c24003286757dbb31e3dea9"),
    "catalogue": (MEDRA + "local-catalog.json", "82fac30a4a43e61ab5a6794588bfc1a8b68afd7384547a0d9a36b92921039501"),
}
CONTROL = "24363725"
WORK_FIELDS = ("v5_source_routes", "confirmed_medra_pmids", "medra_numbered_items", "medra_bibliography_items")
ITEM_FIELDS = ("medra_disposition", "medra_source_member", "medra_source_sha256", "medra_reason", "v5_confirmed_doi")


def registry_work(row, source, archive):
    member = row["source_member"]
    raw = archive.read(member)
    record = json.loads(raw)
    require(source["source_member"] == member and source["requested_doi"] == row["doi"] == record["DOI"].casefold()
            and digest(raw) == source["sha256"] == row["source_sha256"]
            and record["type"] == "article-journal" and source["state"] == "article_metadata"
            and source["openalex_linked_pmid"] == row["pmid"]
            and row["pubmed_pointer"] == "/result/" + row["pmid"]
            and row["disposition"] in {"primary_article_verified", "unresolved"} and row["reason"].strip(),
            "Registration, named PubMed work and independent disposition differ")


def attach(item, role):
    added = ["", "", "", "", item["v4_confirmed_doi"]]
    if role is not None:
        index = r"(?:0|[1-9][0-9]*)"
        base = item["record_pointer"]
        branch = {"reference": "Reference", "bibliography": "External links/literature"}.get(item["native_role"])
        require(branch is not None and re.fullmatch("/" + index, base)
                and re.fullmatch(rf"{base}/{branch}(?:/{index})?", item["item_pointer"]),
                "Native item pointer differs from its record or citation role")
        require(item["pmid"] == role["pmid"] and item["pubmed_response_sha256"] == role["pubmed_response_sha256"]
                and item["openalex_candidate_doi"] == role["doi"] and item["openalex_status"] == "same_work_doi"
                and item["disposition"] == "outside_checked_registry" and not item["v4_confirmed_doi"],
                "A native item differs from its own unresolved work or PubMed source")
        added = [role["disposition"], role["source_member"], role["source_sha256"], role["reason"],
                 role["doi"] if role["disposition"] == "primary_article_verified" else ""]
    return [*item.values(), *added]


def work_row(doi, prior, confirmed_items, catalog_ids):
    if prior:
        v4 = list(prior.values())
        routes = prior["v4_source_routes"]
    else:
        require(confirmed_items, "A new DOI must have a confirmed native citation")
        pmids = {r["pmid"] for r in confirmed_items}
        require(catalog_ids.isdisjoint({"doi:" + doi} | {"pmid:" + uid for uid in pmids}),
                "A new key has a catalogue hit and requires an independent holdings check")
        empty = dict.fromkeys(V4_HEADER, "")
        empty.update(doi=doi, membership="outside_v4", all_source_routes="outside_v4", v4_source_routes="outside_v4")
        for name in ("literal_numbered_reference_mentions", "literal_bibliography_mentions",
                     "pmid_only_numbered_reference_items", "pmid_only_bibliography_items", "numbered_title_items",
                     "confirmed_openalex_numbered_items", "confirmed_openalex_bibliography_items",
                     "m1_held", "m1_abstract", "m1_body"):
            empty[name] = "0"
        for name in ("m5_held", "m5_abstract", "m5_body"):
            empty[name] = "NA"
        v4 = list(empty.values())
        routes = ""
    if confirmed_items:
        routes = "+".join(filter(None, (routes, "medra_pubmed_registration")))
    pmids = sorted({r["pmid"] for r in confirmed_items}, key=int)
    counts = Counter(r["native_role"] for r in confirmed_items)
    return [*v4, routes, "|".join(pmids), str(counts["reference"]), str(counts["bibliography"])]


def project(root, out, phase):
    blobs = {name: checked(root, entry) for name, entry in INPUTS.items()}
    v4_bytes = gzip.decompress(blobs["works"])
    v4_items = gzip.decompress(blobs["items"])
    prior = {r["doi"]: r for r in rows_of(v4_bytes)}
    require(len(prior) == 85096 and list(prior) == sorted(prior) and tuple(next(iter(prior.values()))) == V4_HEADER,
            "Wrong v4 work table")
    items = rows_of(v4_items)
    require(len(items) == len({r["item_pointer"] for r in items}) == 1321, "Duplicate or missing v4 source positions")
    role_rows = json.loads(blobs["roles"])["rows"]
    source_rows = json.loads(blobs["source"])["rows"]
    roles = {row["pmid"]: row for row in role_rows}
    sources = {row["openalex_linked_pmid"]: row for row in source_rows}
    require(len(role_rows) == len(source_rows) == len(roles) == len(sources) == 27 and roles.keys() == sources.keys(),
            "Different registry and comparator populations")
    catalogue = json.loads(blobs["catalogue"])
    catalog_ids = {name.casefold() for record in catalogue.values() for name in record["identifiers"]}
    work_header = [*V4_HEADER, *WORK_FIELDS]
    item_header = [*items[0], *ITEM_FIELDS]
    first = roles[CONTROL]
    control_items = [r for r in items if r["pmid"] == CONTROL]
    require(len(control_items) == 1 and first["disposition"] == "primary_article_verified",
            "Control must be one confirmed work and one native item")
    with ZipFile(io.BytesIO(blobs["archive"])) as archive:
        registry_work(first, sources[CONTROL], archive)
        first_item = attach(control_items[0], first)
        first_work = work_row(first["doi"], prior.get(first["doi"]), control_items, catalog_ids)
        control_files = {
            "pilot-work.tsv.gz": gzip_bytes(as_tsv(work_header, [first_work])),
            "pilot-item.tsv.gz": gzip_bytes(as_tsv(item_header, [first_item])),
        }
        if phase == "pilot":
            for filename, content in control_files.items():
                publish(out / filename, content, allow_identical=True)
            return
        require(all((out / name).read_bytes() == content for name, content in control_files.items()),
                "Saved work or item control differs")
        for pmid, role in roles.items():
            registry_work(role, sources[pmid], archive)

    attributed = []
    by_doi = defaultdict(list)
    observed = set()
    for item in items:
        role = roles.get(item["pmid"])
        row = attach(item, role)
        attributed.append(row)
        if role:
            observed.add(role["pmid"])
            if row[-1]:
                by_doi[row[-1]].append(item)
    require(observed == roles.keys(), "A registered work has no native position")
    keys = sorted(prior.keys() | by_doi.keys())
    output = [work_row(key, prior.get(key), by_doi.get(key, []), catalog_ids) for key in keys]
    restored_works = as_tsv(V4_HEADER, (r[:len(V4_HEADER)] for r in output if r[0] in prior))
    restored_items = as_tsv(list(items[0]), (r[:len(items[0])] for r in attributed))
    require(restored_works == v4_bytes and restored_items == v4_items, "v4 source streams differ")
    require(first_work == output[keys.index(first["doi"])] and first_item in attributed, "Full control differs")
    counts = Counter(r[-1] for r in attributed if r[-1])
    require(sum(counts.values()) == sum(bool(r["v4_confirmed_doi"]) for r in items) + sum(map(len, by_doi.values())),
            "New and prior item assignments overlap")
    publish(out / "doi-lookup-v5.tsv.gz", gzip_bytes(as_tsv(work_header, output)), allow_identical=True)
    publish(out / "item-attributions-v5.tsv.gz", gzip_bytes(as_tsv(item_header, attributed)), allow_identical=True)
    details = dict(prior_works=len(prior), total_works=len(keys), new_keys=len(by_doi.keys() - prior.keys()),
                   existing_keys=len(by_doi.keys() & prior.keys()), medra_primary_pmids=len({r["pmid"] for group in by_doi.values() for r in group}),
                   new_items_by_role=dict(Counter(r["native_role"] for group in by_doi.values() for r in group)),
                   unresolved_medra_items=sum(r[-5] == "unresolved" for r in attributed),
                   previous_506_plus_confirmed_items=506 + sum(counts.values()),
                   previous_work_stream_sha256=digest(restored_works), previous_item_stream_sha256=digest(restored_items),
                   inputs={name: pair[1] for name, pair in INPUTS.items()})
    publish(out / "readback.json", (json.dumps(details, sort_keys=True, indent=2) + "\n").encode(), allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    project(args.root, args.out, args.phase)
