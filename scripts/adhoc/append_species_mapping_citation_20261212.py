"""Append a species-summary citation to the private census, EdgeMech #321, 2026-12-12.

Run pilot then full with the pinned physical profile, neutral source packet,
existing ordinary lookup and saved public completion. The catalogue paper
identifies the taxon. The emitted interaction has its own source summary.
"""

import argparse
import json
from pathlib import Path

from append_metatraits_summary_citation_20261212 import SUMMARY_FIELDS, projected_row
from enroll_bounded_public_metadata_20261212 import checked_case
from enroll_madin_public_projection_20261212 import (
    citation_indexes,
    citation_readers,
    manifest_members,
)
from enroll_one_public_ordinary_20261211 import require_fields
from nonblind_six_axis_coverage_20261209 import pinned, require

SUMMARY_LOCATOR = {
    "archive": {
        "name": "ncbi_species_summary.jsonl.gz",
        "sha256": "1881360fb0ae1f28bdbd7d307ed0f7815044b0aa8ad0d769e0ee68f64d431ce7",
        "bytes": 915078003,
        "extent": "logged_species_input",
    },
    "physical_jsonl_line": 15081,
    "raw_line_sha256": "0a23c785d21c0a369eb2ba6ea9fee9182a9504133a19f56fd6492b9c290b86c3",
    "within_record_pointer": "/summaries/132",
}


def species_mapping_context(files, identity):
    release, release_sha = projected_row(files["neutral/RELEASE.tsv"])
    producer, producer_sha = projected_row(files["neutral/PRODUCER.tsv"])
    mapping, mapping_sha = projected_row(files["neutral/CURATED-MAPPING.tsv"])
    native = json.loads(files["neutral/NATIVE-SUMMARY.json"])
    endpoints = json.loads(files["neutral/ENDPOINTS-AND-CITATIONS.json"])
    require(release_sha == identity["row_sha256"], "Physical release row differs")
    require_fields(release, **producer)
    require_fields(
        producer,
        primary_knowledge_source="infores:metatraits",
        publications="",
        has_percentage="100.0",
        predicate=mapping["emit_predicate"],
        object=mapping["object_id"],
    )
    empty = dict.fromkeys(
        (
            "publications",
            "source_assertion_id",
            "source_citation",
            "source_citation_base64",
            "source_column",
            "source_record",
        ),
        "",
    )
    require(endpoints["released_citation_fields"] == empty, "Cited source projection differs")
    require_fields(release, **empty, prego_evidence="", prego_evidence_url="")
    require_fields(endpoints, producer_publications="")
    require_fields(native, **SUMMARY_LOCATOR, record_keys=["tax_name", "summaries"])
    item = native["source_item"]
    require(item.keys() == SUMMARY_FIELDS, "Unexpected citation or summary field")
    require_fields(
        item,
        name=mapping["subject_label"],
        is_discrete=True,
        num_observations=1,
        unique_databases=1,
        majority_label="true: (100%)",
        percentages={"true": 100.0},
    )
    require_fields(mapping, predicate_id="skos:exactMatch", source_dataset="metatraits")
    subject, target = endpoints["release_nodes"]
    require_fields(subject, id=release["subject"], name=native["tax_name"])
    require_fields(
        target,
        id=release["object"],
        name=mapping["object_label"],
        category=mapping["emit_category"],
    )
    require_fields(endpoints["predicate_term"], ID=release["predicate"])
    catalogue = endpoints["taxonomic_catalogue"]
    require(
        native["tax_name"] == f"{catalogue['genus_name']} {catalogue['sp_epithet']}"
        and isinstance(catalogue["reference"], str)
        and catalogue["reference"].strip(),
        "Taxon bibliography differs",
    )
    return dict(
        source_archive=native["archive"],
        source_line=native["physical_jsonl_line"],
        source_line_sha256=native["raw_line_sha256"],
        summary_pointer=native["within_record_pointer"],
        summary=item,
        mapping_row_sha256=mapping_sha,
        producer_row_sha256=producer_sha,
        release_row_sha256=release_sha,
        cited_taxon_catalogue=catalogue,
        taxon_publication_role="taxonomic catalogue citation",
        immediate_publication_identifiers=[],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "public", "profile", "citation-readers"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--profile-sha256", required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    profile = json.loads(pinned(args.profile, args.profile_sha256))
    pilot, _ = checked_case(root, args.public, profile)
    directory = root / profile["source_directory"]
    files = manifest_members(
        directory, pinned(directory / "NEUTRAL.sha256", profile["neutral_sha256"])
    )
    context = species_mapping_context(files, pilot["physical_identity"])
    with citation_readers(args.citation_readers) as readers:
        citation_indexes(
            root, args.phase == "full", profile, readers, pilot, source_context=context
        )


if __name__ == "__main__":
    main()
