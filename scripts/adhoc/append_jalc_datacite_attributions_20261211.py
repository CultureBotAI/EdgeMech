"""Append checked registration and native citation identities to the two portable tables.

EdgeMech #321, 2026-12-11. Reads pinned tables, registration responses and PubMed
summaries locally. Writes separate one-work controls, cumulative tables and the
dated M5 update for the earlier mEDRA cohort. Does not acquire publications.
"""

import argparse
import gzip
import io
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from append_corroborated_openalex_dois_20261211 import rows_of
from append_medra_work_attributions_20261211 import V4_HEADER, WORK_FIELDS
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

BASE = (*V4_HEADER, *WORK_FIELDS)
WCOLS = (*BASE, "v6_source_routes", "confirmed_jalc_pmids", "jalc_bibliography_items")
ICOLS = ("registry_agency", "registration_doi_as_reported", "registered_object_role", "indexed_work_identity",
         "primary_edition_status", "registry_source_member", "registry_source_sha256", "pmid_source_member",
         "pmid_source_pointer", "native_bacdive_id", "registry_comparison_reason", "v6_confirmed_doi")
PRIMARY = "indexed_article_version_of_record"
THESIS = "distinct_degree_thesis_with_matching_title"
REVIEWED_ROLE_TABLES = {
    "datacite": "142d5ca4ac5a7e251114b93f0ce6278ba698b6f08f520cc0dc7022e071de1b25",
    "jalc": "a2d478432681f609da52659d34f991d0f844f48e97d4eb71461479312c6a3768",
}


def reviewed_roles(agency, payload):
    # These work/edition decisions came from independent bibliographic comparisons.
    require(digest(payload) == REVIEWED_ROLE_TABLES[agency], "Different reviewed registry role table")
    return json.loads(payload)


def registration(agency, role, source, payload):
    """Reopen the registered object; retain work congruence and edition as separate claims."""
    raw = json.loads(payload)
    data = raw["data"]
    if agency == "jalc":
        member, sha = role["source_member"], role["source_sha256"]
        spelling = data["doi"]
        obj = role["role"]
        require(raw["status"] == "OK" and data["ra"] == "JaLC" and data["edition"] == role["edition"]
                and data["content_type"] == role["content_type"], "JaLC registration type or edition differs")
        if obj == PRIMARY:
            require(data["content_type"] == "JA" and data["article_type"] == role["article_type"] == "pub"
                    and data["edition"].get("variation") == "VoR", "Primary journal edition unconfirmed")
            identity, primary = "same_indexed_article", "verified"
        else:
            require(obj == THESIS and data["content_type"] == "BK"
                    and data.get("book_classification") == role["book_classification"] == "03",
                    "Distinct thesis role unconfirmed")
            identity, primary = "distinct_degree_thesis", "distinct_object"
        pmember, psha = role["pubmed_response_member"], role["pubmed_response_sha256"]
    else:
        require(agency == "datacite" and data["type"] == "dois", "Wrong registration agency")
        member, sha = role["datacite_source_member"], role["datacite_source_sha256"]
        attrs = data["attributes"]
        spelling = attrs["doi"]
        obj, identity, primary = role["registered_object_role"], role["work_identity"], role["primary_edition_doi"]
        require(data["id"].casefold() == spelling.casefold() and attrs["types"] == source["attributes"]["types"]
                and obj and identity in {"same_indexed_article", "unresolved"} and primary == "unestablished",
                "Unsupported DataCite edition or object")
        pmember, psha = role["pubmed_source_member"], role["pubmed_source_sha256"]
    require(member == source["path"] and sha == digest(payload) == source["sha256"]
            and type(source["bytes"]) is int and len(payload) == source["bytes"] and source["http_status"] == 200
            and spelling.casefold() == role["doi"] == source["doi"]
            and role["pmid"] == source["pmid"] == source["pubmed"]["uid"]
            and pmember == source["pubmed_member"] and psha == source["pubmed_sha256"]
            and role["pubmed_pointer"] == source["pubmed_pointer"] == "/result/" + role["pmid"]
            and role["reason"].strip(), "Registry or PMID response binding differs")
    return [agency, spelling, obj, identity, primary, member, sha, pmember, role["pubmed_pointer"]]


