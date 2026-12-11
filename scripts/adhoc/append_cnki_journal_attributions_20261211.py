"""Extend the two frozen v6 bibliographic tables with reviewed CNKI journal identifiers.

EdgeMech #321, 2026-12-11. Read the retained publisher projections, typed PMID
records and one dated M1 catalogue. Save and reopen a single real attribution
before applying the same comparison to the other reviewed bibliography items.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from append_corroborated_openalex_dois_20261211 import rows_of
from append_jalc_datacite_attributions_20261211 import WCOLS
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import digest, require

V6 = "portable-jalc-datacite-doi-20261211/"
JOURNAL = "cnki-3-registration-identities-20261211/journal/canonical/"
CATALOG = "library-bacdive-availability-2200-20261211/m1-jalc-datacite-12/"
INPUTS = {
    "works": (V6 + "doi-lookup-v6.tsv.gz", "d5b1c299dcdf0deabd8e1af72d64c889394002c13dd4b8449b0e41f5eb0b8272"),
    "items": (V6 + "item-attributions-v6.tsv.gz", "9ab4b4f6ec73daa9187bd58434af59ff27fbfa7991b590211d577270ec656266"),
    "prior_summary": (V6 + "readback.json", "d120791ab75ee53834aaa88f791c71b8348b68691743fd825c3ec6dd6e01bce6"),
    "roles": (JOURNAL + "roles.json", "d27523c75eb92c74b4472dc53a15684a9f023e5ff851ea12f8a44d8e4061be23"),
    "publisher_zip": (JOURNAL + "cnki-journal-metadata.zip", "98e7e860f2d605bdc8dbbaab30c5935988e4a3790da87281dee3374d31ce0835"),
    "reviewed_pilot": (JOURNAL + "pilot.json", "de5be63911eb4970870311f8357db6dcfb8e41e6a897204ef65cac0b283c6403"),
    "pubmed_zip": ("bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip",
                   "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24"),
    "m1_status": (CATALOG + "status.json", "5f21c344c25625f6ca48936c074bf5c2292373c1249e2623f30c1c80a09644a7"),
    "m1_catalog": (CATALOG + "catalog.json", "c56e284a21b136bbd52fb61cc796439ddbc5bf27fe86837acb3226e46f791bc1"),
    "m1_started": (CATALOG + "started.utc", "f8570aa730fb7c3ba8b2233113cc831e66383ee8d4d3f5ab009e74a27fc7f93b"),
    "m1_finished": (CATALOG + "finished.utc", "9f102e05c64ccb2f4c99e75cb622e7f6610f61ca5d259da1d4d71d490f30e256"),
}
PMIDS = ["25693402", "29738195", "26927383"]
ROUTE = "cnki_publisher_pubmed"
WORK = (*WCOLS, "v7_source_routes", "confirmed_cnki_pmids", "cnki_bibliography_items")
ITEM = ("journal_identifier_role", "journal_evidence_json", "journal_metadata_retrieved_utc",
        "journal_comparison_reason", "journal_pubmed_member", "journal_pubmed_pointer", "pubmed_language",
        "pubmed_publication_date", "v7_confirmed_doi")


def compact(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def source_row(role, pubmed, journal, items):
    uid, doi = role["pmid"], role["doi"]
    raw = pubmed.read(role["pubmed_response_member"])
    record = json.loads(raw)["result"][uid]
    require(digest(raw) == role["pubmed_response_sha256"] and role["pubmed_pointer"] == "/result/" + uid
            and record["uid"] == uid and [(r["idtype"], r["value"]) for r in record["articleids"]] == [("pubmed", uid)]
            and role["role"] == "publisher_article_identifier_verified", "PubMed or publisher role differs")
    native = [i for i in items if i["pmid"] == uid]
    require(len(native) == 1 and role["native_items"] == [
        {k: native[0][k] for k in ("item_pointer", "record_pointer", "native_role")}], "Different native citation")
    item = native[0]
    require(item["native_role"] == "bibliography" and item["disposition"] == "outside_checked_registry"
            and item["pubmed_response_sha256"] == digest(raw) and not item["v6_confirmed_doi"]
            and item["openalex_status"] == "same_work_doi" and item["openalex_candidate_doi"] == doi,
            "Predecessor citation or disposition differs")
    dates, owned = [], []
    for ref in role["evidence"]:
        member = ref["member"]
        data = journal.read(member)
        require(member.startswith(uid + "/") and digest(data) == ref["sha256"], "Different journal member")
        page = json.loads(data)
        if member == uid + "/handle.json":
            require(page["doi"] == doi and page["url"] == ref["url"] and page["registered_urls"],
                    "Resolver projection differs")
            continue
        require(page["url"] == ref["url"] and page["status"] == 200, "Different journal response")
        dates.append(page["retrieved_at"])
        fields = page.get("selected_elements", {})
        owned.extend(t["content"] for t in page["citation_tags"] if t["name"] == "citation_doi")
        if "DOI" in fields:
            owned.append(fields["DOI"])
        if "paperDetail_doi" in fields:
            owned.append(fields["paperDetail_doi"].removeprefix("DOI: ").strip())
    require(owned == [doi], "Expected one article-owned journal DOI")
    return item, [role["role"], compact(role["evidence"]), compact(dates), role["reason"], role["pubmed_response_member"],
                  role["pubmed_pointer"], "+".join(record["lang"]), record["pubdate"], doi]


def work_row(doi, prior, pmid, catalog_ids):
    if prior is None:
        require(pmid and catalog_ids.isdisjoint({"doi:" + doi, "pmid:" + pmid}),
                "New work requires a separate positive holdings verification")
        values = dict.fromkeys(WCOLS, "")
        values.update(doi=doi, membership="outside_v6", m1_held="0", m1_abstract="0", m1_body="0",
                      m5_held="NA", m5_abstract="NA", m5_body="NA")
        for k in WCOLS:
            if k.endswith(("_items", "_mentions")):
                values[k] = "0"
            if k.endswith("source_routes"):
                values[k] = "outside_v6"
        routes = ""
    else:
        values = prior
        routes = prior["v6_source_routes"]
    if pmid:
        routes = "+".join(filter(None, (routes, ROUTE)))
    return [*values.values(), routes, pmid, str(int(bool(pmid)))]


def restore(raw, columns, originals=None):
    rows = csv.reader(io.StringIO(raw.decode()), delimiter="\t")
    header = next(rows)
    require(header[:len(columns)] == list(columns), "Predecessor columns differ")
    return as_tsv(columns, (row[:len(columns)] for row in rows if originals is None or row[0] in originals))


def project(root, out, phase):
    def blob(key):
        return checked(root, INPUTS[key])

    wbytes, ibytes = (gzip.decompress(blob(k)) for k in ("works", "items"))
    works = {r["doi"]: r for r in rows_of(wbytes)}
    items = rows_of(ibytes)
    require(len(works) == 85125 and tuple(next(iter(works.values()))) == WCOLS and list(works) == sorted(works)
            and len({i["item_pointer"] for i in items}) == len(items) == 1321, "Different v6 predecessor")
    status, catalog = (json.loads(blob(k)) for k in ("m1_status", "m1_catalog"))
    require(status["node"] == "m1" and status["status"] == "ok" and status["network_used"] is False
            and status["catalog_records"] == len(catalog), "Different measured host")
    times = [blob(k).decode().strip() for k in ("m1_started", "m1_finished")]
    ids = {i.casefold() for entry in catalog.values() for i in entry["identifiers"]}
    roles = json.loads(blob("roles"))
    rows = roles["rows"]
    first = json.loads(blob("reviewed_pilot"))
    require([r["pmid"] for r in rows] == PMIDS and len({r["doi"] for r in rows}) == 3 and first == rows[0]
            and roles["pilot_sha256"] == INPUTS["reviewed_pilot"][1]
            and roles["source_zip_sha256"] == INPUTS["publisher_zip"][1], "Reviewed source or control differs")
    old_cols = list(items[0])
    item_cols = old_cols + list(ITEM)
    with ZipFile(io.BytesIO(blob("publisher_zip"))) as journal, ZipFile(io.BytesIO(blob("pubmed_zip"))) as pubmed:
        case, values = source_row(first, pubmed, journal, items)
        first_item = [*case.values(), *values]
        first_work = work_row(first["doi"], works.get(first["doi"]), first["pmid"], ids)
        pilot = {"pilot-work.tsv.gz": gzip_bytes(as_tsv(WORK, [first_work])),
                 "pilot-item.tsv.gz": gzip_bytes(as_tsv(item_cols, [first_item]))}
        if phase == "pilot":
            for name, raw in pilot.items():
                publish(out / name, raw, allow_identical=True)
            return
        require(all((out / k).read_bytes() == v for k, v in pilot.items()), "Saved one-work pilot differs")
        extra = {case["item_pointer"]: values}
        for role in rows[1:]:
            item, result = source_row(role, pubmed, journal, items)
            require(item["item_pointer"] not in extra, "Repeated native attribution")
            extra[item["item_pointer"]] = result
    new = {r["doi"]: r["pmid"] for r in rows}
    keys = sorted(works.keys() | new.keys())
    wrows = (work_row(k, works.get(k), new.get(k, ""), ids) for k in keys)
    work_table = as_tsv(WORK, wrows)
    irows = [[*i.values(), *extra.get(i["item_pointer"], [""] * (len(ITEM) - 1) + [i["v6_confirmed_doi"]])]
             for i in items]
    item_table = as_tsv(item_cols, irows)
    restored_w, restored_i = restore(work_table, WCOLS, works), restore(item_table, old_cols)
    saved_work = [r for r in csv.reader(io.StringIO(work_table.decode()), delimiter="\t") if r[0] == first["doi"]]
    require(restored_w == wbytes and restored_i == ibytes and first_item in irows
            and saved_work == [first_work], "Reconstruction failed")
    prior = json.loads(blob("prior_summary"))
    before = sum(bool(i["v6_confirmed_doi"]) for i in items)
    earlier = prior["cumulative_attributed_items"] - before
    total = earlier + sum(bool(r[-1]) for r in irows)
    require(total - prior["cumulative_attributed_items"] == len(extra), "Attribution increment differs")
    routes = Counter(r["v7_source_routes"] for r in csv.DictReader(io.StringIO(work_table.decode()), delimiter="\t"))
    literal = sum(n for route, n in routes.items() if "literal" in route.split("+"))
    summary = dict(input_pins=INPUTS, control_pmid=first["pmid"], new_confirmed_items=len(extra),
                   added_work_keys=sorted(new.keys() - works.keys()), v6_key_overlaps=sorted(new.keys() & works.keys()),
                   distinct_doi_keys=len(keys), literal_keys=literal, external_only_keys=len(keys) - literal,
                   external_keys_including_literal_overlap=len(keys) - routes["literal"], route_counts=dict(sorted(routes.items())),
                   sidecar_items=len(items), attributed_pmid_only_items=total, native_pmid_only_items=earlier + len(items),
                   unresolved_pmid_only_items=earlier + len(items) - total, added_bibliography_rows=len(extra),
                   m1_catalog_utc=times, m1_catalog_records=len(catalog), m5_cnki_holdings="unmeasured",
                   restored_v6_work_sha256=digest(restored_w), restored_v6_item_sha256=digest(restored_i))
    for name, raw in {"doi-lookup-v7.tsv.gz": gzip_bytes(work_table), "item-attributions-v7.tsv.gz": gzip_bytes(item_table),
                      "readback.json": (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode()}.items():
        publish(out / name, raw, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    project(args.root, args.out, args.phase)
