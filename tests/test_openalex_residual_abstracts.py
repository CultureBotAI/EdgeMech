"""Synthetic abstract-position, identity, source-role and persisted-control regressions."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts/adhoc"))
import check_openalex_residual_abstracts_20261211 as oa  # noqa: E402


def observed(**updates):
    native = {"id": "https://openalex.org/W42", "doi": "https://doi.org/10.0000/example",
              "title": "An example", "abstract_inverted_index": {"A": [0, 2], "study.": [1]}}
    raw = json.dumps({**native, **updates})
    return {"body_utf8": raw, "body_sha256": oa.digest(raw.encode()), "status": 200}


ROW = {"publisher_status": "unresolved", "registry_titles": ["An example"], "typed_mentions": {},
       "record_local_field_mentions": 1}


@pytest.mark.parametrize("index", [{"A": [-1]}, {"A": [True]}, {"A": [0, 2]}, {"A": []},
                                    {"A": [0], "B": [0]}, ["A"]])
def test_indices_must_be_contiguous_unique_nonnegative_integers(index):
    with pytest.raises(ValueError):
        oa.words(index)


def test_positions_and_digest_are_of_the_indexed_words_only():
    item = oa.measure("10.0000/example", ROW, observed())
    assert item["state"] == "indexed_abstract"
    assert item["indexed_text_sha256"] == oa.digest(b"A study. A")
    assert (item["distinct_tokens"], item["token_positions"]) == (2, 3)
    assert not item["publisher_concordance"]


@pytest.mark.parametrize(("fields", "state"), [
    ({"doi": "https://doi.org/10.0000/other"}, "work_identity_unresolved"),
    ({"title": "Another article"}, "title_unresolved"),
    ({"abstract_inverted_index": {"Abstract": [0]}}, "non_substantive_index"),
    ({"abstract_inverted_index": {"An": [0], "example": [1]}}, "non_substantive_index"),
    ({"abstract_inverted_index": None}, "no_indexed_abstract"),
    ({"abstract_inverted_index": {"word": [1]}}, "invalid_index_positions"),
])
def test_evidence_requires_the_returned_work_title_and_substantive_index(fields, state):
    item = oa.measure("10.0000/example", ROW, observed(**fields))
    assert item["state"] == state and item["indexed_text_sha256"] is None


def test_corrupt_raw_response_is_not_an_offline_nonhit():
    evidence = observed()
    evidence["body_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="digest"):
        oa.measure("10.0000/example", ROW, evidence)


def test_book_and_correction_keep_their_own_work_roles():
    for changes, role in (({"publisher_status": "book_doi"}, "book"),
                          ({"registry_titles": ["Corrigendum to X"]}, "correction")):
        row = {**ROW, **changes}
        item = oa.measure("10.0000/example", row, observed(title=row["registry_titles"][0]))
        assert item["role"] == role
    assert oa.measure("10.0000/example", ROW, {"status": 429})["state"] == "provider_stop"
    assert oa.measure("10.0000/example", ROW, None)["state"] == "unqueried_after_stop"


def test_missing_or_changed_control_never_materializes_as_a_new_verified_control(tmp_path):
    path = tmp_path / "pilot.json"
    with pytest.raises(FileNotFoundError):
        oa.verify_existing(path, b"good")
    path.write_bytes(b"other")
    path.chmod(0o600)
    with pytest.raises(ValueError, match="digest"):
        oa.verify_existing(path, b"good")


def test_secondary_title_needs_independent_lossless_registry_repair():
    row = {**ROW, "registry_titles": ["Î²-Work"], "secondary_title": "β-Work"}
    assert oa.title_match("β-Work", row) == "reversible_registry_encoding_and_exact_secondary_title"
    row["secondary_title"] = "Unrelated"
    assert oa.title_match("β-Work", row) is None
    row = {**ROW, "book_full_title": "An example: Volume Five"}
    assert oa.title_match("An example Volume Five", row) == "registry_book_title_and_subtitle"
    assert oa.title_match("An example: a different volume", row) is None
