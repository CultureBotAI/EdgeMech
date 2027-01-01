"""Exercise occurrence identity, rank ambiguity and categorical summary classification."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from audit_metatraits_shape_summaries_20261209 import (
    classify,
    digest,
    identity_route,
    retained_summaries,
    summaries,
)


def shape(values, **changes):
    return {"name": "cell shape", "is_discrete": True, "num_observations": 2,
            "percentages": values, **changes}


def test_shape_values_and_multiplicity():
    item = shape({"category A": 50, "category B": 50})
    assert classify([{"name": "different"}, item]) == ("positive_categorical_without_boolean", 1)
    assert classify([]) == ("missing_shape_summary", None)
    assert classify([item, item]) == ("ambiguous_shape_summary", None)
    assert classify([shape({"CATEGORY": 98, " FALSE ": 0})])[0] == "boolean_key_present"
    for bad in ({"x": True}, {"x": 0}, {" ": 50}, {"x": 110}, {"x": float("nan")}):
        assert classify([shape(bad)])[0] == "other_shape_summary"
    assert classify([shape({"x": 100}, is_discrete=False)])[0] == "other_shape_summary"


def test_distribution_never_repairs_missing_or_duplicate_raw_identity(tmp_path):
    row = {"tax_name": "Example", "summaries": [shape({"category A": 100})]}
    data = (json.dumps(row).encode() + b"\n") * 2
    path = tmp_path / "retained"
    path.write_bytes(data)
    matched, counts = summaries(path, digest(data), {b"Example", b"example"})
    assert counts == {"records": 2, "records_with_explicit_tax_id_field": 0}
    assert [hit[1] for hit in matched[b"Example"]] == [1, 2]
    assert b"example" not in matched


def test_namespace_resolution_requires_exact_producer_species_binding():
    subject, other = b"NCBITaxon:1", b"other:1"
    args = dict(subject=subject, name=b"Example", release_ids={subject, other}, producer_ids={subject},
                nodes_agree=True, unique_edge=True, names={subject}, scientific={subject}, ranks={subject: b"species"})
    assert identity_route(**args) == "species_producer_disambiguated"
    for mismatch in ({"unique_edge": False}, {"nodes_agree": False}, {"scientific": set()},
                     {"producer_ids": {subject, other}}, {"ranks": {subject: b"genus"}}):
        assert identity_route(**{**args, **mismatch}) == "ambiguous"
    assert identity_route(**{**args, "release_ids": {subject}}) == "globally_unique"


def test_ncbi_synonym_collision_and_missing_rank_block_scoped_identity():
    subject, competing = b"NCBITaxon:1", b"NCBITaxon:2"
    args = dict(subject=subject, name=b"Example", release_ids={subject, b"other:1"}, producer_ids={subject},
                nodes_agree=True, unique_edge=True, names={subject, competing}, scientific={subject},
                ranks={subject: b"species", competing: b"species"})
    assert identity_route(**args) == "ambiguous"
    assert identity_route(**{**args, "ranks": {subject: b"species"}}) == "ambiguous"
    assert identity_route(**{**args, "ranks": {subject: b"species", competing: b"genus"}}) == "species_producer_disambiguated"


def test_graph_unique_spelling_still_checks_competitors_outside_the_release():
    subject, competing = b"NCBITaxon:1", b"NCBITaxon:2"
    args = dict(subject=subject, name=b"Example", release_ids={subject}, producer_ids={subject},
                nodes_agree=True, unique_edge=True, names={subject, competing}, scientific={subject},
                ranks={subject: b"species", competing: b"species"})
    assert identity_route(**args) == "ambiguous"
    assert identity_route(**{**args, "ranks": {subject: b"species"}}) == "ambiguous"
    assert identity_route(**{**args, "ranks": {subject: b"species", competing: b"genus"}}) == "globally_unique"
    assert identity_route(**{**args, "names": {subject}, "producer_ids": {subject, competing}}) == "ambiguous"


def test_only_pinned_rank_files_participate_in_historical_comparison(tmp_path):
    data = b'{"tax_name":"Example","summaries":[]}\n'
    path = tmp_path / "ncbi_species_summary.jsonl.gz"
    path.write_bytes(data)
    pins = {"species": digest(data)}
    original = retained_summaries(tmp_path, {b"Example"}, pins)
    (tmp_path / "metatraits_species_summary.jsonl.gz").write_bytes(b"new unrelated download")
    assert retained_summaries(tmp_path, {b"Example"}, pins) == original
    path.write_bytes(data + data)
    with pytest.raises(ValueError, match="digest"):
        retained_summaries(tmp_path, {b"Example"}, pins)
