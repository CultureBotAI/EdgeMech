"""Synthetic retirement, cardinality, eligibility and physical-identity controls for the GTDB replay."""

import hashlib
import io
import sys
import tarfile
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import replay_gtdb_ncbi_mapping_sources_20261210 as audit  # noqa: E402


def test_fan_in_counts_distinct_normalized_species_and_fan_out_is_independent():
    support = Counter(
        {(b"A", b"1", b"8"): 3, (b"A", b"1", b"1"): 2, (b"A", b"2", b"2"): 1, (b"B", b"2", b"2"): 1}
    )
    outgoing, incoming, labels = audit.expected(support)
    assert (outgoing[b"A"], incoming[b"1"], incoming[b"2"]) == (2, 1, 2)
    assert labels[b"A", b"1", b"8"] == labels[b"A", b"1", b"1"] == b"biolink:close_match"
    assert labels[b"A", b"2", b"2"] == labels[b"B", b"2", b"2"] == b"biolink:broad_match"
    group = audit.degree_groups(dict.fromkeys(support, 1))
    assert group["distinct_normalized_pairs"] == 3
    assert group["normalized_pairs_by_degrees"] == {
        "out_many_in_one": 1,
        "out_many_in_many": 1,
        "out_one_in_many": 1,
    }
    assert group["physical_occurrences_by_degrees"] == {
        "out_many_in_one": 2,
        "out_many_in_many": 1,
        "out_one_in_many": 1,
    }


def archive(text):
    content = io.BytesIO()
    with tarfile.open(fileobj=content, mode="w:gz") as stream:
        member = tarfile.TarInfo("merged.dmp")
        member.size = len(text)
        stream.addfile(member, io.BytesIO(text))
    return content.getvalue()


def test_retirement_chain_and_unresolved_absence():
    assert audit.taxid_merges(archive(b"9 | 8 |\n8 | 3 |\n")) == {b"9": b"3", b"8": b"3"}


@pytest.mark.parametrize("data", [b"8 | 8 |\n", b"8 | 1 |\n8 | 2 |\n", b"no | 2 |\n"])
def test_invalid_retirement_evidence_refuses(data):
    with pytest.raises(ValueError):
        audit.taxid_merges(archive(data))


def test_original_object_and_ordinal_are_bound_separately(tmp_path):
    sample = {
        "subject": "GTDB:s__Example",
        "object": "NCBITaxon:123",
        "predicate": "biolink:close_match",
        "relation": "skos:closeMatch",
        "transform_row_number": 1,
        "row_number": 999,
    }
    header = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\toriginal_object\tknowledge_level\tagent_type\n"
    line = b"GTDB:s__Example\tbiolink:close_match\tNCBITaxon:123\tskos:closeMatch\tinfores:gtdb\t%s\tprediction\tautomated_agent\n"
    blob = (
        header
        + line % b"NCBITaxon:3"
        + line % b""
        + line.replace(b"prediction", b"wrong") % b"NCBITaxon:4"
    )
    path = tmp_path / "edges"
    path.write_bytes(blob)
    identity = {"rows": 3, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}
    rules = {
        (b"GTDB:s__Example", b"123", raw): b"biolink:close_match" for raw in (b"123", b"3", b"4")
    }
    pilot, stats = audit.scan_table(path, identity, rules, sample, True, [False, True, True], "")
    assert pilot["ordinal"] == 2 and pilot["original_object"] == ""
    assert stats["physical_predicates"] == {"close_match": 2, "excluded_close_match": 1}
    assert stats["source_agreement"] == {
        "eligible_match": 1,
        "eligible_disagrees": 1,
        "excluded_match": 1,
    }
    assert stats["eligible_degrees"]["distinct_normalized_pairs"] == 1
    with pytest.raises(ValueError, match="outside scope"):
        audit.scan_table(path, identity, rules, sample, False, [False, True, True], "NCBITaxon:3")
    with pytest.raises(ValueError, match="Different graph member"):
        audit.scan_table(
            path, {**identity, "sha256": "0" * 64}, rules, sample, False, [False, True, True], ""
        )
