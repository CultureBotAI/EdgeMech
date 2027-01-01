"""Regression checks for the offline endpoint/source comparison, 2026-12-12."""

import csv
import gzip
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import compare_lpsn_bacdive_citation_routes_20261212 as routes


def tsv(rows):
    output = io.StringIO(newline="")
    csv.writer(output, delimiter="\t").writerows(rows)
    return output.getvalue().encode()


@pytest.fixture
def fixture(tmp_path):
    a, b, c = "10.1234/a", "10.1234/b", "10.1234/c"
    raw = {
        "endpoints": tsv(
            [
                ("pmid:12", "PMID:12", "1", "u1", "h1", "tax:11", "exact", ".", "."),
                ("pmid:12", "PMID:12", "2", "u2", "h2", "tax:22", "exact", ".", "."),
                ("doi:" + a, "doi:" + a.upper(), "3", "u3", "h3", "tax:11", "exact", ".", "."),
                ("doi:" + a, "doi:" + a, "4", "u4", "h4", "tax:11", "exact", ".", "."),
                ("doi:" + c, "doi:" + c, "5", "u5", "h5", "tax:22", "exact", ".", "."),
                ("doi:missing", "doi:missing", "6", "u6", "h6", "tax:11", "exact", ".", "."),
            ]
        ),
        "roster": tsv(
            [
                (
                    "doi",
                    "membership",
                    "literal_numbered_reference_mentions",
                    "literal_bibliography_mentions",
                    "v10_source_routes",
                    "external_pmid",
                    "journal_issue_pmid",
                    *routes.SPELLINGS,
                    "external_doi_evidence",
                    "numbered_title_evidence",
                ),
                (a, "literal_only", 3, 1, "literal", "", "", "", "", "", "", ""),
                (
                    b,
                    "external_only",
                    0,
                    0,
                    "pmid_only_item",
                    "12",
                    "",
                    b.upper(),
                    "",
                    "",
                    "registry",
                    "",
                ),
                (
                    c,
                    "outside_v9",
                    0,
                    0,
                    "publisher_issue_archived_citation_pubmed",
                    "",
                    "99",
                    "",
                    "",
                    "",
                    "",
                    "",
                ),
            ]
        ),
        "med": tsv(
            [
                (
                    b,
                    "matched_med_pair",
                    "PMID:12",
                    "1",
                    "u1",
                    "h1",
                    "tax:11",
                    "historical_med_match",
                    "EXACT_ABSTRACT",
                    "{}",
                )
            ]
        ),
        "items": tsv(
            [
                (
                    "doi",
                    "role",
                    "record_index",
                    "bacdive_id",
                    "item_pointer",
                    "doi_pointer",
                    "reference_id",
                    "raw_doi_token",
                    "start_char",
                    "end_char",
                    "pmid_fields_json",
                    "valid_pmids_json",
                    "pair_status",
                ),
                (
                    a,
                    "reference_doi",
                    0,
                    1,
                    "/0/r/3",
                    "/0/r/3/d",
                    3,
                    a,
                    0,
                    len(a),
                    "{}",
                    '["12"]',
                    "paired",
                ),
                (
                    a,
                    "bibliography_doi",
                    0,
                    1,
                    "/0/l/1",
                    "/0/l/1/d",
                    "",
                    a,
                    0,
                    len(a),
                    "{}",
                    '["12"]',
                    "paired",
                ),
                (
                    a,
                    "reference_doi",
                    1,
                    2,
                    "/1/r/1",
                    "/1/r/1/d",
                    5,
                    a,
                    0,
                    len(a),
                    "{}",
                    "[]",
                    "missing_pmid",
                ),
            ]
        ),
    }
    # The same raw DOI field may contain two tokens at distinct character offsets.
    item_rows = list(routes.table(raw["items"]))
    second_token = list(item_rows[1])
    second_token[8:10] = ["20", str(20 + len(a))]
    raw["items"] = tsv([*item_rows, second_token])
    raw["selectors"] = json.dumps(
        {
            "table_sha256": hashlib.sha256(raw["roster"]).hexdigest(),
            "results": [
                {
                    "doi": b,
                    "pmid": "12",
                    "route": "pmid_only_item",
                    "literal_overlap": False,
                    "external_doi_evidence": "registry",
                    "numbered_title_evidence": "",
                    "source_spellings": {"med_doi_as_reported": b.upper()},
                },
                {
                    "doi": c,
                    "pmid": "99",
                    "route": "publisher_issue_archived_citation_pubmed",
                    "literal_overlap": False,
                    "external_doi_evidence": "",
                    "numbered_title_evidence": "",
                    "source_spellings": {},
                },
            ],
        }
    ).encode()
    manifest = {}
    for name, value in raw.items():
        (tmp_path / name).write_bytes(value)
        manifest[name] = {"path": name, "sha256": hashlib.sha256(value).hexdigest()}
    path = tmp_path / "inputs.json"
    path.write_text(json.dumps(manifest))
    return path


