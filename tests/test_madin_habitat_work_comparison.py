import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/adhoc/compare_madin_habitat_citations_20261212.py"
SPEC = importlib.util.spec_from_file_location("madin_work_comparison", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


@pytest.fixture
def case():
    return {
        "ordinal": 1,
        "occurrence_id": "case-one",
        "release_row_sha256": "a" * 64,
        "release": {
            "primary_knowledge_source": "infores:madin_etal",
            "predicate": "biolink:has_attribute",
            "publications": "",
        },
        "producer": {"fields": {"publications": ""}},
        "mapping_rows": [{"fields": {"Type": "rock"}}],
        "compendium_context_by_literal_isolation_source": {
            "rock": [
                {
                    "data_source": "test",
                    "matching_records": 2,
                    "ref_id": "1",
                    "reference_entry": {
                        "ref_id": "1",
                        "ref_type": "doi",
                        "reference": "HTTPS://doi.org/10.1234/Ex,1",
                    },
                },
                {
                    "data_source": "test",
                    "matching_records": 1,
                    "ref_id": "NA",
                    "reference_entry": None,
                },
            ]
        },
    }


@pytest.mark.parametrize(
    ("counts", "label"),
    [
        ({"10.1234/ex,1": (0, 3)}, "literal_bacdive"),
        ({"10.1234/ex,1": (0, 0)}, "external_only"),
        ({"10.1234/else": (0, 1)}, "outside_portable_table"),
    ],
)
def test_compendium_roles_and_spelling(case, counts, label):
    cited, missing = tuple(module.citation_rows(case, counts))
    assert cited[5:11] == (2, "1", "doi", "HTTPS://doi.org/10.1234/Ex,1", "10.1234/ex,1", label)
    assert cited[11:] == counts.get("10.1234/ex,1", (0, 0))
    assert missing[6:] == ("NA", "", "", "", "missing_reference_entry", 0, 0)


def test_doi_like_text_on_another_kind_stays_unassigned(case):
    case["compendium_context_by_literal_isolation_source"]["rock"][0]["reference_entry"][
        "ref_type"
    ] = "url"
    cited, _ = tuple(module.citation_rows(case, {"10.1234/ex,1": (0, 3)}))
    assert cited[9:] == ("", "other_identifier", 0, 0)


def test_rejects_duplicate_group_in_a_habitat(case):
    groups = case["compendium_context_by_literal_isolation_source"]["rock"]
    groups.append(groups[0])
    with pytest.raises(ValueError, match="Repeated compendium group"):
        list(module.citation_rows(case, {}))


def test_separate_accounting_when_publication_supplied(case):
    case["release"]["publications"] = "doi:10.1234/else"
    with pytest.raises(ValueError, match="publication"):
        list(module.citation_rows(case, {}))
