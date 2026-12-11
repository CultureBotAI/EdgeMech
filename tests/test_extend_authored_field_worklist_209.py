"""Exercise the direct-field, source-role and private pilot boundaries on neutral records."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import extend_authored_field_worklist_209_20261211 as lookup  # noqa: E402


def test_numbered_reference_requires_the_same_field_and_item():
    row = dict(ordinal=7, occurrence_id="u", row_sha256="r", primary_knowledge_source="infores:bacdive",
               public_evidence={"source_extent": "metadata"})
    field = dict(field="/field/0/value", raw_observation_owner="/field/0", raw_ref_pointer="/field/0/@ref",
                 reference_pointer="/reference/1", reference_id="12", typed_field_doi="key", family="f")
    link = dict(owner_pointer=field["raw_observation_owner"], ref_pointer=field["raw_ref_pointer"], reference_id="12")
    mention = dict(reference_pointer="/reference/1", reference_id="12", normalized_doi="key", raw_doi="key",
                   role="reference_doi", pointer="/reference/1/doi", identity=dict(acquisition_doi="key", basis="literal"))
    records = dict(record_internal_field_reference_links=[link],
                   doi_occurrences=[mention, dict(mention, role="bibliography_doi"), dict(mention, role="record_doi")])
    case = dict(row, strains=[{"records": [records]}])
    result = lookup.bacdive(row, case, [field], ["key"], [], {})
    assert len(result["field_bindings"]["key"]) == 1
    assert len(result["raw_mentions"]) == 3
    missing = dict(field, reference_pointer="/reference/2")
    with pytest.raises(ValueError, match="resolved source item"):
        lookup.bacdive(row, case, [missing], ["key"], [], {})
    alternate = dict(field, raw_observation_owner="/field/1", raw_ref_pointer="/field/1/@ref",
                     reference_pointer="/reference/2", reference_id="13", typed_field_doi=".")
    result = lookup.bacdive(row, case, [field, alternate], ["key"], [], {},
                            [("/field/1", "/field/1/@ref", "13")])
    assert len(result["field_parents"]) == 2
    assert len(result["field_bindings"]["key"]) == 1


def test_full_reads_checked_pilot_before_any_population_input(tmp_path, monkeypatch):
    p = tmp_path / f"case-{lookup.PILOT}.json"
    p.write_bytes(b"altered")
    p.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["lookup", "--root", "absent", "--library", "absent", "--out", str(tmp_path), "--full"])
    with pytest.raises(ValueError, match="Pilot digest"):
        lookup.main()


def test_utilization_field_targets_the_raw_observation_object():
    field = "/100/Physiology and metabolism/metabolite utilization/5"
    f = dict(raw_observation_owner=field, raw_ref_pointer=field + "/@ref")
    source = {"raw_field": {"field_index": 5}}
    assert lookup.utilization_field(f, source, {"record_index": 100}) == field
    with pytest.raises(ValueError, match="retained raw index"):
        lookup.utilization_field(f, {"raw_field": {"field_index": 4}}, {"record_index": 100})
