"""Offline exact TaxaSet declaration contrasts, issues220/228/267, 2026-12-02."""
from __future__ import annotations

import hashlib
import sys
from contextlib import contextmanager

import pytest

from edgemech import authority_fact_candidate as fact

DOCTYPE = (
    b'<!DOCTYPE TaxaSet PUBLIC "-//NLM//DTD Taxon, 14th January 2002//EN" '
    b'"https://www.ncbi.nlm.nih.gov/entrez/query/DTD/taxon.dtd">'
)
TAXON = (
    b"<TaxaSet><Taxon><TaxId>42</TaxId><ParentTaxId>2</ParentTaxId>"
    b"<Rank>species</Rank><LineageEx><Taxon><TaxId>2</TaxId></Taxon></LineageEx>"
    b"</Taxon></TaxaSet>"
)


def descriptor(raw):
    digest = hashlib.sha256(raw).hexdigest()
    return {
        "profile": fact.PROFILE,
        "format": "ncbi_taxonomy_xml",
        "input_sha256": digest,
        "entity": "NCBITaxon:42",
        "version": {"kind": "content_snapshot", "value": digest},
        "facts": [
            {"field": "tax_id", "expected": "NCBITaxon:42"},
            {"field": "rank", "expected": "species"},
            {"field": "parent_tax_id", "expected": "NCBITaxon:2"},
            {"field": "lineage_taxids", "expected": ["NCBITaxon:2"]},
        ],
        "explanation": "Synthetic structural fixture; no scientific conclusion.",
    }


def replay(raw):
    return fact.replay_candidate(raw, descriptor(raw))


@contextmanager
def no_external_io():
    state = {"active": True, "events": []}

    def audit(event, args):
        if state["active"] and (event == "open" or event.startswith("socket.") or event == "urllib.Request"):
            state["events"].append(event)
            raise AssertionError("Unexpected external access during in-memory XML replay")

    sys.addaudithook(audit)
    try:
        yield state["events"]
    finally:
        state["active"] = False


