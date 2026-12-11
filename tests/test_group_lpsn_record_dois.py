"""Check the administrative grouping of record-level citation identifiers."""

import json
import subprocess
from pathlib import Path

PROJECTION = Path(__file__).parents[1] / "scripts/adhoc/group_lpsn_record_dois_20261211.jq"


def inventory():
    rows = []
    records = {}
    for ordinal, (accession, article, list_doi) in enumerate(
        [("A", "10.1234/X", "10.1234/L"), ("A", None, "10.1234/l"),
         ("B", "10.1234/Y", None), ("B", "10.1234/Z", None), ("B", None, None),
         ("S", None, None)], start=1
    ):
        key = str(ordinal)
        records[key] = {"extent": "verified", "taxon_record_fields": {
            "publication_doi": article, "ijsem_list_doi": list_doi}}
        rows.append({"ordinal": ordinal, "source_id": key, "accession": accession,
                     "source_status": "unique_field", "release_publications": "",
                     "source_fields": [{"item_citation_extent": "no_citation_field"}]})
    return {"rows": rows, "records": records}


def run(data, accession=""):
    return subprocess.run(
        ["jq", "-ce", "--arg", "accession", accession, "-f", str(PROJECTION)],
        input=json.dumps(data), text=True, capture_output=True, check=False,
    )


def test_two_independent_roles_and_pilot():
    data = inventory()
    full = json.loads(run(data).stdout)
    pilot = json.loads(run(data, "A").stdout)
    assert (full["n_groups"], full["n_originals"]) == (2, 5)
    assert pilot["groups"] == full["groups"][:1]
    first, second = full["groups"]
    assert (first["article"]["category"], first["list"]["category"]) == (
        "one_plus_missing", "one_everywhere")
    assert (second["article"]["category"], second["list"]["category"]) == ("multiple", "all_missing")
    assert full["article_partition"]["multiple"] == {
        "groups": 1, "originals": 3, "groups_with_missing": 1, "missing_originals": 1}


def test_missing_pilot_and_unexpected_field_scope_refused():
    data = inventory()
    assert run(data, "S").returncode != 0
    data["rows"][0]["release_publications"] = "publisher reference"
    assert run(data).returncode != 0
