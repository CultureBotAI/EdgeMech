"""Bounded indexed accession coverage contrasts, issues321/228, 2026-12-09."""

import importlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return (importlib.import_module("measure_release_accession_coverage_20261209"),
            importlib.import_module("catalog_bacdive_dois_20261209"))


def record(strain, field, *, reference=9, doi=True, pmid="123"):
    return {"General": {"BacDive-ID": strain, "doi": "10.1234/version"},
            "External links": {"culture collection no.": field, "@ref": reference,
                               "private unrelated field": "must not persist"},
            "Reference": [{"@id": 9, **({"doi/url": "10.1234/paper"} if doi else {}),
                           **({"pubmed": pmid} if pmid is not None else {}),
                           "title": "unrelated full title"}]}


def route(modules, records, accession="KACC 16954", direct=()):
    module, catalog = modules
    with closing(sqlite3.connect(":memory:")) as db, closing(sqlite3.connect(":memory:")) as idx:
        db.executescript(catalog.SCHEMA)
        for i, rec in enumerate(records):
            catalog.insert_record(db, i, rec)
        module.populate(idx, enumerate(records))
        selected = module.indexed_records(idx, accession)
        return module.accession_route(db, selected, {}, accession, ["subject"], direct)


def test_index_reuses_exact_field_reference_route_without_prose(modules):
    module, _ = modules
    original = record(140893, "ABC 2, KACC 16954")
    projection = module.project_record(original)
    assert projection["External links"] == {"culture collection no.": "ABC 2, KACC 16954", "@ref": 9}
    assert projection["Reference"] == [{"@id": 9, "pubmed": "123"}]
    result = route(modules, [original])
    assert result["resolution"] == "unique_exact_accession"
    entry = result["candidate_records"][0]["matched_collection_fields"][0]
    assert entry["token_matches"] == [{"token_index": 1, "character_span": [7, 17]}]
    assert entry["field_owner_references"][0]["reference_candidates"][0]["pmid"] == "123"


@pytest.mark.parametrize(("values", "status"), [
    (["KACC 169540"], "unmatched"),
    (["kacc 16954"], "unmatched"),
    (["KACC 016954"], "unmatched"),
    (["KACC 16954", "KACC 16954"], "ambiguous_raw_records"),
    (["KACC 16954", '"KACC:16954"'], "ambiguous_producer_encoding"),
    (["(KACC 16954)"], "producer_encoding_only"),
])
def test_index_preserves_missed_ambiguous_and_both_normalization_steps(modules, values, status):
    result = route(modules, [record(i + 1, value) for i, value in enumerate(values)])
    assert result["resolution"] == status
    assert result["selected_record_pointer"] is None


def test_duplicate_id_without_matching_collection_is_still_ambiguous(modules):
    assert route(modules, [record(1, "KACC 16954"), record(1, "ABC 2")])["resolution"] == "ambiguous_raw_records"


def test_array_positions_and_raw_reference_id_type_are_preserved(modules):
    source = record(1, "unused")
    source["External links"] = [None, {"culture collection no.": "KACC 16954", "@ref": "009"}]
    source["Reference"] = [False, {"@id": 9, "pubmed": 123, "doi/url": "10.1234/paper"}]
    result = route(modules, [source])
    field = result["candidate_records"][0]["matched_collection_fields"][0]
    assert field["collection_field_pointer"] == "/0/External links/1/culture collection no."
    link = field["field_owner_references"][0]
    assert link["raw_reference_id"] == "009"
    assert link["reference_candidates"][0]["reference_pointer"] == "/0/Reference/1"


def test_opposite_and_publication_locators_do_not_hide_accession_route(modules):
    direct = [{"release_field": "object", "token_index": 0, "bacdive_id": 11},
              {"release_field": "publications", "token_index": 2, "bacdive_id": 12}]
    result = route(modules, [record(1, "KACC 16954")], direct=direct)
    assert result["resolution"] == "unique_exact_accession"
    assert [o["role_relative_to_accession"] for o in result["explicit_locator_overlap"]] == [
        "opposite_endpoint", "publication_source"]


def test_reference_ambiguity_unresolved_and_record_version_are_not_field_papers(modules):
    module, _ = modules
    source = record(1, "KACC 16954", reference=77, doi=False, pmid=None)
    flags = module.route_flags(route(modules, [source]))
    assert flags["unresolved_field_reference"] and not flags["field_linked_publication"]
    assert not flags["record_context_bibliography"]
    source["External links"]["@ref"] = 9
    source["Reference"].append({"@id": "009", "doi/url": "10.1234/other"})
    flags = module.route_flags(route(modules, [source]))
    assert flags["ambiguous_field_reference"] and not flags["field_linked_publication"]


