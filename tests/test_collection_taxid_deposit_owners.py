"""Check #788/#794 deposit owner scope for the September collection-to-TaxID lookup."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from collection_taxid_deposit_owners_20261211 import (  # noqa: E402
    add_encoding_witnesses,
    deposit_owners,
)

SUBJECT = "kgmicrobe.strain:CC-2"


def claimant(index):
    field = f"/{index}/External links/culture collection no."
    owner = dict(index=index, bacdive_id=250 + index, matches=[[field, "CC 2"]])
    entry = f"/{index}/Reference/0"
    candidate = dict(
        item=entry, typed_doi=[[entry + "/doi~1url", "10.10/field"]], supplied_pmid={"pubmed": 123}
    )
    group = dict(
        status="unique_reference_items",
        locator=field.rsplit("/", 1)[0] + "/@ref",
        ids=[42],
        items=[dict(id="42", candidates=[candidate])],
    )
    record = dict(
        bacdive_id=owner["bacdive_id"],
        fields={field: group},
        tokens={SUBJECT: [[field, "CC 2"]]},
        typed_record_mentions={"bibliography_doi": [["elsewhere", "10.10/context"]]},
    )
    return owner, record, group


def test_one_field_links_only_its_own_identifiers():
    owner, record, _ = claimant(7)
    row = dict(subject=SUBJECT, owners=[owner], qualified_single_owner=True)
    (result,) = deposit_owners(row, {"7": record})
    assert result["resolution"] == "complete"
    assert result["strict_doi"] == result["possible_doi"] == ["10.10/field"]
    assert result["strict_pmid"] == result["possible_pmid"] == ["123"]
    assert result["matches"][0]["items"][0]["candidates"][0]["item"] == "/7/Reference/0"


def test_two_claimants_with_missing_or_partial_sources_are_not_promoted():
    first, record, group = claimant(7)
    second, _, _ = claimant(8)
    group["status"] = "missing_reference_item"
    group["ids"].append(8)
    group["items"].append(dict(id="8", candidates=[]))
    row = dict(subject=SUBJECT, qualified_single_owner=False, owners=[first, second])
    observed, absent = deposit_owners(row, {"7": record})
    assert observed["resolution"] == "partial"
    assert observed["possible_doi"] == ["10.10/field"] and observed["strict_doi"] == []
    assert absent["resolution"] == "unmeasured" and absent["possible_doi"] == []


def test_missing_token_and_known_no_reference_are_distinct():
    owner, record, group = claimant(7)
    row = dict(subject=SUBJECT, owners=[owner], qualified_single_owner=True)
    group.update(status="no_reference_id", locator=None, ids=[], items=[])
    (result,) = deposit_owners(row, {"7": record})
    assert result["resolution"] == "complete" and result["strict_doi"] == []
    record["tokens"][SUBJECT][0][1] = "different token"
    (result,) = deposit_owners(row, {"7": record})
    assert result["matches"][0]["status"] == "unmeasured_token"
    assert result["resolution"] == "unmeasured" and result["possible_doi"] == []


@pytest.mark.parametrize("mismatch", ["record", "ref_pointer", "item", "doi_pointer", "id"])
def test_reject_different_source_owners(mismatch):
    owner, record, group = claimant(7)
    item = group["items"][0]["candidates"][0]
    if mismatch == "record":
        record["bacdive_id"] += 1
    elif mismatch == "ref_pointer":
        group["locator"] = "/7/General/@ref"
    elif mismatch == "item":
        item["item"] = "/77/Reference/0"
    elif mismatch == "doi_pointer":
        item["typed_doi"][0][0] = "/7/Reference/1/doi~1url"
    else:
        group["items"][0]["id"] = "99"
    row = dict(subject=SUBJECT, owners=[owner], qualified_single_owner=True)
    with pytest.raises(ValueError):
        deposit_owners(row, {"7": record})


def encoded_record():
    owner, record, group = claimant(7)
    field = owner["matches"][0][0]
    token = " CC: 2"
    target = "kgmicrobe.strain:CC--2"
    owner["matches"] = [[field, token.strip()]]
    record["fields"] = {}
    record["tokens"] = {}
    witness = dict(
        ordinal=8900,
        occurrence_id="old-occurrence",
        row_sha256="old-row",
        producer_lines=[[910, "old-producer"]],
        bacdive_id=257,
        target=target,
        matches=[dict(record_index=7, field=field, original_token=token, comma_token_index=1)],
        field_references=group,
    )
    return dict(subject=target, owners=[owner], qualified_single_owner=True), record, witness


def test_encoding_witness_recovers_exact_field_and_retains_previous_physical_identity():
    row, record, witness = encoded_record()
    records = {"7": record}
    assert deposit_owners(row, records)[0]["resolution"] == "unmeasured"
    add_encoding_witnesses(records, [witness])
    (result,) = deposit_owners(row, records)
    assert result["strict_doi"] == ["10.10/field"]
    provenance = result["matches"][0]["encoding_witness"]
    assert provenance["source_tokens"][0]["original_token"] == " CC: 2"
    assert provenance["ordinal"] == 8900 and provenance["producer_lines"] == [[910, "old-producer"]]


def test_multiple_encoded_token_positions_preserve_ambiguity():
    row, record, witness = encoded_record()
    witness["matches"].append(dict(witness["matches"][0], comma_token_index=2))
    row["owners"][0]["matches"] *= 2
    add_encoding_witnesses({"7": record}, [witness])
    (result,) = deposit_owners(row, {"7": record})
    assert result["resolution"] == "partial" and result["strict_doi"] == []
    assert result["possible_doi"] == ["10.10/field"]
    assert len(result["matches"]) == 2
    assert [
        [s["comma_token_index"] for s in m["encoding_witness"]["source_tokens"]]
        for m in result["matches"]
    ] == [[1], [2]]


@pytest.mark.parametrize(
    "mismatch", ["claimant", "target", "field", "position", "conflicting_source"]
)
def test_encoding_rejects_cross_record_and_conflicting_bindings(mismatch):
    _, record, witness = encoded_record()
    match = witness["matches"][0]
    if mismatch == "claimant":
        record["bacdive_id"] = 123
    elif mismatch == "target":
        witness["target"] += "2"
    elif mismatch == "field":
        match["field"] = "/7/General/doi"
    elif mismatch == "position":
        witness["matches"].append(dict(match))
    else:
        record["fields"][match["field"]] = dict(witness["field_references"], ids=[81])
    with pytest.raises(ValueError):
        add_encoding_witnesses({"7": record}, [witness])