def bind_one(agency, role, local, reg_zip, pm_zip, items):
    fields = registration(agency, role, local, reg_zip.read(local["path"]))
    pmid = role["pmid"]
    pbytes = pm_zip.read(local["pubmed_member"])
    result = json.loads(pbytes)["result"]
    require(digest(pbytes) == local["pubmed_sha256"] and pmid in result["uids"]
            and result[pmid]["uid"] == pmid and
            [r["value"] for r in result[pmid]["articleids"] if r["idtype"] == "pubmed"] == [pmid],
            "PubMed member or typed identifier differs")
    native = role["native_items"]
    pointers = {n["item_pointer"]: n for n in native}
    group = [item for item in items if item["pmid"] == pmid]
    require(group and len(pointers) == len(native) == len(group)
            and set(pointers) == {r["item_pointer"] for r in group}, "Registry comparison and native item sets differ")
    extensions = {}
    for item in group:
        path = item["item_pointer"]
        n = pointers[path]
        base = item["record_pointer"]
        require(re.fullmatch(r"/(?:0|[1-9][0-9]*)", base)
                and re.fullmatch(base + r"/External links/literature(?:/(?:0|[1-9][0-9]*))?", path)
                and n["record_pointer"] == base and n["role"] == item["native_role"] == "bibliography"
                and type(n["bacdive_id"]) is int and n["bacdive_id"] > 0
                and item["pubmed_response_sha256"] == local["pubmed_sha256"]
                and item["openalex_candidate_doi"] == role["doi"] and item["openalex_status"] == "same_work_doi"
                and item["disposition"] == "outside_checked_registry" and not item["v5_confirmed_doi"],
                "Wrong native position, source role or previous status")
        extensions[path] = [*fields, str(n["bacdive_id"]), role["reason"], role["doi"] if fields[4] == "verified" else ""]
    return extensions


def work_row(doi, prior, pmid, count, catalog):
    if prior:
        row, routes = list(prior.values()), prior["v5_source_routes"]
    else:
        require(pmid and count and catalog.isdisjoint({"doi:" + doi, "pmid:" + pmid}),
                "New work requires measured catalogue absence or a separate positive holdings check")
        row = dict.fromkeys(BASE, "")
        row.update(doi=doi, membership="outside_v5")
        for col in ("all_source_routes", "v4_source_routes", "v5_source_routes"):
            row[col] = "outside_v5"
        for col in [k for k in BASE if k.endswith(("_items", "_mentions"))] + ["m1_held", "m1_abstract", "m1_body"]:
            row[col] = "0"
        row.update(m5_held="NA", m5_abstract="NA", m5_body="NA")
        row, routes = list(row.values()), ""
    if count:
        routes = "+".join(filter(None, (routes, "jalc_pubmed_version_of_record")))
    return [*row, routes, pmid, str(count)]


def medra_holdings(report, prior, table_sha):
    cohort = {k: v["confirmed_medra_pmids"] for k, v in prior.items() if v["confirmed_medra_pmids"]}
    rows = report["results"]
    require(report["host"] == "m5" and report["network_used"] is False and report["table_sha256"] == table_sha
            and {r["doi"]: r["pmid"] for r in rows} == cohort and len(rows) == len(cohort) == 26,
            "Measured host, v5 table or registered mEDRA pairs differ")
    out = []
    for row in sorted(rows, key=lambda r: r["doi"]):
        require(all(row[f] is False for f in ("has_catalog_match", "has_verified_bytes", "has_verified_publication",
                                             "has_verified_abstract", "has_verified_body"))
                and all(row[f] == [] for f in ("doi_records", "pmid_records", "records", "shared_records")),
                "Positive mEDRA holding requires inspection of its payload")
        out.append([row["doi"], row["pmid"], report["started"], report["finished"], "0", "0", "0"])
    return as_tsv(["doi", "pmid", "m5_started", "m5_finished", "m5_held", "m5_abstract", "m5_body"], out)