@pytest.mark.parametrize("prefix", [b"", b'<?xml version="1.0" encoding="UTF-8"?>\n', b"\n"])
def test_exact_external_taxaset_positive(prefix):
    raw = prefix + DOCTYPE + b"\n" + TAXON
    result = replay(raw)
    assert result["facts"] == [
        {"field": "tax_id", "value": "NCBITaxon:42"},
        {"field": "rank", "value": "species"},
        {"field": "parent_tax_id", "value": "NCBITaxon:2"},
        {"field": "lineage_taxids", "value": ["NCBITaxon:2"]},
    ]
    assert result["input_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["version"] == descriptor(raw)["version"]
    assert result["native_profile_admitted"] is False
    assert result["complete_definition_coverage"] is False


def test_external_declaration_is_not_fetched():
    raw = DOCTYPE + TAXON
    with no_external_io() as events:
        result = replay(raw)
    assert result["facts"][0]["value"] == "NCBITaxon:42"
    assert events == []


def test_external_dtd_does_not_define_entities():
    raw = DOCTYPE + TAXON.replace(b"<TaxId>42</TaxId>", b"<TaxId>&taxon_from_dtd;</TaxId>", 1)
    with no_external_io() as events:
        with pytest.raises(fact.FactReplayError, match="Malformed"):
            replay(raw)
    assert events == []


def test_raw_declaration_and_bytes_reach_elementtree_unchanged(monkeypatch):
    raw = b'<?xml version="1.0"?>\n' + DOCTYPE + b"\n" + TAXON
    original = fact.ET.fromstring
    seen = []

    def capture(text):
        seen.append(text)
        return original(text)

    monkeypatch.setattr(fact.ET, "fromstring", capture)
    result = replay(raw)
    assert seen == [raw.decode("utf-8")]
    assert result["input_sha256"] == hashlib.sha256(raw).hexdigest()


def test_no_doctype_legacy_output_preserved():
    result = replay(TAXON)
    assert result["facts"] == [
        {"field": "tax_id", "value": "NCBITaxon:42"},
        {"field": "rank", "value": "species"},
        {"field": "parent_tax_id", "value": "NCBITaxon:2"},
        {"field": "lineage_taxids", "value": ["NCBITaxon:2"]},
    ]


@pytest.mark.parametrize(
    "declaration",
    [
        DOCTYPE.replace(b"TaxaSet PUBLIC", b"Taxon PUBLIC"),
        DOCTYPE.replace(b"https://", b"http://"),
        DOCTYPE.replace(b"www.ncbi.nlm.nih.gov", b"example.invalid"),
        DOCTYPE.replace(b"14th January 2002", b"15th January 2002"),
        b'<!DOCTYPE TaxaSet SYSTEM "https://www.ncbi.nlm.nih.gov/entrez/query/DTD/taxon.dtd">',
        DOCTYPE.replace(b'"', b"'"),
        DOCTYPE[:-1] + b" []>",
        DOCTYPE[:-1] + b' [<!ENTITY x "42">]>',
        DOCTYPE[:-1] + b' [<!ENTITY x SYSTEM "file:///unread">]>',
        DOCTYPE[:-1] + b' [<!ENTITY % x SYSTEM "https://example.invalid/dtd">%x;]>',
        DOCTYPE + DOCTYPE,
        b'<!ENTITY x "42">' + DOCTYPE,
        DOCTYPE.replace(b"PUBLIC", b"public"),
        DOCTYPE.replace(b"taxon.dtd", b"taxon.dtd?different=1"),
        DOCTYPE.replace(b"taxon.dtd", b"taxon.dtd#fragment"),
    ],
)
def test_nonwhitelisted_or_entity_declarations_refused(declaration):
    with no_external_io() as events:
        with pytest.raises(fact.FactReplayError, match="DTD/entity"):
            replay(declaration + TAXON)
    assert events == []


@pytest.mark.parametrize(
    "raw",
    [
        b"<!--" + DOCTYPE + b"-->" + TAXON,
        b"<!--before-->" + DOCTYPE + TAXON,
        TAXON + DOCTYPE,
        TAXON.replace(b"<TaxaSet>", b"<TaxaSet>" + DOCTYPE),
        b"<?other instruction?>" + DOCTYPE + TAXON,
    ],
)
def test_doctype_must_be_the_actual_prolog(raw):
    with pytest.raises(fact.FactReplayError, match="DTD/entity"):
        replay(raw)


def test_exact_doctype_does_not_admit_wrong_root():
    with pytest.raises(fact.FactReplayError, match="TaxaSet"):
        replay(DOCTYPE + TAXON.replace(b"TaxaSet", b"Other"))


@pytest.mark.parametrize(
    "old,new",
    [
        (b"<TaxId>42</TaxId>", b"<TaxId>42</TaxId><TaxId>42</TaxId>"),
        (b"<TaxId>42</TaxId>", b"<TaxId>42<X/></TaxId>"),
        (b"<Rank>species</Rank>", b"<Rank>species<X/></Rank>"),
        (b"<ParentTaxId>2</ParentTaxId>", b"<ParentTaxId a='x'>2</ParentTaxId>"),
        (b"<TaxId>2</TaxId></Taxon></LineageEx>", b"<TaxId>2<X/></TaxId></Taxon></LineageEx>"),
    ],
)
def test_declaration_does_not_weaken_scalar_guards(old, new):
    with pytest.raises(fact.FactReplayError):
        replay(DOCTYPE + TAXON.replace(old, new, 1))


def test_duplicate_selected_taxon_still_refused():
    second = TAXON.removeprefix(b"<TaxaSet>").removesuffix(b"</TaxaSet>")
    raw = DOCTYPE + TAXON.replace(b"</TaxaSet>", second + b"</TaxaSet>")
    with pytest.raises(fact.FactReplayError, match="exactly one top-level"):
        replay(raw)


def test_hidden_matching_id_in_unselected_taxon_still_refused():
    other = b"<Taxon><TaxId>43</TaxId><TaxId>42</TaxId><Rank>genus</Rank><ParentTaxId>2</ParentTaxId></Taxon>"
    raw = DOCTYPE + TAXON.replace(b"</TaxaSet>", other + b"</TaxaSet>")
    with pytest.raises(fact.FactReplayError, match="exactly one TaxId"):
        replay(raw)


def test_distinct_unselected_taxon_is_not_substituted():
    other = b"<Taxon><TaxId>43</TaxId><Rank>genus</Rank><ParentTaxId>2</ParentTaxId></Taxon>"
    raw = DOCTYPE + TAXON.replace(b"</TaxaSet>", other + b"</TaxaSet>")
    assert replay(raw)["facts"][0] == {"field": "tax_id", "value": "NCBITaxon:42"}


def test_duplicate_lineage_remains_refused():
    raw = DOCTYPE + TAXON.replace(
        b"</LineageEx>", b"<Taxon><TaxId>2</TaxId></Taxon></LineageEx>"
    )
    with pytest.raises(fact.FactReplayError, match="Duplicate lineage"):
        replay(raw)


def test_undefined_entity_without_internal_subset_remains_refused():
    raw = DOCTYPE + TAXON.replace(b"species", b"&not_declared;")
    with pytest.raises(fact.FactReplayError, match="Malformed"):
        replay(raw)


def test_content_snapshot_cannot_be_promoted_to_release():
    raw = DOCTYPE + TAXON
    spec = descriptor(raw)
    spec["version"] = {"kind": "embedded", "value": "2026-12-02"}
    with pytest.raises(fact.FactReplayError, match="content snapshot"):
        fact.replay_candidate(raw, spec)


def test_utf16_cannot_bypass_declaration_boundary():
    raw = (DOCTYPE + TAXON).decode("utf-8").encode("utf-16")
    with pytest.raises(fact.FactReplayError, match="Malformed|UTF-8"):
        replay(raw)


def test_rdf_and_generic_xml_do_not_gain_taxaset_exception():
    with pytest.raises(fact.FactReplayError, match="DTD/entity"):
        fact._xml((DOCTYPE + TAXON).decode())
    with pytest.raises(fact.FactReplayError, match="DTD/entity"):
        fact._rdf((DOCTYPE + TAXON).decode(), "https://example.invalid/entity")

