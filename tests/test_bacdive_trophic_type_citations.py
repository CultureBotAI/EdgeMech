"""Exercise the native ecological classification, item ownership and inherited counts."""

import csv
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def source(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_trophic_type_citation_paths")


def test_selects_only_mapped_direct_and_indirect_descendants(source):
    data = ("ID\tlabel\tparent classes (one strongly preferred)\tbacdive keyword synonym\n"
            "X1\theterotrophic\ttrophic type\theterotroph\n"
            "X2\tnutrient adaptation\ttrophic type\t\n"
            "X3\toligotrophic\tnutrient adaptation\toligotroph\n"
            "X4\tother\tother parent\tsimilar\n").encode()
    assert source.mapped_terms(data) == {"X1": "heterotroph", "X3": "oligotroph"}
    with pytest.raises(ValueError, match="distinct"):
        source.mapped_terms(data + b"X5\tduplicate\ttrophic type\toligotroph\n")


def test_distinguishes_whole_literal_and_owned_structured_fields(source):
    record = {
        "General": {"@ref": 7, "keywords": ["photoheterotroph", "organotroph|photoautotroph"]},
        "Physiology and metabolism": {"nutrition type": [
            {"@ref": 10, "type": "photoheterotroph"}, {"@ref": 11, "type": "chemoheterotroph"}]},
    }
    assert list(source.positions(record, 2, "chemoheterotroph")) == [
        ("structured", "/2/Physiology and metabolism/nutrition type/1/type", 11)]
    assert list(source.positions(record, 2, "photoheterotroph")) == [
        ("keyword", "/2/General/keywords/0", 7), ("structured", "/2/Physiology and metabolism/nutrition type/0/type", 10)]
    assert list(source.positions(record, 2, "photoautotroph")) == []


def test_export_uses_its_own_pilot_and_predecessor_for_each_cohort(source, tmp_path, monkeypatch):
    compare = importlib.import_module("compare_halophily_citations_1116")
    current = importlib.import_module("compare_trophic_type_citations_1117").TROPHIC
    columns = [f"halophily_{field}_{g}" for g in compare.GROUPS for field in ("signed_union", "union_with_li_candidates")]
    prior = csv.DictReader(iter(["doi\t" + "\t".join(columns), current.pilot_doi + "\t1\t3\t2\t6\t3\t9\t4\t11"]),
                           delimiter="\t")
    monkeypatch.setattr(compare, "table", lambda path, sha: prior)
    dest = tmp_path / "roster.tsv"
    compare.export(tmp_path, dest, "registered", {current.pilot_doi: {"additional_to_signed_mixed": 1}},
                   True, current)
    with dest.open() as stream:
        row = next(csv.DictReader(stream, delimiter="\t"))
    assert (row["trophic_type_signed_union_eligible"], row["trophic_type_signed_union_mixed"],
            row["trophic_type_union_with_li_candidates_mixed"], row["trophic_type_signed_union_registered_m5"]) == (
        "1", "3", "6", "4")
