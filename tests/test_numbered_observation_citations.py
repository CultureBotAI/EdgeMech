"""Verify direct field ownership and reject a second owner of the same source pointer."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import append_bibliographic_census_case_20261211 as appender
from numbered_observation_citation_update_20261211 import (
    direct_successor,
    observation_evidence,
    panel_evidence,
    projected_counts,
)


def test_single_direct_observation_and_duplicate_owner():
    ident = (8, "example-occurrence", "example-row")
    parent = "/4/entry"
    field = parent + "/scalar"
    item = "/4/Reference/1"
    doi = "10.1234/example"
    mention = dict(role="reference_doi", normalized_doi=doi, pointer=item + "/doi~1url")
    entry = dict(reference_id="91", raw_reference_id=91, reference_pointer=item)
    link = dict(
        ref_pointer=parent + "/@ref",
        reference_id="91",
        raw_reference_id=91,
        resolution="unique",
        entries=[dict(entry, doi_occurrences=[dict(mention, raw_token=doi)])],
    )
    producer = b"example producer row\n"
    native = dict(
        row_number=8,
        occurrence_id=ident[1],
        row_sha256=ident[2],
        bacdive_id=10,
        raw_record_indices=[4],
        producer_rows=[dict(row_number=6, sha256=hashlib.sha256(producer).hexdigest())],
        matching_field_observations=[
            dict(field_pointer=field, owner_pointer=parent, reference_links=[link])
        ],
    )
    owners = [dict(owner_pointer=parent, ref_pointer=parent + "/@ref", reference_id="91")]
    record = dict(
        record_pointer="/4",
        record_internal_field_reference_links=owners,
        doi_related_reference_entries=[dict(reference_id="91", pointer=item)],
        doi_occurrences=[dict(mention, raw_doi=doi, reference_id="91", reference_pointer=item)],
    )
    selected = [
        ([4, "entry", "scalar"], "example"),
        ([4, "entry", "@ref"], 91),
        ([4, "Reference", 1, "@id"], 91),
        ([4, "Reference", 1, "doi/url"], doi),
    ]
    selected_text = "\n".join(json.dumps(dict(path=p, value=v)) for p, v in selected)
    roles = (
        "role\traw_token\tnormalized_doi\tpointer\treference_id\treference_pointer\n"
        f"reference_doi\t{doi}\t{doi}\t{item}/doi~1url\t91\t{item}\n"
    )
    arguments = (
        {"strains": [dict(bacdive_id=10, records=[record])]},
        ident,
        json.dumps(native).encode(),
        selected_text.encode(),
        roles.encode(),
        producer,
    )
    assert observation_evidence(*arguments)["direct_article_dois"] == [doi]
    changed = dict(native, bacdive_id=float(native["bacdive_id"]))
    with pytest.raises(ValueError, match="Native field or producer identity"):
        observation_evidence(*arguments[:2], json.dumps(changed).encode(), *arguments[3:])
    owners.append(dict(owners[0], reference_id="19"))
    with pytest.raises(ValueError, match="unique native reference"):
        observation_evidence(*arguments)
    owners.pop()
    second = "10.1234/second"
    record["doi_occurrences"].append(
        dict(record["doi_occurrences"][0], raw_doi=second, normalized_doi=second)
    )
    roles += f"reference_doi\t{second}\t{second}\t{item}/doi~1url\t91\t{item}\n"
    with pytest.raises(ValueError, match="one ordinary DOI"):
        observation_evidence(*arguments[:4], roles.encode(), producer)


def test_rejects_interchanged_historical_work_dois():
    bindings = [("2", "10.1234/a", "10.1234/b"), ("3", "10.1234/b", "10.1234/a")]
    source_map = "".join("\t".join(row) + "\n" for row in bindings)
    portable = b"literal_doi\tevidence_work_doi\n10.1234/a\t10.1234/a\n10.1234/b\t10.1234/b\n"
    files = {"prior_work_map": source_map.encode(), "portable": gzip.compress(portable)}
    pilot = {"entry": {"ordinal": 9}, "citation_roles": {"direct_article_dois": ["10.1234/c"]}}
    authority = {("2", "occ2", "row2"), ("3", "occ3", "row3"), ("9", "occ9", "row9")}
    with pytest.raises(ValueError, match="Historical work identity"):
        direct_successor(pilot, projected_counts(bindings), files.__getitem__, [], 3, authority)


def test_false_is_not_a_public_exit_code(monkeypatch, tmp_path):
    identity = {"ordinal": 8, "occurrence_id": "example-occurrence", "row_sha256": "example-row"}
    case = dict(task=1, identity=identity, completed_ordinary_originals_this_intake=1, exit=False)
    physical = dict(
        identity,
        eligible=True,
        already_observed=False,
        historical_overlap=False,
        frozen_overlap=False,
    )
    spec = dict(
        task=1,
        public_case_path=["case"],
        outer_exit_path=["exit"],
        files=dict(public_final={"case": case}, physical_pilot={"rows": [physical]}),
    )
    monkeypatch.setattr(appender, "pinned", lambda root, entry: json.dumps(entry).encode())
    with pytest.raises(ValueError, match="Public ordinary completion"):
        appender.produce_pilot(tmp_path, tmp_path, spec, tmp_path)


def test_panel_citation_uses_the_parent_and_keeps_med_pmid_separate():
    doi = "10.1234/panel"
    item = "/2/Reference/1"
    doi_pointer = item + "/doi~1url"
    parent = [2, "Physiology and metabolism", "Example"]
    owner = "/2/Physiology and metabolism/Example"
    ident = (8, "local", "row")
    producer = b"retained source\n"
    binding = {"reference_id": "17", "candidate_items": [item]}
    selected = [
        {"path": path, "value": value}
        for path, value in [
            ([2, "General", "BacDive-ID"], 33),
            (parent + ["@ref"], 17),
            (parent + ["key"], "example value"),
            ([2, "Reference", 1, "@id"], 17),
            ([2, "Reference", 1, "doi/url"], doi),
        ]
    ]
    candidate = {"source": "panel", "reference_bindings": [binding], "doi": [doi], "pmid": []}
    native = dict(
        record_index=2,
        original=dict(
            ordinal=8,
            occurrence_id="local",
            row_sha256="row",
            source_class="unique_panel",
            candidates=[candidate],
            producer=[[6, hashlib.sha256(producer).hexdigest()]],
        ),
        immediate_reference=dict(role="reference_doi", dois=[[doi_pointer, doi, doi]], pmids={}),
    )
    role = dict(
        role="reference_doi",
        raw_doi=doi,
        normalized_doi=doi,
        pointer=doi_pointer,
        reference_id="17",
        reference_pointer=item,
    )
    record = dict(
        record_pointer="/2",
        doi_occurrences=[role],
        record_internal_field_reference_links=[
            dict(owner_pointer=owner, ref_pointer=owner + "/@ref", reference_id="17")
        ],
        doi_related_reference_entries=[dict(pointer=item, reference_id="17")],
    )
    roles = (
        "role\traw_token\tnormalized_doi\tpointer\treference_id\treference_pointer\n"
        f"reference_doi\t{doi}\t{doi}\t{doi_pointer}\t17\t{item}\n"
    )
    release = dict(primary_knowledge_source="infores:bacdive", object="kgmicrobe.assay:Example_key")
    panel = {"panel": "Example", "raw_key": "key"}
    arguments = (
        dict(strains=[dict(bacdive_id=33, records=[record])]),
        ident,
        native,
        selected,
        roles.encode(),
        producer,
        panel,
        dict(doi=doi, id="24", source="MED"),
        release,
    )
    evidence = panel_evidence(*arguments)
    assert evidence["binding_scope"] == "panel"
    assert evidence["indexed_article_pmid"] == "24"
    assert evidence["immediate_item_pmids"] == []
    assert "example value" not in json.dumps(evidence)
    candidate["pmid"] = ["24"]
    with pytest.raises(ValueError, match="separate indexed article"):
        panel_evidence(*arguments)
    candidate["pmid"] = []
    native["immediate_reference"]["pmids"] = None
    with pytest.raises(ValueError, match="separate indexed article"):
        panel_evidence(*arguments)
    native["immediate_reference"]["pmids"] = {}
    selected[0]["value"] = True
    arguments[0]["strains"][0]["bacdive_id"] = 1
    with pytest.raises(ValueError, match="Selected panel record"):
        panel_evidence(*arguments)
    selected[0]["value"] = 33
    arguments[0]["strains"][0]["bacdive_id"] = 33
    release["object"] = "kgmicrobe.assay:Other_key"
    with pytest.raises(ValueError, match="Panel provenance"):
        panel_evidence(*arguments)