def project(root, manifest, expected, out, phase):
    config = json.loads(checked_file(manifest, expected))
    inputs = config["inputs"]

    def blob(name):
        return checked(root, inputs[name])

    old_w, old_i = (gzip.decompress(blob(n)) for n in ("works", "items"))
    prior = {r["doi"]: r for r in rows_of(old_w)}
    items = rows_of(old_i)
    require(len(prior) == 85122 and list(prior) == sorted(prior) and tuple(next(iter(prior.values()))) == BASE
            and len({r["item_pointer"] for r in items}) == len(items) == 1321, "Incorrect v5 predecessor")
    catalog = {i.casefold() for r in json.loads(blob("m1_catalogue")).values() for i in r["identifiers"]}
    by_agency = {}
    for agency in ("jalc", "datacite"):
        sources = json.loads(blob(agency + "_full"))["rows"]
        roles = reviewed_roles(agency, blob(agency + "_roles"))
        smap = {r["pmid"]: r for r in sources}
        rmap = {r["pmid"]: r for r in roles["rows"]}
        require(roles["source_full_sha256"] == inputs[agency + "_full"][1] and smap.keys() == rmap.keys()
                and len(smap) == len(sources) == len(roles["rows"]) == {"jalc": 5, "datacite": 7}[agency]
                and len({r["doi"] for r in rmap.values()}) == len(rmap), "Registry populations differ")
        by_agency[agency] = (rmap, smap)
    require(by_agency["jalc"][0].keys().isdisjoint(by_agency["datacite"][0]), "PMID assigned to two agencies")
    item_header = [*items[0], *ICOLS]
    control = config["control_pmid"]
    first = by_agency["jalc"][0][control]
    require(first["role"] == PRIMARY and len(first["native_items"]) == 1 and first["doi"] not in prior,
            "Pilot must introduce one primary article on one native citation")
    with (ZipFile(io.BytesIO(blob("pubmed_zip"))) as pzip, ZipFile(io.BytesIO(blob("jalc_zip"))) as jzip):
        first_ext = bind_one("jalc", first, by_agency["jalc"][1][control], jzip, pzip, items)
        case = next(r for r in items if r["item_pointer"] in first_ext)
        first_item = [*case.values(), *first_ext[case["item_pointer"]]]
        first_work = work_row(first["doi"], None, control, 1, catalog)
        files = {"pilot-work.tsv.gz": gzip_bytes(as_tsv(WCOLS, [first_work])),
                 "pilot-item.tsv.gz": gzip_bytes(as_tsv(item_header, [first_item]))}
        if phase == "pilot":
            for name, data in files.items():
                publish(out / name, data, allow_identical=True)
            return
        require(all((out / k).read_bytes() == v for k, v in files.items()), "Saved positive control differs")
        ext, confirmed = {}, {}
        with ZipFile(io.BytesIO(blob("datacite_zip"))) as dzip:
            for agency, archive in (("jalc", jzip), ("datacite", dzip)):
                roles, sources = by_agency[agency]
                for pmid, role in roles.items():
                    updates = bind_one(agency, role, sources[pmid], archive, pzip, items)
                    require(ext.keys().isdisjoint(updates), "Native position assigned twice")
                    ext.update(updates)
                    if all(r[-1] for r in updates.values()):
                        require(role["doi"] not in confirmed, "Conflicting registered work")
                        confirmed[role["doi"]] = (pmid, len(updates))
    irows = [[*r.values(), *ext.get(r["item_pointer"], [""] * (len(ICOLS) - 1) + [r["v5_confirmed_doi"]])]
             for r in items]
    wrows = [work_row(key, prior.get(key), *confirmed.get(key, ("", 0)), catalog)
             for key in sorted(prior.keys() | confirmed.keys())]
    restored_w = as_tsv(BASE, (r[:len(BASE)] for r in wrows if r[0] in prior))
    restored_i = as_tsv(list(items[0]), (r[:len(items[0])] for r in irows))
    require(restored_w == old_w and restored_i == old_i and first_item in irows and first_work in wrows,
            "Prior table or saved control did not reconstruct")
    prior_count = json.loads(blob("prior_readback"))["previous_506_plus_confirmed_items"]
    new_count = sum(n for uid, n in confirmed.values())
    require(sum(bool(r[-1]) for r in irows) == sum(bool(r["v5_confirmed_doi"]) for r in items) + new_count,
            "New item assignments overlap earlier confirmed items")
    counts = dict(sorted(Counter((r[0] + "/" + r[2]) for r in ext.values()).items()))
    details = dict(control_pmid=control, input_manifest_sha256=expected, reviewed_items_by_registry_role=counts,
                   new_confirmed_items=new_count, confirmed_works=len(confirmed),
                   added_keys=len(confirmed.keys() - prior.keys()), total_works=len(wrows), sidecar_items=len(irows),
                   cumulative_attributed_items=prior_count + new_count,
                   previous_work_stream_sha256=digest(restored_w), previous_item_stream_sha256=digest(restored_i))
    output = {"doi-lookup-v6.tsv.gz": gzip_bytes(as_tsv(WCOLS, wrows)),
              "item-attributions-v6.tsv.gz": gzip_bytes(as_tsv(item_header, irows)),
              "m5-medra-26-holdings.tsv": medra_holdings(json.loads(blob("m5_medra")), prior, inputs["works"][1]),
              "readback.json": (json.dumps(details, indent=2, sort_keys=True) + "\n").encode()}
    for name, data in output.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--manifest", required=True, type=Path)
    cli.add_argument("--manifest-sha256", required=True)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    project(args.root, args.manifest, args.manifest_sha256, args.out, args.phase)