def test_index_reopen_pins_source_and_is_query_only(modules, tmp_path):
    module, _ = modules
    with closing(sqlite3.connect(":memory:")) as db:
        module.populate(db, enumerate([record(1, "KACC 16954")]))
        data = db.serialize()
    target = tmp_path / "index.sqlite"
    target.write_bytes(data)
    with module.open_index(target, module.sha(data)) as db:
        assert module.indexed_records(db, "KACC 16954")[0][0] == 0
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            db.execute("DELETE FROM tokens")
    with pytest.raises(ValueError, match="SHA"):
        with module.open_index(target, "0" * 64):
            pass
    with closing(sqlite3.connect(target)) as db:
        db.execute("UPDATE metadata SET value=? WHERE key='raw_sha256'", ("0" * 64,))
        db.commit()
    with pytest.raises(ValueError, match="binding"):
        with module.open_index(target, module.sha(target.read_bytes())):
            pass


def test_build_does_not_replace_existing_output(modules, tmp_path):
    module, _ = modules
    output = tmp_path / "original.sqlite"
    output.write_bytes(b"keep")
    with pytest.raises(ValueError, match="exists"):
        module.build(tmp_path / "not-read", output)
    assert output.read_bytes() == b"keep"


@pytest.mark.parametrize("changed", [None, "mode", "index_sha256", "raw_sha256", "source_producer_sha256", "verifier_sha256"])
def test_partition_requires_applicable_independent_readback_before_input_use(modules, tmp_path, changed):
    module, _ = modules
    report = {"verification": "passed", "mode": "index", "index_sha256": "a" * 64,
              "raw_sha256": module.RAW, "source_producer_sha256": module.sha(Path(module.__file__).read_bytes()),
              "verifier_sha256": module.sha(Path(module.__file__).with_name(
                  "verify_release_accession_coverage_20261209.py").read_bytes())}
    if changed:
        report[changed] = "wrong"
    data = module.encoded(report)
    path = tmp_path / "readback.json"
    path.write_bytes(data)
    if changed:
        with pytest.raises(ValueError, match="Independent index readback"):
            module.applicable_readback(path, module.sha(data), "a" * 64)
    else:
        module.applicable_readback(path, module.sha(data), "a" * 64)


def test_partition_counts_distinct_occurrences_and_retains_overlap(modules, monkeypatch):
    module, catalog = modules
    with closing(sqlite3.connect(":memory:")) as db, closing(sqlite3.connect(":memory:")) as idx:
        source = record(1, "KACC 16954")
        db.executescript(catalog.SCHEMA)
        catalog.insert_record(db, 0, source)
        module.populate(idx, enumerate([source]))
        rows = [dict(row_number=i, occurrence_id=f"id{i}", source_row=raw) for i, raw in enumerate([
            b"kgmicrobe.strain:KACC-16954\tkgmicrobe.strain:KACC-16954\n",
            b"kgmicrobe.strain:KACC-16954\tNCBITaxon:2\n",
            b"kgmicrobe.strain:KACC-16954\tNCBITaxon:2\n",
            b"kgmicrobe.strain:KACC-99999\tNCBITaxon:2\n",
            b"kgmicrobe.strain:bad-token\tNCBITaxon:2\n",
        ], 1)]
        explicit = {"release_field": "publications", "token_index": 0, "bacdive_id": 12}
        def lookup(ordinal, _):
            return {"scope_disposition": "excluded_ontology_tuple" if ordinal == 3 else "eligible",
                    "release_locators": [explicit] if ordinal == 2 else [], "occurrence_id": f"id{ordinal}",
                    "row_sha256": "a" * 64, "unresolved_release_inputs": []}
        reader = SimpleNamespace(db=db, malformed={}, lookup=lookup,
            census={"source": {"header": ["subject", "object"]},
                    "partitions": [{"first_row": 1, "last_row": 5, "sha256": "b" * 64}]},
            shard=lambda _: (SimpleNamespace(to_pylist=lambda: rows), b""))
        report = module.measure(reader, idx, 0)
        monkeypatch.setattr(module, "MAX_REPORT_BYTES", 1)
        with pytest.raises(ValueError, match="bounded report budget"):
            module.measure(reader, idx, 0)
    assert report["counts"]["additional_distinct_bibliographic_occurrences"] == 1
    assert report["counts"]["bibliographic_occurrences_with_explicit_overlap"] == 1
    assert report["counts"]["excluded_occurrences"] == 1
    assert report["counts"]["eligible_with_unsupported_strain_endpoint"] == 1
    assert report["route_counts"] == {"unique_exact_accession": 2, "unmatched": 1}
    assert report["bibliographic_provenance"][0]["accession_routes"][0]["endpoint_roles"] == ["subject", "object"]
    assert report["scientific_review_credit"] == report["production_credit"] == 0
    assert json.loads(module.encoded(report)) == report
