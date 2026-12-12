"""Regression tests for the retained BacDive native-role/physical coverage join."""

import runpy
from pathlib import Path

import pytest

helpers = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
                             / "compare_bacdive_native_role_coverage.py"))


def physical(indexed, strict, enrolled):
    return dict(indexed_pairs=indexed, sole_or_all_pairs=strict, already_enrolled_pairs=enrolled,
                witness_ordinal="7" if strict else "",
                witness_in_census=str(int(enrolled > 0)) if strict else "")


def test_role_scope_and_units():
    native = {k: dict(strongest_raw_role="unique_field_link", straininfo_dataset=(k == "b"),
                      raw_mentions={"unique_field_link": 2, "bibliography": 3}, partition="mapped")
              for k in ("a", "b", "c")}
    holdings = {k: dict(membership=v, held_publications="", body_records="")
                for k, v in zip("abcd", ("literal_only", "literal_only", "both", "external_only"))}
    holdings["c"].update(held_publications="object", body_records="object")
    witnesses = dict(a=physical(7, 2, 1), b=physical(5, 1, 0), c=physical(1, 0, 0),
                     d=physical(0, 0, 0))
    rows = helpers["compare"](native, holdings, witnesses)
    assert [r["physical_status"] for r in rows] == list(helpers["STATES"])
    assert [r["straininfo_dataset"] for r in rows] == [0, 1, 0, 0]
    assert [r["bibliography"] for r in rows] == [3, 3, 3, 0]
    assert rows[2]["m1_body"] == 1 and rows[3]["native_role"] == "external_only"
    del native["c"]
    with pytest.raises(ValueError, match="native DOI set"):
        helpers["compare"](native, holdings, witnesses)


def test_do_not_count_repeated_scope_or_other_doi():
    rows = [dict(doi="x", scope="all_keys"), dict(doi="y", scope="all_keys"),
            dict(doi="x", scope="either_host_body")]
    assert list(helpers["index"](rows, "x", "all_keys")) == ["x"]
    with pytest.raises(ValueError, match="duplicate DOI"):
        helpers["index"](rows + rows[:1], "x", "all_keys")


def test_conflicting_witness_and_holding_values():
    holding = dict(membership="external_only", held_publications="a|b", body_records="c")
    witness = physical(2, 1, 0)
    with pytest.raises(ValueError, match="outside verified publication"):
        helpers["compare"]({}, {"doi": holding}, {"doi": witness})
    holding["body_records"] = "b"
    witness["witness_in_census"] = "1"
    with pytest.raises(ValueError, match="census flag"):
        helpers["compare"]({}, {"doi": holding}, {"doi": witness})
    witness["witness_ordinal"] = ""
    with pytest.raises(ValueError, match="qualifying count"):
        helpers["compare"]({}, {"doi": holding}, {"doi": witness})

