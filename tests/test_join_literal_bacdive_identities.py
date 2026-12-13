"""Synthetic native, MED and provider joins for the literal evidence ledger, 2026-12-13."""

import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import join_literal_bacdive_identities_20261213 as ledger  # noqa: E402
from bacdive_literal_identity_supplement_20261213 import (  # noqa: E402
    PRINTED,
    PRINTED_REDIRECT,
    REDIRECT,
    Supplement,
)

DOI = "10.60712/si-id5.1"
PTR = "/0/Reference/2/doi~1url"
STR = "10.60712/SI-ID5.1"


def write_tsv(path, columns, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def dump(path, value):
    path.write_text(json.dumps(value))
    return ledger.file_hash(path)


def run_fixture(tmp_path, bad=None):
    names = [
        "native",
        "med_positions",
        "med_summary",
        "crossref_positions",
        "crossref_items",
        "crossref_locators",
        "datacite",
        "duplicate",
    ]
    files = {k: tmp_path / k for k in names}
    native = {
        "record_index": 0,
        "bacdive_id": 7,
        "pointer": PTR,
        "role": "reference_doi",
        "reference_id": "18",
        "raw_token": STR,
        "normalized_doi": DOI,
        "start_char": 0,
        "end_char": len(STR),
    }
    pq.write_table(
        pa.Table.from_pylist([native] * (2 if bad == "duplicate_native" else 1)), files["native"]
    )
    row = dict.fromkeys(ledger.MED, "")
    row.update(
        record_index="0",
        bacdive_id="7",
        pointer=PTR,
        role="reference_doi",
        reference_id="18",
        literal_doi=DOI,
        native_title_sha256=ledger.title_hash("record"),
        title_status=ledger.RESIDUAL,
        pmid_status="no_unique_med",
        reciprocal="0",
    )
    write_tsv(files["med_positions"], ledger.MED, [row])
    archive = tmp_path / "med-page"
    sha = dump(archive, {"resultList": {"result": []}})
    dump(
        files["med_summary"],
        {
            "med_zip_sha256": sha,
            "additional_med_sha256": [],
            "position_sha256": ledger.file_hash(files["native"]),
            "literal_doi_keys": 1,
            "literal_positions": 1,
            "roles": {"reference_doi": 1},
        },
    )
    cross = {k: row[k] for k in ledger.COMMON}
    cross.update(
        zip(
            ledger.CROSS,
            (
                "0",
                "0",
                "",
                "0",
                "",
                "no_eligible_exact_response",
                "no_response",
                "ordinary_literal",
            ),
            strict=True,
        )
    )
    if bad == "wrong_cross_role":
        cross["role"] = "bibliography_doi"
    write_tsv(
        files["crossref_positions"],
        ledger.COMMON + ledger.CROSS,
        [] if bad == "missing_residual" else [cross] * (2 if bad == "duplicate_residual" else 1),
    )
    files["crossref_items"].write_text("")
    write_tsv(
        files["crossref_locators"],
        "path digest doi mode item title_index category title_hash proof_path request_evidence".split(),
        [],
    )
    url = "https://straininfo.dsmz.de/strain/5"
    attr = {
        "doi": DOI,
        "url": url,
        "types": {"resourceType": "StrainInfo Data", "resourceTypeGeneral": "Dataset"},
    }
    page_sha = dump(tmp_path / "page-001.json", {"data": [{"id": DOI, "attributes": attr}]})
    dump(
        files["datacite"],
        {
            "registrations": {
                DOI: {
                    "landing_id_matches": True,
                    "resource_type_general": "Dataset",
                    "registered_url": url if bad != "wrong_landing" else url + "1",
                }
            },
            "requested_dois_by_page": {"page-001": [DOI]},
            "page_sha256": {"page-001": page_sha},
            "expected_full_pages": 1,
            "selected": 1,
            "frozen_cohort": 1,
        },
    )
    dump(files["duplicate"], {"source_evidence": []})
    specs = {name: {"path": p.name, "sha256": ledger.file_hash(p)} for name, p in files.items()}
    if bad == "pin":
        specs["crossref_positions"]["sha256"] = "0" * 64
    manifest = tmp_path / "manifest"
    digest = dump(
        manifest, {"files": specs, "med_sources": [{"sha256": sha, "path": archive.name}]}
    )
    out = tmp_path / "out"
    out.mkdir()
    ledger.emit(tmp_path, manifest, digest, out, None)
    return out


def test_full_census_preserves_native_spelling_and_dataset_role(tmp_path):
    out = run_fixture(tmp_path)
    with gzip.open(out / "positions.tsv.gz", "rt") as f:
        (row,) = csv.DictReader(f, delimiter="\t")
    assert row["record_index"] == "0" and row["pointer"] == PTR
    assert row["literal_doi"] == DOI and row["raw_doi"] == STR
    assert (
        row["identity_class"] == "datacite_dataset"
        and row["title_outcome"] == "no_eligible_exact_response"
    )
    assert row["datacite_specific_type"] == "StrainInfo Data" and row["med_sources_json"] == "[]"
    assert row["datacite_locator"].startswith("page-001.json#/data/0@sha256:")
    summary = json.loads((out / "summary.json").read_bytes())
    assert summary["final_keys"] == {"exact_source": 1}


@pytest.mark.parametrize(
    "bad",
    [
        "duplicate_native",
        "duplicate_residual",
        "missing_residual",
        "wrong_cross_role",
        "wrong_landing",
        "pin",
    ],
)
def test_invalid_frozen_joins_fail(tmp_path, bad):
    with pytest.raises(ValueError):
        run_fixture(tmp_path, bad)


def test_two_med_ids_retained_without_preference():
    doi = "10.9/work"
    title = "one equivalent citation"
    h = ledger.title_hash(title)
    records = {(p, h): {"pmid": p, "title": title, "source": p} for p in ("123", "456")}
    evidence = {
        "result": "one_publication_two_indexed_pmids",
        "raw_record_index": 9,
        "bacdive_id": 12,
        "source_items": [{"index": 2, "pmid": "123"}, {"index": 4, "pmid": "456"}],
        "doi": doi,
    }
    row = dict(
        literal_doi=doi,
        bacdive_id="12",
        pointer="/9/External links/literature/2/DOI",
        native_pmid="123",
        med_pmid="",
        med_position="",
        native_title_sha256=h,
        title_status=ledger.DUP,
    )
    assert (
        ledger.med_class(row, records, "base", evidence, "authority")[0] == "one_work_two_med_pmids"
    )
    row["native_pmid"] = "456"
    with pytest.raises(ValueError, match="Two-PMID"):
        ledger.med_class(row, records, "base", evidence, "authority")


def test_crossref_uses_deposited_title_separately_from_native_label():
    record = {"sha256": "1" * 64, "title": "A broader platform", "type": "posted-content"}
    data = dict(
        zip(
            ledger.CROSS,
            (
                "1",
                "1",
                "posted-content",
                "1",
                ledger.title_hash(record["title"]),
                "title_differs",
                "posted-content",
                "ordinary_literal",
            ),
            strict=True,
        )
    )
    data["native_title_sha256"] = ledger.title_hash("Narrow database annotation")
    ledger.check_cross(data, [record])
    data["title_outcome"] = "title_matches"
    with pytest.raises(ValueError, match="status"):
        ledger.check_cross(data, [record])


def historical_supplement(tmp_path, *, same=False, source_changes=None):
    h = hashlib.sha256(b"native title").hexdigest()
    index, ptr = "9", "/9/Reference/7/doi~1url"
    r = dict(
        doi="10.1/printed",
        bacdive_id="12",
        record_index=index,
        pointer=ptr,
        role="reference_doi",
        reference_id="234",
        native_pmid="",
        native_hash=h,
        med_pmid="",
        med_title_sha256="",
        printed_hash=h,
        indexed_doi="10.1/bibliographic",
        indexed_pmid="123",
        indexed_title_hash=h,
        alternate_title_agrees="true",
        resolver_status="301",
        resolver_target="https://doi.org/10.1/other",
        cited_work_matches_target="false",
        status=PRINTED,
    )
    if same:
        r.update(
            status=REDIRECT,
            printed_hash="",
            resolver_target="https://doi.org/10.1/bibliographic",
            cited_work_matches_target="true",
        )
    r.update(source_changes or {})
    k = dict(
        doi=r["doi"],
        role=r["role"],
        reference_id=r["reference_id"],
        med_pmid="",
        status=r["status"],
        native_positions="1",
        distinct_records="1",
        med_title_sha256="",
        printed_title_sha256=r["printed_hash"],
        alternate_indexed_doi=r["indexed_doi"],
        alternate_indexed_pmid="123",
        alternate_title_agrees="true",
    )
    keys, med, pos = (tmp_path / v for v in ("keys", "med", "pos.gz"))
    write_tsv(keys, list(k), [k])
    med.write_text("")
    with gzip.open(pos, "wt") as file:
        writer = csv.DictWriter(file, fieldnames=list(r), delimiter="\t")
        writer.writeheader()
        writer.writerow(r)
    return (
        {"supplement_positions": pos, "supplement_keys": keys, "supplement_med": med},
        {**r, "literal_doi": r["doi"], "native_title_sha256": h},
        (index, ptr),
    )


def test_supplement_preserves_historical_printed_literal_and_conflicting_redirect(tmp_path):
    paths, row, pos = historical_supplement(tmp_path)
    s = Supplement(paths, None, ledger.title_hash)
    extra = s.take(pos, row, "unresolved")
    assert (
        extra[0] == "exact_source"
        and extra[5] == "10.1/bibliographic"
        and extra[10].endswith("/other")
    )
    s.verify()


def publisher_projection(
    tmp_path, changes=None, url="https://journal.example/pdf/10.1/bibliographic"
):
    literal = "10.1/printed"
    header = tmp_path / "header.txt"
    header.write_text(
        "L1@P0: Example Journal (2002), 52, 115–120 DOI: 10.1/printed\nL2@P0: Native title\n"
    )
    record = {
        "schema": "publication-bibliographic-identity/1",
        "identifiers": {
            "doi_on_printed_first_page": literal,
            "indexed_article_doi": "10.1/bibliographic",
            "same_publication": True,
        },
        "publication": {
            "pmid": "123",
            "title": "Native title.",
            "journal": "Example Journal",
            "year": 2002,
            "volume": "52",
            "first_page": "115",
        },
        "evidence": [
            {
                "provider": "Journal",
                "url": url,
                "media_type": "application/pdf",
                "location": "First page, printed 115, journal masthead beside the DOI label; article title immediately below.",
                "mode": "First-page PDF text made available by the web reader. The DOI and title were both visible.",
            }
        ],
    }
    for part, name, value in changes or []:
        section = record[part][0] if part == "evidence" else record[part]
        section[name] = value
    digest = dump(tmp_path / "publication.json", record)
    return {
        literal: {
            "path": "publication.json",
            "sha256": digest,
            "publisher": "Journal",
            "publisher_pdf_url": url,
            "first_page_header": {"path": header.name, "sha256": ledger.file_hash(header)},
        }
    }


def test_same_work_printed_projection_is_additive_and_preserves_locators(tmp_path):
    paths, row, pos = historical_supplement(tmp_path, same=True)
    declarations = publisher_projection(tmp_path)
    proofs = ledger.printed_identities(tmp_path, declarations, ledger.title_hash)
    supplement = Supplement(paths, None, ledger.title_hash, proofs)
    extra = supplement.take(pos, row, "unresolved")
    literal = row["literal_doi"]
    suffix = (
        ";publisher_projection_sha256:"
        + declarations[literal]["sha256"]
        + "#/identifiers/doi_on_printed_first_page"
    )
    assert extra[:2] == ["exact_source", PRINTED_REDIRECT]
    assert extra[4:7] == [row["native_hash"], "10.1/bibliographic", "123"]
    assert extra[9:12] == ["301", "https://doi.org/10.1/bibliographic", "true"]
    assert extra[-1] == f"supplement_keys#{literal};supplement_positions#{pos[1]}{suffix}"
    assert supplement.key_locator(literal) == f"supplement_keys#{literal}{suffix}"
    supplement.verify()
    old = Supplement(paths, None, ledger.title_hash)
    assert old.take(pos, row, "unresolved")[:2] == ["alternate_only", REDIRECT]
    old.verify()


@pytest.mark.parametrize(
    "change",
    [
        ("identifiers", "doi_on_printed_first_page", "10.1/other"),
        ("identifiers", "indexed_article_doi", "10.1/other"),
        ("identifiers", "same_publication", "true"),
        ("publication", "title", "Unrelated article"),
        ("publication", "pmid", "999"),
        ("evidence", "url", "https://unrelated.example/articles/123.pdf"),
        ("evidence", "provider", "Other publisher"),
        ("evidence", "location", ""),
        ("evidence", "media_type", "text/html"),
    ],
)
def test_printed_proof_must_agree_with_native_work_and_first_party_source(tmp_path, change):
    paths, row, pos = historical_supplement(tmp_path, same=True)
    declarations = publisher_projection(tmp_path, [change])
    with pytest.raises(ValueError):
        proofs = ledger.printed_identities(tmp_path, declarations, ledger.title_hash)
        Supplement(paths, None, ledger.title_hash, proofs).take(pos, row, "unresolved")


@pytest.mark.parametrize(
    "changes",
    [
        {"native_pmid": "456"},
        {"resolver_target": "https://doi.org/10.1/other"},
        {"resolver_target": "https://doi.org.example/10.1/bibliographic"},
        {"resolver_status": "200"},
        {"cited_work_matches_target": "false"},
    ],
)
def test_printed_proof_rejects_wrong_redirect_or_native_pmid(tmp_path, changes):
    paths, row, pos = historical_supplement(tmp_path, same=True, source_changes=changes)
    proofs = ledger.printed_identities(tmp_path, publisher_projection(tmp_path), ledger.title_hash)
    with pytest.raises(ValueError):
        Supplement(paths, None, ledger.title_hash, proofs).take(pos, row, "unresolved")


def test_publisher_projection_pin_and_scope(tmp_path):
    declarations = publisher_projection(tmp_path)
    proofs = ledger.printed_identities(tmp_path, declarations, ledger.title_hash)
    with pytest.raises(ValueError, match="retained redirect"):
        Supplement({}, None, ledger.title_hash, proofs)
    assert not Supplement({}, {"10.1/unrelated"}, ledger.title_hash, proofs).printed
    paths, _, _ = historical_supplement(tmp_path)
    with pytest.raises(ValueError, match="original same-work redirect"):
        Supplement(paths, None, ledger.title_hash, proofs)
    (tmp_path / "publication.json").write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        ledger.printed_identities(tmp_path, declarations, ledger.title_hash)


def test_denied_first_page_and_bibliography_only_evidence(tmp_path):
    declarations = publisher_projection(
        tmp_path,
        [
            ("evidence", "mode", "First page inaccessible. DOI taken from bibliography."),
            ("evidence", "location", "Bibliography on last page."),
        ],
    )
    with pytest.raises(ValueError, match="first-party"):
        ledger.printed_identities(tmp_path, declarations, ledger.title_hash)


def test_structured_first_page_observation_uses_the_same_header_check(tmp_path):
    declarations = publisher_projection(tmp_path)
    spec = declarations["10.1/printed"]
    path = tmp_path / spec["path"]
    projection = json.loads(path.read_text())
    observation = projection["evidence"][0]
    del observation["location"], observation["mode"]
    observation.update(page=1, observation="printed_doi_and_title_in_first_page_masthead")
    spec["sha256"] = dump(path, projection)
    assert ledger.printed_identities(tmp_path, declarations, ledger.title_hash)["10.1/printed"]
    observation["mode"] = "Page unavailable."
    spec["sha256"] = dump(path, projection)
    with pytest.raises(ValueError, match="first-party"):
        ledger.printed_identities(tmp_path, declarations, ledger.title_hash)


@pytest.mark.parametrize(
    "url",
    [
        "https://journal.example/articles/10.1/another",
        "https://journal.example/articles/10.1/bibliographic-other",
        "https://journal.example/articles/10.1/another?doi=10.1/bibliographic",
        "https://journal.example/articles/10.1/another/10.1/bibliographic",
    ],
)
def test_publisher_pdf_for_a_different_work_rejected_even_if_both_urls_agree(tmp_path, url):
    with pytest.raises(ValueError, match="first-party"):
        ledger.printed_identities(
            tmp_path, publisher_projection(tmp_path, url=url), ledger.title_hash
        )


def test_case_only_spelling_and_self_redirect_is_one_identifier(tmp_path):
    changes = [("identifiers", "indexed_article_doi", "10.1/PRINTED")]
    with pytest.raises(ValueError, match="first-party"):
        ledger.printed_identities(
            tmp_path,
            publisher_projection(tmp_path, changes, url="https://journal.example/doi/10.1/PRINTED"),
            ledger.title_hash,
        )


@pytest.mark.parametrize(
    "before,after",
    [
        ("10.1/printed", "10.1/printed-other"),
        ("L2@P0", "L2@P1"),
        ("L2@P0", "L8@P0"),
        ("Native title", "Other article"),
        ("Example Journal", "Cited reference"),
    ],
)
def test_authenticated_header_must_contain_own_masthead_and_adjacent_title(tmp_path, before, after):
    declarations = publisher_projection(tmp_path)
    header = tmp_path / "header.txt"
    header.write_text(header.read_text().replace(before, after))
    with pytest.raises(ValueError, match="digest mismatch"):
        ledger.printed_identities(tmp_path, declarations, ledger.title_hash)
    declarations["10.1/printed"]["first_page_header"]["sha256"] = ledger.file_hash(header)
    with pytest.raises(ValueError, match="first-page"):
        ledger.printed_identities(tmp_path, declarations, ledger.title_hash)


def test_one_crossref_item_can_have_two_separate_receipts(tmp_path):
    response = tmp_path / "response.json"
    actual = {"DOI": "10.1/article", "type": "journal-article", "title": ["A title"]}
    digest = dump(
        response,
        {
            "status": 200,
            "body": {"status": "ok", "message-type": "work-list", "message": {"items": [actual]}},
        },
    )
    items = tmp_path / "items.jsonl"
    items.write_text(
        json.dumps(
            {
                "path": response.name,
                "mode": "work-list",
                "item": 0,
                "title_index": 0,
                "doi": "10.1/article",
                "raw_doi": "10.1/article",
                "category": "journal-article",
                "raw_title": "A title",
            }
        )
        + "\n"
    )
    key = {
        "path": response.name,
        "digest": digest,
        "doi": "10.1/article",
        "mode": "work-list",
        "item": "0",
        "title_index": "0",
        "category": "journal-article",
        "title_hash": ledger.title_hash("A title"),
        "proof_path": "self",
        "request_evidence": "exact",
    }
    loc = tmp_path / "loc.tsv"
    write_tsv(loc, list(key), [key, {**key, "proof_path": "separate-retained-proof"}])
    paths = {"crossref_items": items, "crossref_locators": loc}
    values = ledger.crossref_sources(paths, {"10.1/article"}, tmp_path)["10.1/article"]
    assert len(values) == 2
    row = dict(
        zip(
            ledger.CROSS,
            (
                "1",
                "1",
                "journal-article",
                "1",
                ledger.title_hash("A title"),
                "title_matches",
                "journal_article",
                "ordinary_literal",
            ),
            strict=True,
        )
    )
    row["native_title_sha256"] = ledger.title_hash("A title")
    ledger.check_cross(row, values)
    write_tsv(loc, list(key), [key, key])
    with pytest.raises(ValueError, match="repeated"):
        ledger.crossref_sources(paths, {"10.1/article"}, tmp_path)
    for replacement in (
        {"retained": True},
        {
            "status": "ok",
            "message-type": "work-list",
            "message": {"items": [{**actual, "DOI": "10.1/unrelated"}]},
        },
    ):
        write_tsv(loc, list(key), [{**key, "digest": dump(response, replacement)}])
        with pytest.raises(ValueError, match="retained Crossref|Retained Crossref"):
            ledger.crossref_sources(paths, {"10.1/article"}, tmp_path)


def test_retained_crossref_validates_item_title_offset_and_omitted_fields():
    response = {
        "message-type": "work-list",
        "status": "ok",
        "message": {
            "items": [{"DOI": "10.1/other"}, {"DOI": "10.1/Target", "title": ["First", "Second"]}]
        },
    }
    locator = {
        "mode": "work-list",
        "item": "1",
        "title_index": "1",
        "doi": "10.1/target",
        "category": "",
    }
    projected = {"raw_doi": "10.1/Target", "raw_title": "Second"}
    source = ledger.retained_crossref(response)
    ledger.check_crossref_item(source, locator, projected)
    for change in (
        {"mode": "work"},
        {"item": "2"},
        {"item": "-1"},
        {"title_index": "0"},
        {"title_index": "2"},
        {"category": "journal-article"},
    ):
        with pytest.raises(ValueError):
            ledger.check_crossref_item(source, {**locator, **change}, projected)
    source = ledger.retained_crossref(
        {"message-type": "work", "status": "ok", "message": {"DOI": "10.1/Target"}}
    )
    ledger.check_crossref_item(
        source,
        {**locator, "mode": "work", "item": "0", "title_index": "0"},
        {**projected, "raw_title": None},
    )