def test_pilot_and_full_cli(fixture, tmp_path):
    cmd = [sys.executable, routes.__file__, "--manifest", str(fixture), "--pilot-ordinal", "1"]
    pilot, full = tmp_path / "pilot.gz", tmp_path / "full.gz"
    subprocess.run([*cmd, "--out", str(pilot)], check=True)
    subprocess.run([*cmd, "--verified-pilot", str(pilot), "--out", str(full)], check=True)
    report = json.loads(gzip.decompress(full.read_bytes()))
    rows = report["endpoints"]
    assert len(rows) == 6
    assert json.loads(gzip.decompress(pilot.read_bytes()))["endpoints"] == [rows[0]]
    assert rows[0]["item_med"] == "disagree" and rows[0]["selector_med"] == "agree"
    assert rows[1]["item_med"] == "no_prior_med_pair"
    assert rows[0]["pairs"]["10.1234/a"]["same_taxon_ordinals"] == ["3", "4"]
    assert rows[1]["pairs"]["10.1234/a"]["same_taxon_ordinals"] == []
    witness = report["pmid_witnesses"]["12"]
    assert [(s["item_pointer"], s["start_char"]) for s in witness["items_by_doi"]["10.1234/a"]] == [
        ("/0/r/3", "0"),
        ("/0/l/1", "0"),
        ("/0/r/3", "20"),
    ]
    assert witness["selectors_by_doi"]["10.1234/b"]["source_spellings"] == {
        "med_doi_as_reported": "10.1234/B"
    }
    assert report["endpoint_counts"]["doi_endpoint"] == {
        "literal": 2,
        "external_only": 1,
        "absent": 1,
    }
    with pytest.raises(FileExistsError):
        routes.publish(full, b"replacement")
    pilot.write_bytes(b"unrelated")
    rejected = subprocess.run(
        [*cmd, "--verified-pilot", str(pilot), "--out", str(tmp_path / "bad")], capture_output=True
    )
    assert rejected.returncode != 0 and b"Supplied pilot differs" in rejected.stderr
    assert not (tmp_path / "bad").exists()


def test_wrong_input_or_mismatched_release_identity(fixture):
    data, pins = routes.snapshot(fixture)
    data["med"] = data["med"].replace(b"u1", b"other")
    with pytest.raises(ValueError, match="MED identity mismatch"):
        routes.compare(data, pins)
    (fixture.parent / "items").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Changed items"):
        routes.snapshot(fixture)


def test_selectors_must_name_same_roster(fixture):
    data, pins = routes.snapshot(fixture)
    pins["roster"] = "different"
    with pytest.raises(ValueError, match="another roster"):
        routes.compare(data, pins)


@pytest.mark.parametrize(
    "change,error",
    [
        ("drop_paired", "counts differ"),
        ("drop_unpaired", "counts differ"),
        ("duplicate", "Repeated native DOI token position"),
        ("role", "counts differ"),
    ],
)
def test_incomplete_or_duplicate_native_items(fixture, change, error):
    data, pins = routes.snapshot(fixture)
    rows = list(routes.table(data["items"]))
    if change == "drop_paired":
        del rows[1]
    elif change == "drop_unpaired":
        del rows[3]
    elif change == "role":
        rows[1][1] = "bibliography_doi"
    else:
        # Same DOI and role counts, with a duplicate replacing a distinct token.
        rows[-1] = list(rows[1])
    data["items"] = tsv(rows)
    with pytest.raises(ValueError, match=error):
        routes.compare(data, pins, selected="1")


@pytest.mark.parametrize("change", ["pmid", "missing", "route", "spelling"])
def test_incorrect_selectors_fail_before_publication(fixture, tmp_path, change):
    path = fixture.parent / "selectors"
    saved = json.loads(path.read_bytes())
    if change == "missing":
        saved["results"].pop()
    elif change == "route":
        saved["results"][0]["route"] = "numbered_title"
    elif change == "spelling":
        saved["results"][0]["source_spellings"] = {}
    else:
        saved["results"][0]["pmid"] = "13"
    content = json.dumps(saved).encode()
    path.write_bytes(content)
    pins = json.loads(fixture.read_bytes())
    pins["selectors"]["sha256"] = hashlib.sha256(content).hexdigest()
    fixture.write_text(json.dumps(pins))
    out = tmp_path / "unpublished"
    result = subprocess.run(
        [
            sys.executable,
            routes.__file__,
            "--manifest",
            str(fixture),
            "--pilot-ordinal",
            "1",
            "--out",
            str(out),
        ],
        capture_output=True,
    )
    assert result.returncode != 0 and b"v10" in result.stderr
    assert not out.exists()
