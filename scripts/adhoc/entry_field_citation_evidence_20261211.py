"""Check one independently reconstructed entry's bibliographic owner, 2026-12-11.

Inputs are a frozen case-local reconstruction, native source excerpt, release and
producer rows, public reading records and an indexed MED response. The census
appender retains only source locations, publication identities and reading extent.
"""

import json
import re
from pathlib import Path

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import digest, encoded, raw_mentions, triple
from rhea_record_citation_evidence_20261211 import staged_reader

SCHEMA = "numbered-entry-census-append/v1"


def entry_owner(native, mapping, report, ident, producer):
    (row,) = mapping["originals"]
    (candidate,) = row["candidates"]
    (binding,) = candidate["reference_bindings"]
    (reference_pointer,) = binding["candidate_items"]
    (strain,) = report["strains"]
    (record,) = strain["records"]
    selected = native["selected_native_item"]
    owner = selected["pointer"]
    reference = native["selected_reference"]["value"]
    item_id = reference["@id"]
    doi = reference["doi/url"]
    pmid = reference["pubmed"]
    (source_position, entry_position, result_position) = candidate["position"]
    (producer_match,) = row["producer"]
    require(
        type(row["ordinal"]) is int
        and triple(row) == ident
        and type(native["record_index"]) is int
        and encoded(native["record_index"]) == encoded(mapping["record_index"])
        and type(native["bacdive_id"]) is int
        and encoded(native["bacdive_id"]) == encoded(strain["bacdive_id"])
        and record["record_pointer"] == f"/{native['record_index']}"
        and all(
            type(i) is int and i >= 0 for i in (source_position, entry_position, result_position)
        )
        and row["source_class"] == "unique_entry"
        and candidate["source"] == "entry"
        and owner.startswith(record["record_pointer"] + "/")
        and owner.rsplit("/", 1)[1] == str(entry_position)
        and type(producer_match[0]) is int
        and producer_match[0] > 0
        and digest(producer) == producer_match[1],
        "Reconstructed entry, physical original or producer differs",
    )
    require(
        native["selected_reference"]["pointer"] == reference_pointer
        and re.fullmatch(
            re.escape(record["record_pointer"]) + r"/Reference/[0-9]+", reference_pointer
        )
        and type(item_id) is int
        and encoded(selected["value"]["reference"]) == encoded(item_id)
        and str(item_id) == binding["reference_id"]
        and candidate["doi"] == [doi]
        and type(pmid) is int
        and pmid > 0
        and candidate["pmid"] == [str(pmid)]
        and [
            x
            for x in record["record_internal_field_reference_links"]
            if x["owner_pointer"] == owner
        ]
        == [dict(owner_pointer=owner, ref_pointer=owner + "/@ref", reference_id=str(item_id))]
        and [
            r["pointer"]
            for r in record["doi_related_reference_entries"]
            if r["reference_id"] == str(item_id)
        ]
        == [reference_pointer],
        "Immediate entry reference differs",
    )
    items = mapping["citation_items"]
    matched = sorted(
        (item["role"], pointer, raw, key)
        for item in items.values()
        for pointer, raw, key in item["dois"]
    )
    mentions = list(raw_mentions(report))
    require(
        matched
        == sorted((m["role"], m["pointer"], m["raw_doi"], m["normalized_doi"]) for m in mentions)
        and items[reference_pointer]["role"] == "reference_doi"
        and items[reference_pointer]["dois"] == [[reference_pointer + "/doi~1url", doi, doi]]
        and items[reference_pointer]["pmids"] == {reference_pointer + "/pubmed": [pmid, str(pmid)]}
        and [
            (m["reference_pointer"], m["reference_id"])
            for m in mentions
            if m["pointer"] == reference_pointer + "/doi~1url"
        ]
        == [(reference_pointer, str(item_id))],
        "Numbered reference DOI, PMID or record-wide DOI roles differ",
    )
    (biblio,) = [
        p
        for p, item in items.items()
        if item["role"] == "bibliography_doi"
        and item["dois"] == [[p + "/DOI", doi, doi]]
        and item["pmids"] == {p + "/Pubmed-ID": [str(pmid), str(pmid)]}
    ]
    return dict(
        binding_scope="field_entry",
        field_pointer=owner,
        owner_reference_pointer=owner + "/@ref",
        immediate_reference_item=reference_pointer,
        immediate_reference_id=str(item_id),
        direct_article_dois=[doi],
        immediate_item_pmid=str(pmid),
        separate_bibliography_doi_pointer=biblio + "/DOI",
    )


