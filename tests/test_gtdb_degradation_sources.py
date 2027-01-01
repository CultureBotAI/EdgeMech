import hashlib
import importlib.util
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

FILE = Path(__file__).resolve().parents[1] / "scripts/adhoc/check_gtdb_degradation_sources.py"
SPEC = importlib.util.spec_from_file_location("degradation", FILE)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def test_source_sign_and_positive_percentage_are_independent():
    item = {
        "is_discrete": True,
        "majority_label": "false: (96%)",
        "percentages": {"true": Decimal("4.35"), "false": Decimal("95.65")},
    }
    assert audit.signing(item, Decimal("4.35")) == "corroborated"
    assert audit.signing(item, Decimal(0)) == "positive_fraction_differs"
    assert audit.signing({**item, "majority_label": "No robust majority"}, 0) == (
        "negative_majority_not_established"
    )
    assert audit.signing({**item, "percentages": {"false": True}}, 0) == "invalid_distribution"
    assert audit.signing({**item, "percentages": {"false": 90}}, 0) == "invalid_distribution"


def test_substrate_aliases_preserve_chemical_letter_case():
    names = audit.substrate_spellings("Cellulose", ["Cellulose", "Co", "CO", "D-Glucose", ""])
    assert names == {"Cellulose", "cellulose", "Co", "CO", "D-Glucose"}


def test_physical_row_numbers_and_shared_field_multiplicity(tmp_path):
    header = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tknowledge_level\tagent_type\thas_percentage\tpublications\tunit\tvalue\n"
    row = b"A\tMETPO:2000033\tB\tR\tinfores:gtdb-metatraits\tO\tM\t0.0\t\t\t\n"
    other = row.replace(b"gtdb-metatraits", b"metatraits")
    path = tmp_path / "edges.tsv"
    path.write_bytes(header + row + other + row)
    counts, ordinals = audit.group_rows(path, 2, hashlib.sha256(row).hexdigest())
    assert list(counts.values()) == [2]
    assert list(ordinals.values()) == [[1, 3]]
    with pytest.raises(ValueError, match="Control line differs"):
        audit.group_rows(path, 2, "bad pin")


def test_join_rejects_pilot_inputs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pilot = (
        "ordinal\tpositive_percentage\tcomparison\tnative_line\tnative_summary_index\n"
        "416739\t0.0\tcorroborated\t29319\t97\n"
    )
    (tmp_path / "full-positions.tsv").write_text(pilot)
    (tmp_path / "supplier-nodes").mkdir()
    (tmp_path / "supplier-nodes/full-positions.tsv").write_text(pilot)
    sql = FILE.with_name("join_gtdb_degradation_views.sql").read_text()
    with (
        duckdb.connect(":memory:") as db,
        pytest.raises(duckdb.Error, match="positions digest differs"),
    ):
        db.execute(sql)
