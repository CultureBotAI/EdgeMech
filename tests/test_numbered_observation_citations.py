"""Verify direct field ownership and reject a second owner of the same source pointer."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from numbered_observation_citation_update_20261211 import observation_evidence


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
    owners.append(dict(owners[0], reference_id="19"))
    with pytest.raises(ValueError, match="unique native reference"):
        observation_evidence(*arguments)
