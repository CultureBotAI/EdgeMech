"""Crosswalk the unresolved native bibliography at 1,116 to dated source observations.

Inputs are pinned local source receipts, actual PubMed and Europe PMC response bytes,
and the 1,115 position index with unchanged 1,116 bibliography. Output is one TSV row
per native citation item. This is a bibliographic audit, 2026-12-14.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

INPUTS = {
    "index": (
        "native-position-review-context-1115-20261214/article-identity/citation-positions.sqlite",
        "92b6fe47769846ac7a142b1eb84b39192fbf44a93cdb93231da9b5bae3967a57",
    ),
    "baseline": (
        "v13-residual-pmid-own-doi-1011-20261213/verified/residual-by-item-1217.tsv.gz",
        "c9ac7ba83ccf7629ecbb4c555f006ca7fd5a417e368215f83381cb66cc6781f7",
    ),
    "primary": (
        "primary-pubmed-coverage-v13-898-20261213/all-v10-positions-through-v13.tsv",
        "9f3ffcb92b39465bb3eecbb2e0d57e8ce66bee91c02b2307b0904e7d59a140ba",
    ),
    "xml": (
        "pubmed-996-primary-article-identifiers-20261211/pubmed-996-efetch.zip",
        "e573924457d3f5365148c7522f7a575a649c8a3a8ecd27a101a496b215e609b1",
    ),
    "off_pilot": (
        "ncbi-primary-article-identifiers-offcohort12-20261213/pilot-19092.xml",
        "eb3b24ba69b6889660ddd72b00ef0b7bfa700e89da97f45c992983122c5cad00",
    ),
    "off_full": (
        "ncbi-primary-article-identifiers-offcohort12-20261213/remaining11-and-control.xml",
        "5de9f679b3bbc3216e4becef3f2cb11e6640460c034bbd3959494e6fcc9bd1cc",
    ),
    "med": (
        "v13-residual-pmid-own-doi-1011-20261213/verified/retained-same-pmid-results.jsonl",
        "13489cc9c6a0ee6b1b248ec08d80f724446bf97c54c2bcd231965863f3450c73",
    ),
    "oa": (
        "residual-openalex-esummary-comparison-20261211/full.json",
        "70add0b6322bcc6cc78c94b3a637f83d0c294513e966f715bf4880c1ffd00509",
    ),
    "late": (
        "residual-pmid-late-publisher-issue-index-85186-20261213/24-work-role-readback.tsv",
        "9d8b7f3a51be8a874362d4a8506a3c7802a67cb95b624d50b4eb7e349957c505",
    ),
    "archive": (
        "publisher-archive-position-closure-85186-20261214/all-1827-0048.tsv",
        "dd4b0b9560b1336ee7ebf71ccc878a373bceaf80a23ddf5cf6b098a04190f0be",
    ),
    "biken": (
        "biken-1016217-edition-comparison-85186-20261213/READBACK.md",
        "dbab72e173e66d451a2e6c9df14b61fe0595e1699d49408315d8d074328fca2a",
    ),
    "wich": (
        "wichienchot-citation-boundaries-85186-20261213/full/article-identities.tsv",
        "2d90ac36172b7b80ddf551094fdebc1711aa5cd733a70d535aca5bc47b7eb648",
    ),
    "pagination": (
        "pubmed-19092-first-page-identity-20261211/SECONDARY-PAGINATION.md",
        "2862d92932ebde750ebcd5fa40f58859c964407bedd7c1b608f13a1df320178f",
    ),
    "pub_report": (
        "pubmed-996-primary-article-identifiers-20261211/full.json",
        "f406a9dbd147527832d6b7663b777006bd200928f94ce026ccc152ff71924244",
    ),
    "off_report": (
        "ncbi-primary-article-identifiers-offcohort12-20261213/primary-article-identifiers.json",
        "a4c24a8dfac9ceec46036310ef8157a15a0189799dd4776a24fbeaab993465ce",
    ),
    "med_sha": (
        "v13-residual-pmid-own-doi-1011-20261213/verified/matching-response-pins.sha256",
        "1f50d99a6a9f249309628d260e6a728e1c66dbd126f6525ba2b688ea2f4deb80",
    ),
}
COLUMNS = (
    "bacdive_id item_pointer native_role pmid native_data_line pubmed_primary_status "
    "pubmed_xml_observations med_status med_observations esummary_status esummary_sha256 "
    "openalex_status openalex_candidate_doi openalex_bibliographic_status openalex_observation "
    "registered_candidate registered_object_role primary_edition_status registration_sha256 "
    "pmc_front_status pmc_front_sha256 pii_status pii_sha256 recurrent_status recurrent_sha256 "
    "late_publisher_issue_status "
    "late_publisher_issue_observation archive_projection_status archive_projection_observation "
    "case_specific_observations"
).split()


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Input SHA-256 differs: {path}")
    return data


def tsv(data):
    return csv.DictReader(io.StringIO(data.decode()), delimiter="\t")


def indexed(rows, key):
    result = {}
    for row in rows:
        k = row[key]
        if not k or k in result:
            raise ValueError(f"Missing or repeated source key {k}")
        result[k] = row
    return result


def identifiers(article, path, attribute):
    return [
        node.text.strip()
        for node in article.findall(path)
        if node.get(attribute, "").lower() == "doi" and node.text and node.text.strip()
    ]


def xml_rows(data, name, when, wanted):
    digest = hashlib.sha256(data).hexdigest()
    for i, art in enumerate(ET.fromstring(data).findall("PubmedArticle")):
        pmid = art.findtext("./MedlineCitation/PMID")
        if pmid not in wanted:
            continue
        yield (
            pmid,
            {
                "member": name,
                "sha256": digest,
                "article_index": i,
                "observed_utc": when,
                "article_ids": identifiers(art, "./PubmedData/ArticleIdList/ArticleId", "IdType"),
                "electronic_location": identifiers(
                    art, "./MedlineCitation/Article/ELocationID", "EIdType"
                ),
                "cited_doi_positions": [
                    {"reference_number": number, "doi": doi}
                    for number, reference in enumerate(
                        art.findall("./PubmedData/ReferenceList//Reference"), start=1
                    )
                    for doi in identifiers(reference, "./ArticleIdList/ArticleId", "IdType")
                ],
            },
        )


def pubmed(operands, wanted):
    result = defaultdict(list)
    report = json.loads(operands["pub_report"])
    with zipfile.ZipFile(io.BytesIO(operands["xml"])) as archive:
        for i, page in enumerate(report["pages"]):
            if not set(page["requested"]) & wanted:
                continue
            path = f"responses/page-{i:02d}.xml"
            data = archive.read(path)
            if hashlib.sha256(data).hexdigest() != page["sha256"]:
                raise ValueError(f"Wrong XML response {path}")
            for pmid, obs in xml_rows(data, path, page["observed_utc"], wanted):
                saved = report["by_pmid"].get(pmid)
                if saved is None or (obs["article_index"], obs["sha256"]) != (
                    saved["article_index"],
                    saved["response_sha256"],
                ):
                    raise ValueError(f"XML/source index disagreement for {pmid}")
                result[pmid].append(obs)
    off = json.loads(operands["off_report"])
    for i, key in enumerate(("off_pilot", "off_full")):
        receipt = off["responses"][i]
        if receipt["sha256"] != INPUTS[key][1]:
            raise ValueError("Off-cohort XML receipt changed")
        for pmid, obs in xml_rows(operands[key], INPUTS[key][0], receipt["retrieved_utc"], wanted):
            result[pmid].append(obs)
    return result


def med(root, operands, wanted):
    receipts = {
        p: h for h, p in (s.split("  ", 1) for s in operands["med_sha"].decode().splitlines())
    }
    needed = defaultdict(list)
    for line in operands["med"].splitlines():
        hit = json.loads(line)
        if hit["pmid"] in wanted:
            needed[hit["path"]].append(hit)
    result = defaultdict(list)
    for path, hits in needed.items():
        response = json.loads(checked(root / path, receipts[path]))
        for hit in hits:
            row = response["resultList"]["result"][hit["index"]]
            if (
                row["source"] != "MED"
                or str(row["id"]) != hit["pmid"]
                or (row.get("pmid") and str(row["pmid"]) != hit["pmid"])
                or (row.get("doi") or "") != (hit["doi"] or "")
            ):
                raise ValueError(f"Wrong MED record in {path} at {hit['index']}")
            result[hit["pmid"]].append(
                {
                    "member": path,
                    "sha256": receipts[path],
                    "result_index": hit["index"],
                    "doi": row.get("doi") or "",
                }
            )
    return result


def as_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def bind(item, entry, record_key="bacdive_id", role_key="native_role"):
    if (str(item["bacdive_id"]), item["pmid"], item["native_role"]) != (
        entry[record_key],
        entry["pmid"],
        entry[role_key],
    ):
        raise ValueError(f"Native source identity disagrees at {item['item_pointer']}")


def make_rows(root, operands, selector, scratch):
    db_path = scratch / "source.sqlite"
    db_path.write_bytes(operands.pop("index"))
    db = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    try:
        native = [
            dict(r)
            for r in db.execute(
                """SELECT bacdive_id,pointer AS item_pointer,native_role,
            pmid,data_line,item_attribution_json FROM positions WHERE doi IS NULL
            AND (? IS NULL OR pmid=?) ORDER BY data_line""",
                (selector, selector),
            )
        ]
    finally:
        db.close()
    if not native:
        raise ValueError("No unresolved position has the exact requested PMID")
    wanted = {r["pmid"] for r in native}
    primary = indexed(tsv(operands["primary"]), "item_pointer")
    legacy = indexed(tsv(gzip.decompress(operands["baseline"])), "item_pointer")
    archive = indexed(tsv(operands["archive"]), "item_pointer")
    late = indexed(tsv(operands["late"]), "pmid")
    wich = indexed(tsv(operands["wich"]), "item_pointer")
    oa = json.loads(operands["oa"])["by_pmid"]
    xml = pubmed(operands, wanted)
    med_rows = med(root, operands, wanted)
    for item in native:
        pointer, pmid = item["item_pointer"], item["pmid"]
        old, meta, arc = legacy[pointer], primary[pointer], archive[pointer]
        for entry in (old, meta, arc):
            bind(item, entry)
        if old["v13_effective_doi"] or arc["inclusive_doi"]:
            raise ValueError(f"Unexpected prior assignment at {pointer}")
        native_meta = json.loads(item["item_attribution_json"])
        hits = xml[pmid]
        if bool(hits) != bool(old["pubmed_source"] in ("996_primary_XML", "12_primary_XML")):
            raise ValueError(f"Primary observation coverage changed at {pointer}")
        xml_dois = {
            doi
            for x in hits
            for field in ("article_ids", "electronic_location")
            for doi in x[field]
        }
        m = med_rows[pmid]
        if len(m) != int(old["med_rows"]) or sum(bool(r["doi"]) for r in m) != int(
            old["rows_with_doi"]
        ):
            raise ValueError(f"MED coverage changed at {pointer}")
        external = oa.get(pmid)
        if external and (external["source_sha256"], external["pubmed_source_sha256"]) != (
            native_meta.get("openalex_page_sha256"),
            native_meta.get("pubmed_response_sha256"),
        ):
            raise ValueError(f"Provider/source receipts disagree for {pmid}")
        note = []
        if pmid == "1016217":
            note.append(
                {
                    "role": "archived_copy_original_version_unestablished",
                    "doi": "10.18910/82609",
                    "source": INPUTS["biken"][0],
                    "sha256": INPUTS["biken"][1],
                }
            )
        if pmid == "19092":
            note.append(
                {
                    "role": "secondary_pagination_corroboration_original_first_page_unverified",
                    "source": INPUTS["pagination"][0],
                    "sha256": INPUTS["pagination"][1],
                }
            )
        if pointer in wich:
            if wich[pointer]["pmid"] != pmid or wich[pointer]["bacdive_id"] != str(
                item["bacdive_id"]
            ):
                raise ValueError(f"Wrong Wichienchot item {pointer}")
            note.append(
                {
                    "role": "distinct_neighbour_and_shared_author_identifiers",
                    "source": INPUTS["wich"][0],
                    "sha256": INPUTS["wich"][1],
                    "observation": wich[pointer],
                }
            )
        yield (
            item["bacdive_id"],
            pointer,
            item["native_role"],
            pmid,
            item["data_line"],
            ("own_doi_present" if xml_dois else "checked_both_own_fields_empty")
            if hits
            else "outside_two_xml_collections",
            as_json(hits),
            ("own_doi_present" if any(r["doi"] for r in m) else "checked_typed_doi_empty")
            if m
            else "unobserved",
            as_json(m),
            native_meta.get("pubmed_status", ""),
            native_meta.get("pubmed_response_sha256", ""),
            external["provider_status"] if external else "unobserved",
            native_meta.get("openalex_candidate_doi", ""),
            native_meta.get("bibliographic_status", ""),
            as_json(external) if external else "",
            old["registration_doi_as_reported"],
            old["registered_object_role"],
            old["primary_edition_status"],
            native_meta.get("registry_source_sha256", ""),
            meta["pmc_state"],
            meta["pmc_response_sha256"],
            meta["pii_state"],
            meta["pii_response_sha256"],
            meta["recurrent_state"],
            meta["recurrent_response_sha256"],
            "matched_late_source" if pmid in late else "outside_24_matched_works",
            as_json(late[pmid]) if pmid in late else "",
            "matched_retained_projection" if arc["record"] else "outside_0048_selected_projections",
            as_json(arc) if arc["record"] else "",
            as_json(note),
        )


def build(root, out, pmid=None):
    if pmid is not None and (not pmid.isascii() or not pmid.isdigit() or int(pmid) < 1):
        raise ValueError("Select a positive decimal PMID")
    if os.path.lexists(out):
        raise FileExistsError(out)
    operands = {k: checked(root / path, digest) for k, (path, digest) in INPUTS.items()}
    with TemporaryDirectory(dir=out.parent) as temp:
        scratch = Path(temp)
        result = scratch / "positions.tsv"
        with result.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(COLUMNS)
            writer.writerows(make_rows(root, operands, pmid, scratch))
        os.link(result, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pmid", help="Select one exact PMID for a positional pilot")
    args = parser.parse_args()
    build(args.evidence, args.out, args.pmid)
