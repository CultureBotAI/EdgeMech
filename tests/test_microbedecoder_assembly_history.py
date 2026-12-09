"""Finite identity and evidence boundaries of the December 2026 assembly assessment."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return (
        importlib.import_module("trace_historical_microbedecoder_assembly_20261209"),
        importlib.import_module("assess_microbedecoder_assembly_8143194_20261209"),
    )


def test_historical_crosswalk_member_must_be_unique_and_fully_hashed(tmp_path, modules):
    h, _ = modules
    path = tmp_path / "edges.tsv"
    header = b"subject\tpredicate\tobject\tprovenance\n"
    row = b"species\trelated\tassembly\tsource\n"
    key = ("species", "related", "assembly")
    path.write_bytes(header + row)
    member = h.Pinned(path, h.digest(header + row))
    assert h.members(member, [key])[key][:2] == (1, h.digest(row))
    path.write_bytes(header + row + row)
    with pytest.raises(ValueError, match="digest"):
        h.members(member, [key])
    with pytest.raises(ValueError, match="exactly one"):
        h.members(h.Pinned(path, h.digest(path.read_bytes())), [key])


def test_unbound_comment_cannot_establish_historical_decision(tmp_path, modules):
    h, _ = modules
    data = {
        "id": 5885443456,
        "body": "assembly is corroborated",
        "html_url": "https://example.org",
        "created_at": "2026-09-29T07:09:56Z",
        "updated_at": "2026-09-29T07:09:56Z",
    }
    p = tmp_path / "public.json"
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="September historical decision"):
        h.read_decision(p)


def test_corrections_compare_only_generation_metadata_separately(tmp_path, monkeypatch, modules):
    history, _ = modules
    legacy = {"format": "legacy", "rows": [{"case_sha256": "legacy-case", "release_ordinal": 1}]}
    history_only = {
        "format": "history-only",
        "rows": [{"case_sha256": "new-case", "release_ordinal": 1}],
    }
    normalized = {"rows": [{"release_ordinal": 1}]}
    monkeypatch.setattr(
        history, "CORRECTION_CONTENT", history.digest(b'{"rows":[{"release_ordinal":1}]}\n')
    )
    path = tmp_path / "prior.json"

    def encode(record):
        return json.dumps(record).encode()

    accepted = {history.digest(encode(record)) for record in (legacy, history_only)}
    monkeypatch.setattr(history, "CORRECTION_BASELINES", accepted)
    for record in (legacy, history_only):
        path.write_bytes(encode(record))
        assert history.read_corrections(path) == (history.digest(encode(record)), normalized)
    history_only["rows"][0]["release_ordinal"] = 2
    path.write_bytes(encode(history_only))
    with pytest.raises(ValueError, match="unknown #422 baseline"):
        history.read_corrections(path)
    accepted.add(history.digest(path.read_bytes()))
    with pytest.raises(ValueError, match="historical baseline content"):
        history.read_corrections(path)


def test_provisional_case_rejects_changed_historical_receipt(tmp_path, modules):
    _, science = modules
    history_path = tmp_path / "history-only.json"
    history_path.write_text('{"eligible_minimum":488}')
    with pytest.raises(ValueError, match="unrecognized historical receipt"):
        science.packet(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, history_path)


@pytest.fixture
def report():
    rows = "".join(
        f"c\trole\tlabel\tlocation\tCP0929{n}.1\t=\tNZ_CP0929{n}.1\tunit\n" for n in (68, 69, 70)
    )
    text = (
        "# GenBank assembly accession: GCA_027571405.1\n# RefSeq assembly accession: GCF_027571405.1\n"
        "# Assembly name: ASM2757140v1\n# Infraspecific name: strain=OBBP\n" + rows
    )
    data = {
        "reports": [
            {
                "accession": "GCF_027571405.1",
                "assembly_info": {
                    "paired_assembly": {"accession": "GCA_027571405.1"},
                    "assembly_level": "Complete Genome",
                },
                "organism": {"tax_id": 1134912, "infraspecific_names": {"strain": "OBBP"}},
            }
        ]
    }
    return text, data


def test_three_distinct_versioned_components_and_strain(modules, report):
    _, s = modules
    text, data = report
    assert len(s.assembly_evidence(text, data)["components"]) == 3
    for invalid in (
        text.replace("CP092969.1", "CP092969.2"),
        text.replace("CP092969.1", "CP092968.1"),
        text + text.splitlines()[-1] + "\n",
    ):
        with pytest.raises(ValueError, match="component"):
            s.assembly_evidence(invalid, data)
    data["reports"][0]["organism"]["infraspecific_names"]["strain"] = "another"
    with pytest.raises(ValueError, match="dataset identity"):
        s.assembly_evidence(text, data)


def test_primary_requires_the_same_strain_and_components_in_data_availability(modules):
    _, science = modules
    source = b"""<article><front><article-meta>
      <article-id pub-id-type="pmid">36951565</article-id>
      <article-id pub-id-type="pmcid">PMC10112054</article-id>
      <article-id pub-id-type="doi">10.1128/mra.00076-23</article-id>
      <title-group><article-title>Methylocystis parvus OBBP</article-title></title-group>
      <abstract>A complete genome is presented for Methylocystis parvus OBBP.</abstract>
      <permissions><license_ref>https://creativecommons.org/licenses/by/4.0/</license_ref></permissions>
      </article-meta></front><body><sec><title>Data availability.</title>
      <p>GenBank as CP092968 (chromosome), CP092969 (pMpar-1), and CP092970 (pMpar-2).
      The version is the first version.</p></sec></body></article>"""
    assert science.primary_evidence(source)["pmid"] == "36951565"
    for wrong in (source.replace(b"CP092970", b"CP092969"), source.replace(b"OBBP", b"Another")):
        with pytest.raises(ValueError):
            science.primary_evidence(wrong)
