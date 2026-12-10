"""Check #2166 comparison against synthetic signed assertions and an unrelated edge."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from check_opposed_gram_observations_20261210 import compare_observations  # noqa: E402
from replay_opposed_gram_sources_20261210 import (  # noqa: E402
    OWNER_COLUMN,
    compare,
    edge_rows,
    frozen,
)


def fixture():
    pair = {"bacdive_id": 2, "raw_index": 1, "observations": {}, "originals": {}}
    for sign, key, dois in (("positive", 3, ["10.1234/a"]), ("negative", 4, [])):
        pair["observations"][sign] = [
            {
                "bindings": [
                    {
                        "raw_id": key,
                        "resolution": "unique",
                        "items": [{"doi_mentions": [{"normalized_doi": doi} for doi in dois]}],
                    }
                ]
            }
        ]
        pair["originals"][sign] = [{"ordinal": key, "row_sha256": str(key) * 64}]
    header = "subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications"
    prefix = "kgmicrobe.strain:bacdive_2\tbiolink:has_phenotype\tMETPO:"
    suffix = "\tRO:0002200\tinfores:bacdive\t"
    url = "https://bacdive.dsmz.de/strain/2"
    positive, negative = [prefix + obj + suffix for obj in ("1000698", "1000699")]
    other = "other\tp\to\tr\ts\t"
    old = "\n".join([header, positive + url, negative + url, other, other]) + "\n"
    new = (
        "\n".join(
            [
                header + "\t" + OWNER_COLUMN,
                positive + "doi:10.1234/a|" + url + '\t["3"]',
                negative + url + '\t["4"]',
                other + "\t",
                other + "\t",
            ]
        )
        + "\n"
    )
    return (
        [pair],
        {"nodes.tsv": b"nodes", "edges.tsv": old.encode()},
        {"nodes.tsv": b"nodes", "edges.tsv": new.encode()},
    )


def test_source_and_sign_survive_comparison():
    pairs, parent, candidate = fixture()
    evidence, metrics = compare(pairs, parent, candidate)
    assert all(row["match"] for row in evidence)
    assert metrics["signed_rows_with_field_doi"] == {"positive": 1, "negative": 0}
    assert metrics["outside_selected_removed"] == metrics["outside_selected_added"] == 0


@pytest.mark.parametrize(
    "old,new",
    [
        (b"doi:10.1234/a", b"doi:10.1234/b"),
        (b'["3"]', b'["4"]'),
        (b"1000698", b"1000700"),
        (b"RO:0002200", b"RO:0000000"),
    ],
)
def test_wrong_publication_pointer_shape_or_relation_is_visible(old, new):
    pairs, parent, candidate = fixture()
    candidate["edges.tsv"] = candidate["edges.tsv"].replace(old, new, 1)
    evidence, metrics = compare(pairs, parent, candidate)
    assert metrics["signed_rows_matching"] == 1
    assert [row["match"] for row in evidence] == [False, True]


def test_unrelated_duplicate_is_not_discarded():
    pairs, parent, candidate = fixture()
    candidate["edges.tsv"] = candidate["edges.tsv"].rsplit(b"other\t", 1)[0]
    _, metrics = compare(pairs, parent, candidate)
    assert metrics["outside_selected_removed"] == 1
    assert metrics["signed_rows_matching"] == 2


def test_header_rejects_duplicate_fields():
    with pytest.raises(ValueError):
        edge_rows(b"subject\tsubject\nx\tx\n")


def test_verified_canary_uses_the_entire_private_receipt(tmp_path):
    path = tmp_path / "receipt.json"
    good = b'{"rows":1,"scientific_review_increment":0}'
    path.write_bytes(good)
    path.chmod(0o600)
    expected = hashlib.sha256(good).hexdigest()
    assert frozen(path, expected)["rows"] == 1
    path.write_bytes(good.replace(b":0", b":1"))
    with pytest.raises(ValueError, match="digest"):
        frozen(path, expected)


def test_field_level_readback_detects_a_reference_and_doi_attached_to_the_other_sign():
    pairs, parent, candidate = fixture()
    for sign in ("positive", "negative"):
        pairs[0]["observations"][sign][0]["field_pointer"] = "/synthetic/" + sign
    evidence, _ = compare(pairs, parent, candidate)
    evidence[1]["actual"][0]["publications"].append("doi:10.1234/a")
    evidence[1]["actual"][0]["pointers"].append("3")
    same, _ = compare_observations(pairs, evidence)
    assert same["unexpected_opposite_dois"] == ["10.1234/a"]
    assert same["unexpected_opposite_pointer"]
    evidence[1]["expected_dois"].append("10.1234/a")
    evidence[1]["pointers"].append("3")
    same, _ = compare_observations(pairs, evidence)
    assert not same["unexpected_opposite_dois"] and not same["unexpected_opposite_pointer"]
