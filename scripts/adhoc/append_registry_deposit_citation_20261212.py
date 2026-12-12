"""Append a registry deposit's citation context to a local census, #321, 2026-12-12.

Run pilot then full with the pinned operator profile, public receipt and case
report. Keep the registry's enclosing publication and its list notice distinct
from the selected scalar deposit and the ordinary release lookup.
"""

import argparse
import json
from pathlib import Path

from append_metatraits_summary_citation_20261212 import projected_row
from enroll_bounded_public_metadata_20261212 import COMMAND_FORMAT, checked_case
from enroll_madin_public_projection_20261212 import (
    citation_indexes,
    citation_readers,
    manifest_members,
)
from enroll_one_public_ordinary_20261211 import require_fields
from nonblind_six_axis_coverage_20261209 import pinned, require


def registry_context(files, identity):
    release, release_sha = projected_row(files["neutral/RELEASE.tsv"])
    producer, producer_sha = projected_row(files["neutral/PRODUCER.tsv"])
    writer = json.loads(files["neutral/PRODUCER-SOURCE.json"])
    registry = json.loads(files["neutral/REGISTRY.json"])
    gss = json.loads(files["neutral/GSS.json"])
    require(
        release_sha == identity["row_sha256"] and producer_sha == writer["producer_row_sha256"],
        "Release or producer row differs",
    )
    require(
        all(release[k] == value for k, value in producer.items()), "Producer projection differs"
    )
    require_fields(
        release,
        primary_knowledge_source="infores:lpsn",
        predicate="biolink:close_match",
        subject=f"lpsn:{registry['id']}",
        relation="skos:closeMatch",
        publications="",
        source_citation="",
        source_citation_base64="",
        prego_evidence="",
        prego_evidence_url="",
    )
    require_fields(producer, publications="")
    pos = registry["GSS_split_position_zero_based"]
    deposit = registry["matched_deposit"]
    deposits = registry["type_strain_names"]
    require(
        type(pos) is int
        and 0 <= pos < len(deposits)
        and isinstance(deposit, str)
        and bool(deposit)
        and deposits[pos] == deposit,
        "Invalid selected scalar deposit",
    )
    require_fields(registry, archive_deposit_pointer=f"/type_strain_names/{pos}")
    require_fields(release, object="kgmicrobe.strain:" + deposit.replace(" ", "-"))
    original = registry["enclosing_taxon_publication"]
    notice = registry["separate_list"]
    fields = gss["fields"]
    require_fields(fields, record_no=str(registry["id"]), reference=original["publication_text"])
    require(
        [word.strip() for word in fields["nomenclatural_type"].split(";")] == deposits,
        "GSS and registry deposit lists differ",
    )
    require(
        original["publication_doi"]
        and original["publication_pmid"]
        and notice["ijsem_list_doi"]
        and original["publication_doi"] != notice["ijsem_list_doi"],
        "Publication roles differ",
    )
    require_fields(notice, ijsem_list_kind="Notification List")
    return dict(
        registry_id=registry["id"],
        registry_archive_sha256=registry["archive_sha256"],
        selected_deposit=deposit,
        deposit_pointer=registry["archive_deposit_pointer"],
        immediate_publication_identifier_fields=[],
        enclosing_taxon_publication=original,
        separate_notification_list=notice,
        gss_reference_matches_enclosing_publication=True,
        gss_file=gss["file"],
        gss_first_line=gss["first_line"],
        gss_last_line=gss["last_line"],
        gss_sha256=gss["sha256"],
        gss_row_sha256=gss["row_sha256"],
        producer_member_sha256=writer["producer_member_sha256"],
        producer_line=writer["producer_line"],
        producer_row_sha256=producer_sha,
        release_row_sha256=release_sha,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "profile", "public", "citation-readers"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--profile-sha256", required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    profile = json.loads(pinned(args.profile, args.profile_sha256))
    require_fields(profile, format=COMMAND_FORMAT)
    pilot, _ = checked_case(root, args.public, profile)
    source = root / profile["source_directory"]
    members = manifest_members(source, pinned(source / "NEUTRAL.sha256", profile["neutral_sha256"]))
    context = registry_context(members, pilot["physical_identity"])
    with citation_readers(args.citation_readers) as readers:
        citation_indexes(
            root, args.phase == "full", profile, readers, pilot, source_context=context
        )


if __name__ == "__main__":
    main()
