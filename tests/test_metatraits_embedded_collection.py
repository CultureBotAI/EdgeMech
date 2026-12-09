"""Separate exact endpoints, catalogue reference IDs, and selected taxonomy occurrences."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import check_metatraits_embedded_atcc_20261209 as identity


def test_count_other_incident_predicates_without_adding_a_taxonomic_claim(tmp_path, monkeypatch):
    member = "transformed/metatraits/edges.tsv"
    file = tmp_path / "data" / member
    file.parent.mkdir(parents=True)
    name = "kgmicrobe.strain:Test_sp_ATCC_123"
    header = "subject\tpredicate\tobject\trelation\tprimary_knowledge_source\n"
    lines = [
        f"{name}\tbiolink:subclass_of\tNCBITaxon:123\tRO:1\tinfores:metatraits\n",
        f"{name}\tbiolink:related_to\tEXAMPLE:1\tRO:2\tinfores:metatraits\n",
        f"EXAMPLE:2\tbiolink:related_to\t{name}\tRO:2\tinfores:metatraits\n",
        f"{name}4\tbiolink:subclass_of\tNCBITaxon:123\tRO:1\tinfores:metatraits\n",
        f"{name}\tbiolink:subclass_of\tNCBITaxon:123\tRO:1\tinfores:other\n",
    ]
    data = (header + "".join(lines)).encode()
    file.write_bytes(data)
    monkeypatch.setattr(identity, "MEMBERS", {member: identity.sha(data)})
    selected = identity.selected_graph_members(tmp_path, "Test_sp_ATCC_123")[member]
    assert selected["all_incident_source_rows_count_only"] == 3
    assert [r["data_ordinal"] for r in selected["selected"]] == [1]
    assert selected["selected"][0]["original_row_sha256"] == identity.sha(lines[0].encode())
    file.write_bytes(data + b"\n")
    with pytest.raises(ValueError, match="Frozen graph member differs"):
        identity.selected_graph_members(tmp_path, "Test_sp_ATCC_123")


def test_pointer_resolves_list_and_slash_bearing_key():
    assert identity.resolve({"Reference": [{"@id": 4, "doi/url": "x"}]},
                            ["Reference", "0", "doi~1url"]) == "x"