def check_metadata_only_reading(personal, independent):
    fields = {
        "abstract_characters": "abstract_characters_read",
        "article_pages": "article_pages_read",
        "tables": "tables_read",
        "images_viewed": "image_payloads",
    }
    require(
        personal["publication_content_access"] is False
        and encoded(independent["source_acquisitions"]) == encoded(0)
        and all(
            encoded(personal[key]) == encoded(independent[source]) == encoded(0)
            for key, source in fields.items()
        ),
        "Public assessor reading extent differs",
    )


def entry_evidence(final, report, ident, read):
    case = final["case"]
    source = case["source_owner_public_readback"]
    staged = staged_reader(source, read)
    release_data = staged("release_table", "RELEASE.tsv")
    producer_data = staged("producer_table", "PRODUCER.tsv")
    (release,) = read_tsv(release_data)
    (producer,) = read_tsv(producer_data)
    _, release_line = release_data.splitlines(keepends=True)
    _, producer_line = producer_data.splitlines(keepends=True)
    require(
        release_line == staged("release_line", "RELEASE-ROW.tsv")
        and release["primary_knowledge_source"] == "infores:bacdive"
        and len(producer) == 13
        and all(release[key] == value for key, value in producer.items()),
        "Producer or public release row differs",
    )
    evidence = entry_owner(
        json.loads(staged("native_field", "NATIVE-SOURCE.json")),
        json.loads(staged("field_map", "FIELD-RECONSTRUCTION.json")),
        report,
        ident,
        producer_line,
    )
    (doi,) = evidence["direct_article_dois"]
    article = json.loads(staged("article_identity", "PRIMARY-ABSTRACT-IDENTITY.json"))
    require(
        article["source"] == "MED"
        and article["doi"] == doi
        and article["id"] == evidence["immediate_item_pmid"]
        and release["publications"].split("|")
        == [
            "doi:" + doi,
            "https://bacdive.dsmz.de/strain/" + str(report["strains"][0]["bacdive_id"]),
        ],
        "Release publications or indexed article differs",
    )
    (saved,) = [
        r
        for r in json.loads(read("med_response"))["resultList"]["result"]
        if r["source"] == "MED" and r["id"] == article["id"]
    ]
    abstract = saved["abstractText"]
    require(
        saved["doi"] == doi
        and len(abstract) > 0
        and encoded(len(abstract)) == encoded(article["abstract_characters"]),
        "Retained abstract identity or extent differs",
    )
    extent = source["actual_source_access"]
    check_metadata_only_reading(case["actual_reader_extent"], extent)
    registration = final["source321_registration"]
    supplements = {
        key: value["receipt"]
        for key, value in final.items()
        if re.fullmatch(r"completed[0-9]+_source_owner_addendum", key)
    }
    registered = dict(
        registration_status=registration["status"],
        registrations=registration["items"],
        coordinator_readback=registration["coordinator_readback"],
        earlier_case_supplements=supplements,
    )
    for pair in registration["items"].values():
        for key in ("registration", "owner_readback"):
            receipt = pair[key]
            require(
                encoded(receipt) == encoded(final["public_receipts"][Path(receipt["path"]).name]),
                "Public administrative receipt differs",
            )
    reading = dict(
        m5_assessor=case["actual_reader_extent"],
        m5_independent_source_check=extent,
        m1_retained_abstract=dict(
            pmid=article["id"],
            doi=doi,
            characters=len(abstract),
            sha256=digest(abstract.encode()),
            operator_note_sha256=digest(read("m1_operator_note")),
        ),
    )
    return evidence, registered, reading
