"""Test command-only public receipt pairing and field-level registry citation scope."""

import json
import sys
from hashlib import sha256
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_registry_deposit_citation_20261212 import registry_context  # noqa: E402
from enroll_bounded_public_metadata_20261212 import (  # noqa: E402
    check_outer_receipt,
    check_registration_pairs,
)


def test_saved_exit_time_agrees_across_receipts_and_follows_observation():
    observed = "2026-12-12T10:20:09Z"
    saved = "2026-12-12T10:20:16.541169+00:00"
    outer = dict(observed_utc=observed, receipt_saved_utc=saved)
    source = dict(outer_observed_utc=observed, outer_receipt_saved_utc=saved)
    runtime = dict(root_observed_outer_exit_utc=observed, root_outer_receipt_utc=saved)
    check_outer_receipt(outer, source, runtime)
    earlier = "2026-12-12T10:20:08.999999Z"
    outer["receipt_saved_utc"] = earlier
    source["outer_receipt_saved_utc"] = earlier
    runtime["root_outer_receipt_utc"] = earlier
    with pytest.raises(ValueError, match="predates observed"):
        check_outer_receipt(outer, source, runtime)


def test_readbacks_must_reference_their_own_registration():
    entries = []
    for i in range(3):
        path = f"registration-{i}.json"
        pin = dict(path=path, sha256=str(i) * 64, bytes=10)
        registered = dict(
            owner="source",
            status="REGISTERED_BOUNDED_SAVED_METADATA",
            counts={"keys": i},
            registered_utc="2026-12-12T01:00:00Z",
            manifest={"sha256": "c" * 64},
            boundaries=dict(
                new_scientific_reviews=0,
                formal_credit=0,
                new_DOI_assignment=0,
                census_scheduler_mutations=0,
            ),
        )
        reopened = dict(
            owner="same source",
            status="WHOLE_SAVED_OWNER_READBACK_PASS",
            independence="Same-owner full byte/JSON readback only, not an independent review.",
            counts=registered["counts"],
            registration_utc=registered["registered_utc"],
            manifest_sha256="c" * 64,
            uptake=pin.copy(),
        )
        entries.extend(
            [
                dict(receipt=registered, pin=pin),
                dict(receipt=reopened, pin={"path": f"readback-{i}.json"}),
            ]
        )
    check_registration_pairs(entries)
    entries[1]["receipt"]["uptake"] = entries[2]["pin"]
    with pytest.raises(ValueError, match="public field"):
        check_registration_pairs(entries)


@pytest.mark.parametrize("change", ["none", "wrong_position", "different_reference", "same_doi"])
def test_selected_scalar_and_citation_owners(change):
    release = (
        b"lpsn:7\tbiolink:close_match\tkgmicrobe.strain:D-12\tskos:closeMatch\t"
        b"infores:lpsn\t\t\t\t\t\n"
    )
    header = (
        b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications"
        b"\tsource_citation\tsource_citation_base64\tprego_evidence\tprego_evidence_url\n"
    )
    producer = b"\t".join(release.rstrip(b"\n").split(b"\t")[:6]) + b"\n"
    registry = dict(
        id=7,
        GSS_split_position_zero_based=0 if change == "wrong_position" else 1,
        matched_deposit="D 12",
        type_strain_names=["U", "D 12"],
        archive_deposit_pointer="/type_strain_names/1",
        archive_sha256="aa",
        enclosing_taxon_publication=dict(
            publication_doi="10.1/original", publication_pmid=1, publication_text="text"
        ),
        separate_list=dict(
            ijsem_list_kind="Notification List",
            ijsem_list_doi="10.1/original" if change == "same_doi" else "10.1/list",
        ),
    )
    source = dict(
        fields=dict(
            record_no="7",
            reference="other" if change == "different_reference" else "text",
            nomenclatural_type="U; D 12",
        ),
        file="gss",
        first_line=5,
        last_line=5,
        sha256="bb",
        row_sha256="cc",
    )
    writer = dict(
        producer_row_sha256=sha256(producer).hexdigest(),
        producer_line=8,
        producer_member_sha256="dd",
    )
    files = {
        "neutral/RELEASE.tsv": header + release,
        "neutral/PRODUCER.tsv": b"\t".join(header.split(b"\t")[:6]) + b"\n" + producer,
        "neutral/REGISTRY.json": json.dumps(registry).encode(),
        "neutral/GSS.json": json.dumps(source).encode(),
        "neutral/PRODUCER-SOURCE.json": json.dumps(writer).encode(),
    }
    identity = {"row_sha256": sha256(release).hexdigest()}
    if change != "none":
        with pytest.raises(ValueError):
            registry_context(files, identity)
        return
    result = registry_context(files, identity)
    assert result["immediate_publication_identifier_fields"] == []
    assert result["enclosing_taxon_publication"]["publication_doi"] == "10.1/original"
    assert result["separate_notification_list"]["ijsem_list_doi"] == "10.1/list"
