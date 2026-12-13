"""Regressions for the source extent and chemical-name evidence in Long & Gu."""

import runpy
from pathlib import Path

import pytest

AUDIT = runpy.run_path(
    str(Path(__file__).parents[1] / "scripts/adhoc/compare_pickle_species_descriptions.py")
)


def check_name(source, chemical, printed):
    island = {"A": ("species", "2349", [(AUDIT["term_pattern"](printed), printed)])}
    row = {"ordinal": "1", "strain": "A", "chemical": chemical, "native_name": source}
    return AUDIT["annotate"](row, island)


@pytest.mark.parametrize(
    "native,chemical,printed,kind",
    [
        ("D-arabinose", "CHEBI:17108", "D-\narabinose", "native_name"),
        ("D-arabinose", "CHEBI:17108", "L-arabinose", "unresolved"),
        ("ribitol", "CHEBI:15963", "D-adonitol", "chemical_synonym"),
        ("methyl beta-D-xylopyranoside", "CHEBI:74863", "methyl a-D-xylopyranoside", "unresolved"),
        (
            "methyl alpha-D-mannoside",
            "CHEBI:43943",
            "methyl a-D-mannopyrano-\nside",
            "synonym_and_printed_anomer",
        ),
        ("myo-inositol", "CHEBI:17268", "inositol", "paper_configuration_unspecified"),
        ("2-dehydro-D-gluconate", "CHEBI:16808", "5-keto-gluconate", "unresolved"),
        ("Dglucose", "unused", "D-\nglucose", "unresolved"),
    ],
)
def test_matches_only_the_named_chemical(native, chemical, printed, kind):
    row = check_name(native, chemical, printed)
    assert row["name_evidence"] == kind
    assert row["description_result"] == (
        "listed_negative" if kind == "native_name" else "no_exact_negative_name"
    )


def test_text_layer_column_preserves_extracted_anomer_spellings(monkeypatch):
    extract = AUDIT["extract_sections"]
    monkeypatch.setitem(extract.__globals__, "STUDY", {"jixianensis": "159-4"})
    sections = extract(
        "DESCRIPTION OF LACTOBACILLUS JIXIANENSIS SP. NOV. "
        "Acid is not produced from methyl a-D-glucopyranoside or "
        "methyl\nb-D-xylopyranoside. The type strain is 159-4T."
    )
    # Printed p. 2347 uses α and β. The exported names follow the raw text layer.
    for chemical, native, extracted in (
        ("CHEBI:320061", "methyl alpha-D-glucopyranoside", "methyl a-D-glucopyranoside"),
        ("CHEBI:74863", "methyl beta-D-xylopyranoside", "methyl b-D-xylopyranoside"),
    ):
        source = {"ordinal": "1", "strain": "159-4", "chemical": chemical, "native_name": native}
        row = AUDIT["annotate"](source, sections)
        assert list(row) == [*source, *AUDIT["EXTRA"]]
        assert "printed_term" not in row
        assert row["text_layer_term"] == extracted
        assert row["name_evidence"] == "printed_anomer"


def test_type_strain_and_two_page_scope(monkeypatch):
    extract = AUDIT["extract_sections"]
    monkeypatch.setitem(extract.__globals__, "STUDY", {"fujinensis": "218-6"})
    page = (
        "DESCRIPTION OF LACTOBACILLUS FUJINENSIS SP. NOV. "
        "Acid is produced from maltose. Acid is not produced from ribose,\n"
        "Long and Gu, Int J Syst Evol Microbiol 2019;69:2340–2353\n2351\finulin. "
        "The type strain is strain 218-6T."
    )
    # The excerpt starts on the sixth page of the selected slice.
    result = extract("\f" * 5 + page)
    _, pages, terms = result["218-6"]
    assert pages == "2351–2352"
    assert [term for _, term in terms] == ["ribose", "inulin"]
    with pytest.raises(ValueError, match="type-strain identity"):
        extract(page.replace("218-6T", "220-4T"))


def test_overlapping_negative_terms_are_rejected():
    island = {"A": ("species", "2349", [(AUDIT["term_pattern"]("D-xylose"), "D-xylose")] * 2)}
    with pytest.raises(ValueError, match="Ambiguous"):
        AUDIT["annotate"](
            {"ordinal": "1", "strain": "A", "chemical": "X", "native_name": "D-xylose"}, island
        )


def test_unverified_chemical_authority_is_rejected():
    with pytest.raises(ValueError, match="frozen September projection"):
        AUDIT["verify_chemical_nodes"](b"other data")
