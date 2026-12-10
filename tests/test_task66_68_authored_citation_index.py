"""Check the public cohort, pilot gate and role multiplicity in the 201-case attachment index."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("extend_task66_68_authored_citations_20261210")


def cohort(reader):
    previous = {"rows": [{"ordinal": n, "occurrence_id": str(n)} for n in range(1, 192)],
                "total": 191, "census_sha256": "prior"}
    new = [{"ordinal": n, "release_ordinal": n, "occurrence_id": str(n), "eligible": True,
            "already_observed": False, "historical_overlap": False, "frozen_overlap": False}
           for n in range(reader.PILOT, reader.PILOT + 10)]
    sources = {f"original-{n}.json": "0" * 64 for n in {r["ordinal"] for r in new} | reader.LPSN}
    census = {"previous_complete_index_sha256": reader.BASE, "previous_census_sha256": "prior",
              "observed_authored_across_hosts": 201, "new_publicly_attested_originals": 10, "added_rows": new}
    return previous, census, sources


def test_only_public_subset_is_enrolled(reader):
    old, census, sources = cohort(reader)
    selected = reader.selection(old, census, sources)
    assert set(selected) == set(range(reader.PILOT, reader.PILOT + 10))
    assert selected.keys().isdisjoint(reader.LPSN)
    census["added_rows"][-1]["ordinal"] = min(reader.LPSN)
    with pytest.raises(ValueError, match="inventory-only"):
        reader.selection(old, census, sources)


def test_predecessor_and_addition_cannot_name_same_occurrence(reader):
    old, census, sources = cohort(reader)
    census["added_rows"][0]["occurrence_id"] = old["rows"][0]["occurrence_id"]
    with pytest.raises(ValueError, match="Duplicate occurrence"):
        reader.selection(old, census, sources)


def test_missing_pilot_stops_before_scientific_catalogue_lookup(reader, tmp_path, monkeypatch):
    old, census, sources = cohort(reader)
    pinned = {reader.BASE: json.dumps(old).encode(), reader.PUBLIC: json.dumps(census).encode(),
              reader.ATTACHMENTS: "".join(f"{v}  {k}\n" for k, v in sources.items()).encode()}
    actual_checked = reader.checked
    monkeypatch.setattr(reader, "checked", lambda path, sha: pinned[sha] if sha in pinned else actual_checked(path, sha))
    monkeypatch.setattr(reader, "verify_public_group", lambda *args: None)
    monkeypatch.setattr(reader, "load_identities", lambda *args: pytest.fail("Expanded without a verified pilot"))
    with pytest.raises(FileNotFoundError, match=f"case-{reader.PILOT}"):
        reader.run(tmp_path, tmp_path, tmp_path / "out", "full")


def test_projection_must_name_exact_enrolled_ordinals(reader, tmp_path):
    member = {"cases": [{"release_ordinal": 1}, {"release_ordinal": 3}]}
    source = json.dumps(member).encode()
    (tmp_path / f"{reader.GROUPS[0]}-PUBLIC-PROJECTION-01.json").write_bytes(source)
    new = {n: {"projection_sha256": reader.digest(source)} for n in (1, 2)}
    with pytest.raises(ValueError, match="membership"):
        reader.verify_public_group(tmp_path, new)


def test_role_counts_retain_repeated_mentions(reader):
    mentions = [{"normalized_doi": "x", "role": role} for role in ("reference_doi", "reference_doi", "record_doi")]
    source = {"strains": [{"records": [{"doi_occurrences": mentions}]}]}
    assert reader.count_mentions(source) == {"reference_doi": 2, "record_doi": 1}


@pytest.mark.parametrize("second", ["a.json", "../b.json", ".."])
def test_manifest_refuses_duplicate_or_outside_member(reader, second):
    blob = f"{'1' * 64}  a.json\n{'2' * 64}  {second}\n".encode()
    with pytest.raises(ValueError, match="Unsafe or duplicate"):
        reader.manifest_entries(blob)
