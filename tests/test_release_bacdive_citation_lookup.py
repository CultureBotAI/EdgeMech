"""Verify single-ordinal private citation lookup, integrity boundaries and source roles, 2026-12-09."""

import gzip
import importlib
import json
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


@pytest.fixture
def snapshot(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    lookup = importlib.import_module("lookup_release_bacdive_citations_20261209")
    writer = importlib.import_module("catalog_bacdive_dois_20261209")
    catalog, proof = tmp_path / "db", tmp_path / "proof"
    records = [
        {"General": {"BacDive-ID": 12, "doi": "10.1234/data"},
         "Reference": [{"@id": "002", "doi/url": "10.5678/Article"}, {"@id": 2}],
         "index": {"DOI": "10.5678/article"}, "notes": "10.5678/ARTICLE 10.7777/555",
         "field": {"@ref": [2, 2], "text": "never expose this string"}},
        {"General": {"BacDive-ID": 12}},
        {"General": {"BacDive-ID": 23}},
    ]
    with closing(sqlite3.connect(catalog)) as db:
        db.executescript(writer.SCHEMA)
        for i, record in enumerate(records):
            writer.insert_record(db, i, record)
        db.commit()
    monkeypatch.setattr(lookup, "CATALOG", lookup.digest(catalog.read_bytes()))
    malformed = []
    for index, strain, raw, lead in [(1, 12, "10.4321/", "10.4321/elsewhere"),
                                     (2, 23, "10.9876/ 123", "10.9876/other")]:
        ref = "/2/Reference/1" if index == 2 else None
        pointer = ref + "/doi~1url" if ref else "/1/External links/literature/0/DOI"
        anchors = [dict(owner_pointer=f"/2/field/{i}", ref_pointer=f"/2/field/{i}/@ref", raw_reference_id=9)
                   for i in range(4)]
        malformed.append(dict(record_index=index, bacdive_id=strain, pointer=pointer,
                              role="reference_doi" if ref else "bibliography_doi", start_char=0, raw_value=raw,
                              disposition="suffix_starts_with_delimiter" if ref else "empty_suffix",
                              source_pmid=str(200 + index), source_reference_id="9" if ref else None,
                              source_reference_pointer=ref, same_id_reference_pointers=[ref] if ref else [],
                              field_reference_links=anchors if ref else [], attributed_doi=lead,
                              attribution_url=f"https://example.org/publication/{index}",
                              attribution_status="external_bibliographic_lead"))
    proof.write_text(json.dumps(dict(verification="passed", phase="full", catalog_sha256=lookup.CATALOG,
                                     raw_sha256=lookup.RAW, malformed_doi_fields=malformed)))
    monkeypatch.setattr(lookup, "CATALOG_READBACK", lookup.digest(proof.read_bytes()))
    endpoint, pub = "kgmicrobe.strain:bacdive_", "https://bacdive.dsmz.de/strain/"
    rows = [
        (endpoint + "12", endpoint + "23", "|".join([pub + "12", " " + pub + "12 ", pub + "98"])),
        ("example:A", "example:B", "unrelated|bacdive private unmatched text"),
        ("example:C", endpoint + "99", pub + "9223372036854775808"),
        (endpoint + "23", "example:D", ""),
    ]
    objects = []
    for ordinal, fields in enumerate(rows, 1):
        raw = ("\t".join(fields) + "\n").encode()
        sha = lookup.digest(raw)
        oid = lookup.occurrence_id(manifest_sha256=lookup.RELEASE, member="merged-kg_edges.tsv",
                                   member_sha256=lookup.MEMBER, row_number=ordinal, row_sha256=sha)
        objects.append(dict(row_number=ordinal, occurrence_id=oid, row_sha256=sha, source_row=raw))
    parquet = tmp_path / "census.parquet"
    pq.write_table(pa.Table.from_pylist(objects), parquet)
    part = dict(first_row=1, last_row=len(rows), rows=len(rows), path=parquet.name,
                sha256=lookup.digest(parquet.read_bytes()))
    census = tmp_path / "census-manifest.json"
    census.write_text(json.dumps(dict(source=dict(manifest_sha256=lookup.RELEASE,
                                                 edge_member_sha256=lookup.MEMBER,
                                                 header=["subject", "object", "publications"]),
                                      partitions=[part])))
    monkeypatch.setattr(lookup, "CENSUS", lookup.digest(census.read_bytes()))
    bits = bytes([0b1101])
    bitmap = tmp_path / "bits"
    bitmap.write_bytes(zlib.compress(bits))
    scope = tmp_path / "selected-scope-manifest.json"
    scope.write_text(json.dumps(dict(phase="full", rule=lookup.RULE, release_manifest_sha256=lookup.RELEASE,
                                     edge_member_sha256=lookup.MEMBER, partitions=[dict(
                                         first=1, last=len(rows), index=0, file=bitmap.name,
                                         sha256=lookup.digest(bitmap.read_bytes()), bitmap_sha256=lookup.digest(bits))])))
    monkeypatch.setattr(lookup, "SCOPE", lookup.digest(scope.read_bytes()))
    return lookup, (tmp_path, tmp_path, catalog, proof), [entry["occurrence_id"] for entry in objects]


@pytest.mark.parametrize("compressed", [True, False])
def test_v10_items_use_record_pointer_native_roles_and_eligibility(snapshot, monkeypatch, tmp_path, compressed):
    lookup, inputs, ids = snapshot
    table = tmp_path / "positions.tsv.gz"
    header = "bacdive_id\titem_pointer\troute\tnative_pmid_fields\tattributed_pmid\tdoi\treference_id\n"
    rows = [
        '12\t/0/External links/literature/1\trecord_pmid_only_bibliography\t{"Pubmed-ID":31}\t31\t10.1234/first\t',
        '12\t/1/External links/literature\trecord_pmid_only_bibliography\t{"pubmed":"32"}\t\t\t',
        '12\t/1/Reference/0\trecord_numbered_title\t\t33\t10.1234/title\t35',
        '23\t/2/Reference/0\treference_doi\t\t\t10.1234/literal\t36',
    ]
    source = (header + "\n".join(rows) + "\n").encode()
    table.write_bytes(gzip.compress(source) if compressed else source)
    source_sha = lookup.digest(table.read_bytes())
    monkeypatch.setattr(lookup, "V10_ITEM_SHA256" if compressed else "V10_PORTABLE_SHA256", source_sha)
    with lookup.open_lookup(*inputs) as base, lookup.open_lookup(*inputs, v10_items=table) as reader:
        report = reader.lookup(1, ids[0])
        assert report["v10_item_index_sha256"] == source_sha
        first, second = report["strains"][0]["records"]
        assert len(first["v10_citation_items"]) == 1
        assert first["v10_citation_items"][0]["native_pmid_fields"] == {"Pubmed-ID": 31}
        unresolved, title = second["v10_citation_items"]
        assert unresolved["attributed_doi"] is None and unresolved["native_pmid_fields"] == {"pubmed": "32"}
        assert title["attributed_pmid"] == "33" and title["reference_id"] == "35" and not title["native_pmid_fields"]
        assert report["strains"][1]["records"][0]["v10_citation_items"] == []
        assert report["strains"][2]["records"] == []
        original = base.lookup(1)
        for strain in report["strains"]:
            for record in strain["records"]:
                record.pop("v10_citation_items")
        report.pop("v10_item_index_sha256")
        assert report == original
        first_lookup = reader.lookup(1)
        first_lookup["strains"][0]["records"][0]["v10_citation_items"][0]["native_pmid_fields"].clear()
        assert reader.lookup(1)["strains"][0]["records"][0]["v10_citation_items"][0]["native_pmid_fields"]
    bitmap = tmp_path / "bits"
    bitmap.write_bytes(zlib.compress(bytes([0b1100])))
    manifest = tmp_path / "selected-scope-manifest.json"
    scope = json.loads(manifest.read_bytes())
    scope["partitions"][0].update(sha256=lookup.digest(bitmap.read_bytes()), bitmap_sha256=lookup.digest(bytes([0b1100])))
    manifest.write_text(json.dumps(scope))
    monkeypatch.setattr(lookup, "SCOPE", lookup.digest(manifest.read_bytes()))
    with lookup.open_lookup(*inputs, v10_items=table) as reader:
        excluded = reader.lookup(1, ids[0])
        assert excluded["scope_disposition"] == "excluded_ontology_tuple"
        assert "v10_citation_items" not in excluded["strains"][0]["records"][0]
    table.write_bytes(table.read_bytes() + b"X")
    with pytest.raises(ValueError, match="Unexpected SHA-256"), lookup.open_lookup(*inputs, v10_items=table):
        pass


def test_multiple_locators_raw_records_and_ambiguous_references(snapshot):
    lookup, inputs, ids = snapshot
    with lookup.open_lookup(*inputs) as reader:
        report = reader.lookup(1, ids[0])
        assert reader.lookup(1) == report
        assert reader.lookup(4)["record_resolution"] == "all_ids_have_raw_records"
    assert (report["scope_disposition"], report["record_resolution"], report["scientific_review_credit"]) == (
        "eligible", "mixed_found_and_missing_ids", 0)
    assert [(p["release_field"], p["token_index"], p["bacdive_id"]) for p in report["release_locators"]] == [
        ("subject", 0, 12), ("object", 0, 23), ("publications", 0, 12), ("publications", 1, 12),
        ("publications", 2, 98)]
    first, second, missing = report["strains"]
    assert [first["resolution"], second["resolution"], missing["resolution"]] == [
        "multiple_raw_records", "unique_raw_record", "missing_raw_record"]
    a, b = first["records"]
    c, = second["records"]
    assert [a["record_pointer"], b["record_pointer"], c["record_pointer"]] == ["/0", "/1", "/2"]
    observations = a["doi_occurrences"]
    assert sorted(row["role"] for row in observations) == [
        "bibliography_doi", "record_doi", "reference_doi", "text_candidate", "text_candidate"]
    untyped = [x for x in observations if x["role"] == "text_candidate"]
    assert untyped[0]["also_in_typed_doi_field"] and untyped[0]["raw_doi"] == "10.5678/ARTICLE"
    assert not untyped[1]["also_in_typed_doi_field"] and "raw_doi" not in untyped[1]
    assert [e["contains_literal_doi"] for e in a["doi_related_reference_entries"]] == [True, False]
    assert [link["reference_id"] for link in a["record_internal_field_reference_links"]] == ["2", "2"]
    assert all(word not in json.dumps(report) for word in ("never expose", "10.7777/555"))
    assert a["malformed_source_doi_leads"] == []
    for record, raw, lead in [(b, "10.4321/", "10.4321/elsewhere"), (c, "10.9876/ 123", "10.9876/other")]:
        exc, = record["malformed_source_doi_leads"]
        assert (exc["raw_value"], exc["attributed_doi"], exc["attribution_status"]) == (
            raw, lead, "external_bibliographic_lead")
        assert record["doi_occurrences"] == []


def test_malformed_frozen_attribution_shapes_and_independent_call_results(snapshot):
    lookup, inputs, _ = snapshot
    with lookup.open_lookup(*inputs) as reader:
        result = reader.lookup(1)
        expected = json.dumps(result, sort_keys=True)
        first, second = (s["records"][-1]["malformed_source_doi_leads"][0] for s in result["strains"][:2])
        assert (first["role"], first["source_pmid"], first["source_reference_id"], first["source_reference_pointer"],
                first["same_id_reference_pointers"], first["field_reference_links"]) == (
                    "bibliography_doi", "201", None, None, [], [])
        assert (second["role"], second["source_pmid"], second["source_reference_id"],
                second["source_reference_pointer"], second["same_id_reference_pointers"]) == (
                    "reference_doi", "202", "9", "/2/Reference/1", ["/2/Reference/1"])
        assert second["field_reference_links"] == [
            dict(owner_pointer=f"/2/field/{i}", ref_pointer=f"/2/field/{i}/@ref", raw_reference_id=9)
            for i in range(4)]
        assert (first["pointer"], first["disposition"], first["attribution_url"]) == (
            "/1/External links/literature/0/DOI", "empty_suffix", "https://example.org/publication/1")
        assert (second["pointer"], second["disposition"], second["attribution_url"]) == (
            "/2/Reference/1/doi~1url", "suffix_starts_with_delimiter", "https://example.org/publication/2")
        assert result["scientific_review_credit"] == 0
        first["attributed_doi"] = "10.0000/changed"
        second["field_reference_links"][0]["ref_pointer"] = "/changed"
        second["same_id_reference_pointers"].clear()
        assert json.dumps(reader.lookup(1), sort_keys=True) == expected


def test_absent_locators_missing_ids_scope_and_id_guard(snapshot):
    lookup, inputs, ids = snapshot
    with lookup.open_lookup(*inputs) as reader:
        excluded = reader.lookup(2, ids[1])
        assert excluded["record_resolution"] == "no_explicit_locator"
        assert excluded["scope_disposition"] == "excluded_ontology_tuple"
        assert excluded["strains"] == []
        assert excluded["unresolved_release_inputs"] == [
            dict(release_field="publications", token_index=1, disposition="unrecognized_bacdive_locator")]
        assert "private unmatched text" not in json.dumps(excluded)
        absent = reader.lookup(3)
        assert absent["record_resolution"] == "no_raw_record"
        assert absent["unresolved_release_inputs"][0]["release_field"] == "publications"
        assert absent["strains"] == [dict(bacdive_id=99, resolution="missing_raw_record", records=[])]
        for n in (0, -1, 5, True):
            with pytest.raises(ValueError, match="One-based"):
                reader.lookup(n)
        with pytest.raises(ValueError, match="binding mismatch"):
            reader.lookup(1, ids[1])


@pytest.mark.parametrize("filename", ["db", "proof", "census-manifest.json", "selected-scope-manifest.json",
                                      "census.parquet", "bits"])
def test_reject_modified_input_even_with_same_path(snapshot, filename):
    lookup, inputs, _ = snapshot
    path = inputs[0] / filename
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Unexpected SHA-256"), lookup.open_lookup(*inputs) as reader:
        reader.lookup(1)


def test_positive_replay_guards_identity_each_source_pin_and_exact_locator_multiset(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    verifier = importlib.import_module("verify_taxonomic_lookup_canary_20261209")
    subj = dict(release_field="subject", token_index=0, bacdive_id=140893)
    pub = dict(release_field="publications", token_index=0, bacdive_id=140893)
    control = dict(**verifier.PROVENANCE, ordinal=4_421_370, occurrence_id=verifier.EXPECTED_ID,
                   scope_disposition="eligible", record_resolution="all_ids_have_raw_records", scientific_review_credit=0,
                   evidence_extent="record_level_citation_leads", release_locators=[pub, subj],
                   unresolved_release_inputs=[], strains=[dict(bacdive_id=140893)])
    verifier.verify_identity(control)
    for name in verifier.PROVENANCE:
        with pytest.raises(ValueError, match="positive lookup selection"):
            verifier.verify_identity({**control, name: "0" * 64})
    for locators in ([subj], [subj, pub, pub], [subj, subj], [subj, {**pub, "token_index": 1}],
                     [pub, {**subj, "bacdive_id": 12}], [subj, {**pub, "token_index": False}]):
        with pytest.raises(ValueError, match="positive lookup selection"):
            verifier.verify_identity({**control, "release_locators": locators})
