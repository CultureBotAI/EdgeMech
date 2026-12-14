"""End-to-end synthetic tests for the dated, path-portable signed DOI reporting SQL."""

import csv
import hashlib
import importlib.util
import json
from pathlib import Path

import duckdb
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/run_signed_field_doi_sql.py"
SPEC = importlib.util.spec_from_file_location("signed_doi_reports", SCRIPT)
REPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REPORT)
COHORTS = ("eligible", "mixed", "public_m5", "registered_m5")


def write_tsv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream, delimiter="\t", lineterminator="\n").writerows(rows)


def write_manifest(path, files):
    path.write_text(
        json.dumps(
            {
                key: {
                    "path": str(file.relative_to(path.parent)),
                    "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                }
                for key, file in files.items()
            }
        ),
        encoding="utf-8",
    )


def test_oxygen_availability_keeps_aliases_catalog_only_and_missing_dois_separate(tmp_path):
    keys = tmp_path / "native.txt"
    keys.write_text("a\nb\n", encoding="utf-8")
    aliases = tmp_path / "aliases.tsv"
    write_tsv(aliases, [("literal_key", "acquisition_work"), ("a", "b")])

    def original(n, dois):
        reference = {"native_ref": n, "numbered_items": [{"typed_dois": dois}]}
        return {
            "ordinal": n,
            "occurrence_id": f"occ{n}",
            "row_sha256": f"row{n}",
            "route": "structured",
            "candidate_dois": dois,
            "raw_records": [{"positions": [{"route": "structured", "references": [reference]}]}],
        }

    source_rows = [original(1, ["a"]), original(2, [])]
    sources = tmp_path / "source.json"
    sources.write_text(json.dumps({"rows": source_rows}))
    classified = tmp_path / "classified.json"
    classified.write_text(
        json.dumps(
            {
                "rows": [
                    {
                        **row,
                        "status": "same_doi_on_all_references"
                        if row["candidate_dois"]
                        else "no_typed_doi",
                    }
                    for row in source_rows
                ]
            }
        )
    )
    pairs = tmp_path / "pairs.tsv"
    header = ["ordinal", "occurrence_id", "row_sha256", "route", "reference_status", "doi"]
    pair = [1, "occ1", "row1", "structured", "same_doi_on_all_references", "a"]
    write_tsv(pairs, [header, pair])
    files = {
        "source_evidence": sources,
        "classified": classified,
        "candidate_pairs": pairs,
        "native_keys": keys,
        "aliases": aliases,
    }
    for name, host, state in [
        ("m_one", "m1", "verified_local_bytes"),
        ("m_five", "m5", "catalog_only"),
    ]:
        host_file = tmp_path / f"{host}.json"
        host_file.write_text(
            json.dumps(
                {
                    "host": host,
                    "only_doi": None,
                    "started": "2026-12-13T00:00:00Z",
                    "finished": "2026-12-13T00:01:00Z",
                    "selected_roster_keys": 2,
                    "roster_sha256": hashlib.sha256(keys.read_bytes()).hexdigest(),
                    "objects": [
                        {
                            "matching_dois": ["b"],
                            "kind": "pdf",
                            "state": state,
                            "object_sha256": "1" * 64,
                        }
                    ],
                }
            )
        )
        files[name] = host_file
    manifest = tmp_path / "pins.json"
    write_manifest(manifest, files)
    output = tmp_path / "result"
    REPORT.run("oxygen-holdings", manifest, output)
    first, second = read_tsv(output / "source-availability.tsv")
    assert (
        first["literal_doi"],
        first["indexed_work"],
        first["m1_bodies"],
        first["m5_bodies"],
    ) == ("a", "b", "1", "0")
    assert (second["occurrence_id"], second["literal_doi"], second["status"]) == (
        "occ2",
        "",
        "no_typed_doi",
    )
    pair[1] = "different"
    write_tsv(pairs, [header, pair])
    write_manifest(manifest, files)
    with pytest.raises(duckdb.InvalidInputException, match="Physical and classified"):
        REPORT.run("oxygen-holdings", manifest, tmp_path / "wrong")
    assert not (tmp_path / "wrong").exists()

    write_tsv(pairs, [header, [1, "occ1", *pair[2:]]])
    source_rows[0]["raw_records"][0]["positions"][0]["references"].append(
        {"native_ref": 3, "numbered_items": [{"typed_dois": []}]}
    )
    sources.write_text(json.dumps({"rows": source_rows}))
    write_manifest(manifest, files)
    with pytest.raises(duckdb.InvalidInputException, match="Native reference positions"):
        REPORT.run("oxygen-holdings", manifest, tmp_path / "overstated-agreement")

    source_rows[0]["raw_records"][0]["positions"][0]["references"].pop()
    sources.write_text(json.dumps({"rows": source_rows}))
    keys.write_text("a\nb\nb\n", encoding="utf-8")
    write_manifest(manifest, files)
    with pytest.raises(duckdb.InvalidInputException, match="nonempty and unique"):
        REPORT.run("oxygen-holdings", manifest, tmp_path / "repeated-native-key")


def read_tsv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


@pytest.fixture
def source_inputs(tmp_path):
    parent_cols = ["doi"]
    for cohort in COHORTS:
        parent_cols.extend(
            [
                f"signed_union_with_ketogluconates_{cohort}",
                f"union_with_ketogluconates_and_li_source_candidates_{cohort}",
            ]
        )
    tables = {
        "signed_roster": [parent_cols, ["z", 1, 2, 0, 0, 0, 0, 0, 0], ["a", *([0] * 8)]],
        "product_pairs": [
            [
                "ordinal",
                "occurrence_id",
                "row_sha256",
                "doi",
                "prior_signed_layers",
                "prior_li_role",
                "outside_signed",
                "outside_signed_and_li",
                "mixed",
                "public_m5",
                "registered_m5",
            ],
            [1, "occ1", "digest1", "z", "", "candidate", 1, 0, 0, 0, 0],
            [2, "occ2", "digest2", "a", "", "", 1, 1, 1, 1, 0],
        ],
        "source_identities": [[1, "occ1", "digest1", "z"], [2, "occ2", "digest2", "a"]],
        "memberships": [
            ["o", "occ", "h", "public_m5", "registered_m5"],
            [2, "occ2", "digest2", 1, 0],
        ],
        "independent_work_totals": [
            [
                "doi",
                "structured_pairs",
                "outstanding_additional",
                "documented",
                "public_m5",
                "registered_m5",
            ],
            ["z", 1, 1, 0, 0, 0],
            ["a", 1, 1, 1, 1, 0],
        ],
        "source_candidates": [
            ["ordinal", "occurrence_id", "row_sha256", "doi"],
            [1, "occ1", "digest1", "z"],
        ],
    }
    files = {}
    for key, rows in tables.items():
        files[key] = tmp_path / f"file's {key}.tsv"
        write_tsv(files[key], rows)
    return files


def test_append_and_independent_verify(tmp_path, source_inputs):
    manifest = tmp_path / "inputs.json"
    write_manifest(manifest, source_inputs)
    selected = tmp_path / "pilot"
    REPORT.main(["append", "--manifest", str(manifest), "--out", str(selected), "--work", "z"])
    (selected_row,) = read_tsv(selected / "by-doi.tsv")
    assert selected_row["structured_product_additional_to_signed_eligible"] == "1"
    assert selected_row["structured_product_additional_to_signed_and_li_candidates_eligible"] == "0"

    output = tmp_path / "full"
    REPORT.run("append", manifest, output)
    first, second = read_tsv(output / "by-doi.tsv")
    assert first == selected_row
    assert second["doi"] == "a"
    assert second["structured_product_additional_to_signed_public_m5"] == "1"
    assert second["structured_product_additional_to_signed_registered_m5"] == "0"

    source_inputs["extended_roster"] = output / "by-doi.tsv"
    # Bind the nested result by path relative to the manifest.
    copied = tmp_path / "check-roster.tsv"
    copied.write_bytes(source_inputs["extended_roster"].read_bytes())
    source_inputs["extended_roster"] = copied
    write_manifest(manifest, source_inputs)
    REPORT.run("verify", manifest, tmp_path / "checked")
    (row,) = read_tsv(tmp_path / "checked/verification.tsv")
    assert (row["new_cells_verified"], row["unequal_cells"]) == ("40", "0")


def test_refuses_changed_input_and_unpublished_partial_output(tmp_path, source_inputs):
    manifest = tmp_path / "inputs.json"
    write_manifest(manifest, source_inputs)
    with pytest.raises(duckdb.Error, match="pilot DOI absent"):
        REPORT.run("append", manifest, tmp_path / "absent", "unknown")
    assert not (tmp_path / "absent").exists()
    source_inputs["source_identities"].write_text("3\twrong\tidentity\tz\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        REPORT.run("append", manifest, tmp_path / "mismatch")
    write_manifest(manifest, source_inputs)
    with pytest.raises(duckdb.Error, match="identity reconciliation"):
        REPORT.run("append", manifest, tmp_path / "inconsistent")
    assert not (tmp_path / "inconsistent").exists()


@pytest.fixture
def gap_inputs(tmp_path):
    db_path = tmp_path / "base.duckdb"
    with duckdb.connect(str(db_path)) as db:
        db.execute("CREATE TABLE pairs (n BIGINT,sha VARCHAR,doi VARCHAR,src VARCHAR)")
        db.execute("INSERT INTO pairs VALUES (1,'h1','early','base'),(2,'h2','final','base')")
    reading_cols = ["indexed_work"]
    for cohort in ("mixed", "public_m5", "registered_m5"):
        for status in ("strict", "partial"):
            reading_cols += [
                f"{cohort}_{status}_{metric}"
                for metric in ("pairs", "complete_abstract", "selected_body", "either")
            ]
    tables = {
        "aliases": [["literal_key", "acquisition_work"], ["early", "final"]],
        "signed_roster": [
            ["doi", *[f"signed_union_with_ketogluconates_{k}" for k in COHORTS]],
            ["early", 1, 0, 0, 0],
            ["final", 1, 0, 0, 0],
        ],
        "three_products": [["n", "sha", "literal_doi"]],
        "pigment": [["ordinal", "release_sha256", "field_paper_doi"]],
        "ketogluconates": [["ordinal", "row_sha256", "qualified_literal_doi"]],
        "read_pairs": [
            [
                "ordinal",
                "row_sha256",
                "field_doi",
                "indexed_work",
                "strict",
                "public_m5",
                "registered_m5",
                "selected_body",
                "complete_abstract",
            ]
        ],
        "memberships": [["o", "occ", "h", "public_m5", "registered_m5"]],
        "read_works": [reading_cols],
        "holdings": [
            ["host", "doi", "kind", "state", "record_sha256", "object_sha256"],
            ["m5", "final", "pdf", "verified_local_bytes", "record", "object"],
        ],
        "native_keys": [["early"], ["final"]],
    }
    files = {"base_database": db_path}
    for key, rows in tables.items():
        files[key] = tmp_path / f"{key}.tsv"
        write_tsv(files[key], rows)
    manifest = tmp_path / "inputs.json"
    write_manifest(manifest, files)
    return manifest, files, tables


def test_gap_alias_folding_and_duplicate_physical_article(tmp_path, gap_inputs):
    manifest, files, tables = gap_inputs
    db_path = files["base_database"]
    reading_cols = tables["read_works"][0]
    REPORT.run("gap", manifest, tmp_path / "gap", "final")
    early, final = read_tsv(tmp_path / "gap/lookup.tsv")
    assert early["article_eligible_pairs"] == final["article_eligible_pairs"] == "2"
    assert (early["literal_m5_body_objects"], early["article_m5_body_objects"]) == ("0", "1")
    assert final["article_strict_public_read_selected_body"] == "0"

    with duckdb.connect(str(db_path)) as db:
        db.execute("UPDATE pairs SET n=1,sha='h1' WHERE doi='final'")
    write_manifest(manifest, files)
    with pytest.raises(duckdb.Error, match="physical article uniqueness"):
        REPORT.run("gap", manifest, tmp_path / "collision")
    assert not (tmp_path / "collision").exists()

    write_tsv(
        files["aliases"],
        [["literal_key", "acquisition_work"], ["early", "middle"], ["middle", "final"]],
    )
    write_manifest(manifest, files)
    with pytest.raises(duckdb.Error, match="must be terminal"):
        REPORT.run("gap", manifest, tmp_path / "chain")

    with duckdb.connect(str(db_path)) as db:
        db.execute("UPDATE pairs SET n=2,sha='h2' WHERE doi='final'")
    write_tsv(files["aliases"], tables["aliases"])
    work_counts = dict.fromkeys(reading_cols, 0)
    work_counts.update(
        indexed_work="final",
        mixed_strict_pairs=1,
        mixed_strict_either=1,
        mixed_strict_selected_body=1,
    )
    write_tsv(files["read_works"], [reading_cols, work_counts.values()])
    write_manifest(manifest, files)
    with pytest.raises(duckdb.Error, match="differ from physical reading"):
        REPORT.run("gap", manifest, tmp_path / "stale")


def test_article_fold_distinguishes_aliases_from_conflicting_row_digests(tmp_path, gap_inputs):
    manifest, files, _ = gap_inputs
    files["product_pairs"] = tmp_path / "product.tsv"
    files["source_identities"] = tmp_path / "identities.tsv"
    header = ["ordinal", "occurrence_id", "row_sha256", "doi"]
    original = [1, "occ1", "h1", "final"]
    write_tsv(files["product_pairs"], [header, original])
    write_tsv(files["source_identities"], [original])
    write_manifest(manifest, files)
    REPORT.run("fold", manifest, tmp_path / "fold")
    (row,) = read_tsv(tmp_path / "fold/folds.tsv")
    assert (row["signed_literal_pairs"], row["indexed_pairs"], row["ordinal_alias_collisions"]) == (
        "3",
        "2",
        "1",
    )

    conflicting = [1, "occ1", "h2", "final"]
    write_tsv(files["product_pairs"], [header, conflicting])
    write_manifest(manifest, files)
    with pytest.raises(duckdb.Error, match="source projection"):
        REPORT.run("fold", manifest, tmp_path / "mismatch")
    write_tsv(files["source_identities"], [conflicting])
    write_manifest(manifest, files)
    with pytest.raises(duckdb.Error, match="conflicting physical identity"):
        REPORT.run("fold", manifest, tmp_path / "incompatible")
    assert not (tmp_path / "incompatible").exists()


@pytest.mark.parametrize(
    "flag", ["mixed", "public_m5", "registered_m5", "outside_signed", "outside_signed_and_li"]
)
def test_missing_pair_flags_fail_even_with_a_fresh_digest(tmp_path, source_inputs, flag):
    path = source_inputs["product_pairs"]
    rows = read_tsv(path)
    rows[-1][flag] = ""
    write_tsv(path, [rows[0].keys(), *(row.values() for row in rows)])
    manifest = tmp_path / "inputs.json"
    write_manifest(manifest, source_inputs)
    with pytest.raises(duckdb.Error, match="identity reconciliation"):
        REPORT.run("append", manifest, tmp_path / "partial")
    assert not (tmp_path / "partial").exists()


@pytest.mark.parametrize("key", ["signed_roster", "independent_work_totals", "extended_roster"])
def test_rejects_repeated_verification_keys(tmp_path, source_inputs, key):
    manifest = tmp_path / "inputs.json"
    write_manifest(manifest, source_inputs)
    export = tmp_path / "export"
    REPORT.run("append", manifest, export)
    source_inputs["extended_roster"] = export / "by-doi.tsv"
    repeated = source_inputs[key]
    with repeated.open("a", encoding="utf-8") as stream:
        stream.write(repeated.read_text(encoding="utf-8").splitlines()[1] + "\n")
    write_manifest(manifest, source_inputs)
    with pytest.raises(duckdb.Error, match="complete roster keys"):
        REPORT.run("verify", manifest, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()
