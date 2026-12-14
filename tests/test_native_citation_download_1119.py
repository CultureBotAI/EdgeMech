"""Check the frozen deposit increment and withdrawal on synthetic roster rows."""

import csv
import importlib
import io
from pathlib import Path

import pytest


@pytest.mark.parametrize("module_name", ["rebase_native_citation_download_1119", "rebase_native_citation_download_1122"])
def test_only_mixed_frozen_and_cumulative_cells_change(tmp_path, monkeypatch, module_name):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    mod = importlib.import_module("rebase_native_citation_download_1119")
    snapshot = mod.WATER_KEFIR if module_name.endswith("1119") else importlib.import_module(module_name).VINEGAR
    independent = ["doi", "frozen_eligible", "frozen_public_m5", "frozen_registered_m5",
                   "trophic_type_both_routes_mixed", "trophic_type_additional_to_signed_mixed"]
    inherited = ["frozen_mixed", "union_mixed", *[f"layer_{i}_signed_union_mixed" for i in range(22)]]
    headers = [*independent, *inherited]
    headers += [f"component_{i}_eligible" for i in range(313 - len(headers))]
    standard_headers = ["doi", *mod.STANDARD_FIELDS.values()]

    def controls(path, digest):
        buffer = io.StringIO()
        is_standard = snapshot.standard_folder in str(path)
        names = standard_headers if is_standard else headers
        writer = csv.DictWriter(buffer, fieldnames=names, delimiter="\t")
        writer.writeheader()
        for key in ("other", snapshot.doi):
            row = dict.fromkeys(names, "7")
            row["doi"] = key
            if is_standard and key == snapshot.doi:
                row["qualified_field_in_census"] = "8"
            writer.writerow(row)
        buffer.seek(0)
        return csv.DictReader(buffer, delimiter="\t")

    monkeypatch.setattr(mod, "check_sources", lambda root, selected: None)
    monkeypatch.setattr(mod, "table", controls)
    for pilot in (True, False):
        output = tmp_path / str(pilot)
        mod.materialize(tmp_path, "registered", output, pilot, snapshot)
        with output.open() as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        assert [r["doi"] for r in rows] == ([snapshot.doi] if pilot else ["other", snapshot.doi])
        assert {k for k, value in rows[-1].items() if value == "8"} == set(inherited)
        if not pilot:
            assert set(list(rows[0].values())[1:]) == {"7"}

    with pytest.raises(ValueError, match="schema"):
        mod.frozen_mixed_columns(headers[:-1])
