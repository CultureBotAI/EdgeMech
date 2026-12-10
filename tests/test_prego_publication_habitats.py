"""Test ordered PMID fields, orientation, physical line numbers and bibliographic source scope."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import audit_prego_publication_habitats_20261210 as audit  # noqa: E402


def source_rows():
    prefix = b"BioProject\tPMID:9 PMID:1\t3\tTRUE\t\n"
    canonical = b"-2\t1\t-25\tBTO:2\t" + prefix
    inverse = b"-25\tBTO:2\t-2\t1\t" + prefix
    other = canonical.replace(b"PMID:9 PMID:1", b"PMID:1 PMID:9")
    data = b"other row\n" + canonical + inverse + other + canonical
    return data, canonical, inverse


@pytest.mark.parametrize("block_size", [1, 7, 44, 1024])
def test_each_native_line_keeps_its_role_and_physical_number(block_size):
    data, forward, reverse = source_rows()
    key, _ = audit.native_key(forward)
    result = audit.selected_lines(io.BytesIO(data), {key}, audit.core.sha(data), block_size)
    assert result == {
        key: {
            "canonical": [[2, audit.core.sha(forward)], [5, audit.core.sha(forward)]],
            "inverse": [[3, audit.core.sha(reverse)]],
        }
    }


def test_damaged_source_bytes_do_not_pass():
    data, forward, _ = source_rows()
    key, _ = audit.native_key(forward)
    for bad in [data[:-1], data + b"extra\n"]:
        with pytest.raises(ValueError, match="integrity"):
            audit.selected_lines(io.BytesIO(bad), {key}, audit.core.sha(data))


def test_source_context_joins_on_exact_row_and_id_not_article_conclusions():
    cells = {
        "subject": "BTO:2",
        "object": "NCBITaxon:1",
        "predicate": "biolink:location_of",
        "relation": "RO:0001015",
        "prego_channel": "annotated_genomes_isolates",
        "prego_evidence_class": "publication",
        "prego_source": "BioProject",
        "prego_evidence": "PMID:9 PMID:1",
        "prego_score": "3",
        "prego_direct_flag": "TRUE",
        "prego_evidence_url": "",
        "publications": "",
        "knowledge_level": "prediction",
        "agent_type": "text_mining_agent",
    }
    item = (1, "a" * 64, cells)
    produced = {audit.identity(cells): [[21, "b" * 64]]}
    result = audit.describe(item, produced, {}, {"9": ["doi-key"]})
    assert result["registered_bacdive_med_pairs"] == {"9": ["doi-key"], "1": []}
    assert result["standard_publications_cell"] == ""
    assert result["source_pmids"] == ["9", "1"]
    assert result["native_lines"] == {"canonical": [], "inverse": []}
    with pytest.raises(ValueError, match="producer row"):
        audit.describe((1, "a" * 64, cells | {"prego_direct_flag": "FALSE"}), produced, {}, {})
    with pytest.raises(ValueError, match="publication evidence"):
        audit.source_key(cells | {"prego_evidence": "PMID:9 unrelated"})
