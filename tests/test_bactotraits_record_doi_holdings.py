"""Keep occurrences, source rows and overlapping M1/M5 publication types separate."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import bactotraits_record_doi_holdings_20261210 as audit  # noqa: E402


def test_record_context_cardinality_and_body_cutoff():
    keys = frozenset({"dataset", "database", "article"})
    rows = {1: ("a", 8, keys), 2: ("b", 8, keys), 3: ("c", 9, frozenset({"article"})),
            4: ("d", 10, frozenset())}
    holdings = {"database_article_doi": "database", "resources": {
        "article": {"m1": [{"kind": "abstract"}], "m5": [{"kind": "pdf"}]},
        "database": {"m1": [{"kind": "fulltext"}], "m5": []},
        "dataset": {"m1": [{"kind": "supplement"}], "m5": []},
    }}
    result = audit.summarize(rows, holdings, re.compile("dataset"))
    assert result["corroborated_originals"] == 4
    assert result["typed_doi"] == {"keys": 3, "source_rows": 2, "originals": 3}
    assert result["straininfo_dataset_doi"] == {"keys": 1, "source_rows": 1, "originals": 2}
    assert result["holdings"]["m1"]["pdf_or_fulltext"]["originals"] == 2
    assert result["holdings"]["m5"]["pdf_or_fulltext"]["originals"] == 3
    assert result["holdings"]["either"]["pdf_or_fulltext_without_lpsn_database_article"]["originals"] == 3
    assert result["holdings"]["either"]["pdf_or_fulltext_with_dataset_identifier"]["originals"] == 0


def test_accepted_sources_only_and_duplicate_original_guard():
    groups = {"sources": {"1": {"status": "ok", "typed_record_keys": ["a"]}, "2": {"status": "hold"}},
              "occurrences": [{"ordinal": 11, "native_line": 1, "occurrence_id": "x"},
                              {"ordinal": 12, "native_line": 2, "occurrence_id": "y"}]}
    rows = audit.members(groups, "ok")
    assert rows == {11: ("x", 1, frozenset({"a"}))}
    with pytest.raises(ValueError, match="Overlapping"):
        audit.report({"one": rows, "two": rows}, {}, None, None)
    with pytest.raises(ValueError, match="Pilot"):
        audit.report({"one": rows}, {}, None, 12)
