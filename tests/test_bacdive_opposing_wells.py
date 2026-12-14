import importlib
from collections import Counter
from pathlib import Path


def test_duplicate_ids_and_opposing_target_signs_are_counted_separately(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    audit = importlib.import_module("audit_bacdive_opposing_wells_20261210")

    def row(bacdive_id, panel):
        return {
            "General": {"BacDive-ID": bacdive_id},
            "Physiology and metabolism": {"API zym": panel},
        }

    signed = {audit.WELL_2: "-", audit.WELL_12: "+"}
    records = [row(1, signed), row(2, signed), row(2, {}), row(3, {audit.WELL_2: "?"})]
    panels, counts, shapes = audit.read_panels(enumerate(records), strain=None)
    graph = {
        1: Counter(
            {
                ("ec", "-"): 1,
                ("ec", "+"): 2,
                ("go", "+"): 1,
                ("well_2", "-"): 1,
                ("well_12", "+"): 1,
            }
        )
    }
    result = audit.summarize(panels, counts, graph)
    assert shapes == {"dict": 4}
    assert result["both_signed_raw_panels"] == 2
    assert result["repeated_raw_ids_with_a_complete_panel_excluded_from_groups"] == [2]
    group = result["groups"]["dict:well2-/well12+"]
    assert group["distinct_ids"] == 1
    assert group["eligible_occurrences_across_four_targets"] == 6
    assert group["ec_opposing_release_signs"] == 1
    assert group["go_opposing_release_signs"] == 0
    assert group["both_wells_and_both_molecular_sign_pairs"] == 0


def test_lists_preserve_within_panel_signs_and_group_each_strain_once(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    audit = importlib.import_module("audit_bacdive_opposing_wells_20261210")
    panels = [
        {audit.WELL_2: "+", audit.WELL_12: "+"},
        {audit.WELL_2: "-", audit.WELL_12: "-"},
        {audit.WELL_2: "-", audit.WELL_12: "+/-"},
        {audit.WELL_12: "+"},
    ]
    record = {"General": {"BacDive-ID": 7}, "Physiology and metabolism": {"API zym": panels}}
    selected, counts, shapes = audit.read_panels(enumerate([record]), strain=7)
    result = audit.summarize(selected, counts, {})
    assert shapes == {"list": 1}
    assert result["both_signed_raw_panels"] == 2
    group = result["groups"]["list:multiple_within_panel_patterns"]
    assert group["distinct_ids"] == 1
    assert group["ids_with_an_opposing_within_panel_pair"] == 0
